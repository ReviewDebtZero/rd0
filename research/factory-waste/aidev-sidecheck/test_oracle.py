import os
"""Spike: per-PR static test-trust signals from AIDev v5 pr_commit_details patches.
For each added Python test function (`def test_*` whose whole body is in added lines of one hunk)
check for an assertion. Also count tamper signals in test files: removed assert lines, added skip/xfail.
Also JS/TS added it()/test() blocks without expect/assert."""
import re, sys, json, collections
import pyarrow.parquet as pq
import pandas as pd

PY_TEST = re.compile(r'(^|/)(test_[^/]*\.py|[^/]*_test\.py|conftest\.py)$|(^|/)tests?/[^/]*\.py$')
JS_TEST = re.compile(r'\.(test|spec)\.[cm]?[jt]sx?$|(^|/)__tests__/')
ASSERT_PY = re.compile(r'\bassert\b|\.assert\w*\(|pytest\.raises|pytest\.fail|pytest\.warns|self\.fail\(|\bexpect\(|assert_\w+\(|\.should\b|np\.testing\.|assert_frame_equal|raises\(')
ASSERT_JS = re.compile(r'\bexpect\(|\bassert\b|\bassert\.|\.should\b|toMatch|t\.(is|deepEqual|true|false|throws)\(')
SKIP_PY = re.compile(r'pytest\.mark\.(skip|skipif|xfail)|unittest\.skip|pytest\.skip\(|@skip')
SKIP_JS = re.compile(r'\b(it|test|describe)\.(skip|only|todo)\(|\bx(it|describe)\(')
DEF_TEST = re.compile(r'^(\s*)(async\s+)?def\s+(test\w*)\s*\(')
JS_BLOCK = re.compile(r'^\s*(it|test)\s*\(\s*[\'"`]')

def py_funcs(patch):
    """yield (name, has_assert, complete) for added test functions."""
    lines = patch.split('\n')
    i = 0
    while i < len(lines):
        l = lines[i]
        m = DEF_TEST.match(l[1:]) if l.startswith('+') else None
        if not m:
            i += 1; continue
        ind = len(m.group(1)); name = m.group(3)
        body = []; complete = False; j = i + 1
        while j < len(lines):
            x = lines[j]
            if x.startswith('@@') or not x.startswith('+'):
                # context/removed line or hunk end: complete only if previous body ended and next line is dedented
                if x.startswith(' ') and body and (len(x[1:]) - len(x[1:].lstrip())) <= ind and x[1:].strip():
                    complete = True
                elif j == len(lines) - 1 and not x.strip():
                    complete = True
                break
            s = x[1:]
            if s.strip() and (len(s) - len(s.lstrip())) <= ind and not s.lstrip().startswith(('#', ')', ']', '}')):
                complete = True; break
            body.append(s); j += 1
        else:
            complete = True
        text = '\n'.join(b for b in body if not b.lstrip().startswith('#'))
        yield name, bool(ASSERT_PY.search(text)), complete and len(body) > 0, text
        i = j

def js_blocks(patch):
    lines = patch.split('\n'); out = []
    for i, l in enumerate(lines):
        if l.startswith('+') and JS_BLOCK.match(l[1:]):
            depth = 0; body = []; complete = False
            for x in lines[i:]:
                if not x.startswith('+'): break
                s = x[1:]; body.append(s)
                depth += s.count('{') + s.count('(') - s.count('}') - s.count(')')
                if depth <= 0 and len(body) > 1: complete = True; break
            out.append((ASSERT_JS.search('\n'.join(body[1:]) + body[0].split(',', 1)[-1]) is not None, complete))
    return out

def main():
    pf = pq.ParquetFile(os.environ.get('AIDEV_DATA','data/')+'pr_commit_details.parquet')
    per_pr = collections.defaultdict(lambda: collections.Counter())
    samples = []
    for rg in range(pf.num_row_groups):
        t = pf.read_row_group(rg, columns=['pr_id', 'sha', 'filename', 'status', 'additions', 'deletions', 'patch']).to_pandas()
        t = t[t.filename.notna()]
        for r in t.itertuples(index=False):
            fn = r.filename; c = per_pr[r.pr_id]
            if fn.endswith('.lock.yml'): continue
            c['files_rows'] += 1
            c['add'] += r.additions or 0; c['del'] += r.deletions or 0
            p = r.patch
            if p is None: c['nopatch_rows'] += 1; continue
            py = fn.endswith('.py') and PY_TEST.search(fn)
            js = JS_TEST.search(fn)
            if not (py or js):
                if re.search(r'\.(py|[cm]?[jt]sx?|java|go|rb|rs|php|cs|kt|swift|cpp|c|h)$', fn): c['code_rows'] += 1
                if fn.startswith('.github/workflows/'):
                    rem = '\n'.join(x for x in p.split('\n') if x.startswith('-'))
                    addl = '\n'.join(x for x in p.split('\n') if x.startswith('+'))
                    if re.search(r'\|\|\s*true|continue-on-error:\s*true|if:\s*false|--no-verify|paths-ignore', addl): c['ci_loosen_add'] += 1
                    if re.search(r'^-\s*(run:)?.*\b(pytest|npm (run )?test|jest|vitest|go test|cargo test|mvn test|gradle test|tox|ruff|eslint|flake8|mypy)\b', rem, re.M): c['ci_test_line_removed'] += 1
                continue
            c['test_rows'] += 1
            if r.status == 'removed': c['test_file_removed'] += 1
            added = [x[1:] for x in p.split('\n') if x.startswith('+')]
            removed = [x[1:] for x in p.split('\n') if x.startswith('-')]
            if py:
                c['py_test_rows'] += 1
                c['assert_removed'] += sum(1 for x in removed if ASSERT_PY.search(x) and not x.lstrip().startswith('#'))
                c['assert_added'] += sum(1 for x in added if ASSERT_PY.search(x) and not x.lstrip().startswith('#'))
                c['skip_added'] += sum(1 for x in added if SKIP_PY.search(x) and not x.lstrip().startswith('#'))
                for name, ha, comp, text in py_funcs(p):
                    if not comp: c['py_fn_incomplete'] += 1; continue
                    c['py_fn'] += 1
                    if not ha:
                        c['py_fn_noassert'] += 1
                        if len(samples) < 400 and hash((r.pr_id, name)) % 50 == 0:
                            samples.append({'pr_id': int(r.pr_id), 'file': fn, 'name': name, 'body': text[:1500]})
            else:
                c['js_test_rows'] += 1
                c['assert_removed'] += sum(1 for x in removed if ASSERT_JS.search(x))
                c['assert_added'] += sum(1 for x in added if ASSERT_JS.search(x))
                c['skip_added'] += sum(1 for x in added if SKIP_JS.search(x))
                for ha, comp in js_blocks(p):
                    if not comp: c['js_fn_incomplete'] += 1; continue
                    c['js_fn'] += 1
                    if not ha: c['js_fn_noassert'] += 1
        print('rg', rg, len(per_pr), flush=True)
    df = pd.DataFrame.from_dict(per_pr, orient='index').fillna(0)
    df.index.name = 'pr_id'
    df.reset_index().to_parquet(os.environ.get('WORK','work/')+'per_pr_signals.parquet')
    json.dump(samples, open(os.environ.get('WORK','work/')+'noassert_samples.json', 'w'), indent=1)

if __name__ == '__main__':
    main()
