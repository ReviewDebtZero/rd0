"""Build paper/generated/numbers.tex from the frozen snapshot and result files. No number is typed into the LaTeX by hand.
Counts are recomputed from snapshot/*.csv.gz and cross-checked against results/*.txt; the script fails if they disagree."""
import os, re, gzip
import pandas as pd
H = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
I = pd.read_csv(H + '/snapshot/issues_meta.csv.gz'); R = pd.read_csv(H + '/snapshot/prs_meta.csv.gz')
txt = {k: open(H + f'/results/{k}.txt').read() for k in ['waste_counts', 'replay', 'extra']}
aid = open(H + '/aidev-sidecheck/results.txt').read()
M = {}
def n(v): return f'{int(v):,}'.replace(',', '{,}')
def p(a, b): return f'{100 * a / b:.2f}'
bot = I[I.actor != 'human']; bnp = bot[bot.reason == 'not_planned']
cop = R[R.login == 'Copilot']; cu = cop[cop.status == 'closed_unmerged']
task = I[I.has_pr]; tu = I[I.pr_unmerged_only]
M.update(snapDate='2026-12-06', snapStart=open(H + '/snapshot/snapshot_start.txt').read().strip(),
    nItems=n(len(I) + len(R)), nIssues=n(len(I)), nPRs=n(len(R)), nBotIssues=n(len(bot)), nBotNP=n(len(bnp)),
    pctBotNP=p(len(bnp), len(bot)), nBotNPExp=n(bnp.expires.sum()), nBotNPNoExp=n((~bnp.expires).sum()),
    pctNPExp=p(bnp.expires.sum(), len(bnp)), nAllNP=n((I.reason == 'not_planned').sum()), nDupReason=n((I.reason == 'duplicate').sum()),
    nMarker=n(bot.workflow.notna().sum()), nCopPR=n(len(cop)), nCopUnm=n(len(cu)), pctCopUnm=p(len(cu), len(cop)),
    nCopZero=n(cu.zero_diff.fillna(False).astype(bool).sum()), nCopWip=n(cu.wip.sum()),
    nCopZeroOrWip=n((cu.zero_diff.fillna(False).astype(bool) | cu.wip).sum()),
    nTask=n(len(task)), nTaskOnlyUnm=n(len(tu)), pctTaskOnlyUnm=p(len(tu), len(task)))
# cross-check against analyze.py output
w = txt['waste_counts']
assert re.search(r'items 71584 issues 45135 PRs 26449', w) and len(I) == 45135 and len(R) == 26449
m = re.search(r'Copilot closed-unmerged PRs (\d+) followed by same-normalized-title item later (\d+) \(of which PR (\d+)', w)
assert int(m.group(1)) == len(cu); M.update(nRetry=n(m.group(2)), nRetryPR=n(m.group(3)))
m = re.search(r're-filed later as issue \(same nt\) (\d+) of (\d+)', w); assert int(m.group(2)) == len(tu)
M.update(nRefiled=n(m.group(1)), pctRefiled=p(int(m.group(1)), len(tu)))
for key, name in [('PlanCmd', 'wf:Plan Command'), ('TaskMiner', 'wf:Discussion Task Miner - Code Quality Improvement Agent'), ('ESLint', 'wf:🤖 ESLint Refiner'), ('NoLink', 'no linked issue')]:
    m = re.search(re.escape(name) + r'\s+(\d+)\s+(\d+)\s+(\d+)\s+([\d.]+)', txt['extra']); M['nU' + key] = n(m.group(1)); M['nA' + key] = n(m.group(3))
# replay
pops = {'All': 'bot/workflow-filed issues', 'Task': 'bot-filed task issues', 'NoExp': 'bot-filed issues without expires marker'}
checks = {'TitleExact': 'title exact (normalized)', 'TitleLev': 'title ratio>=0.9', 'JinxFive': 'jinx-issue cosine>=0.5', 'JinxSix': 'jinx-issue cosine>=0.6',
          'JinxSeven': 'jinx-issue cosine>=0.7', 'Prior': 'prior-failure link', 'Ground': 'ungrounded paths', 'Any': 'any(jinx>=0.7', 'Short': 'baseline: shortest 20% body'}
blocks = txt['replay'].split('\n== ')
for pk, pn in pops.items():
    b = [x for x in blocks if x.startswith(pn)][0]
    m = re.search(r'labelled n=(\d+) waste\(not_planned\+duplicate\)=(\d+) \(([\d.]+)%\)', b); M['nLab' + pk] = n(m.group(1)); M['base' + pk] = m.group(3)
    for ck, cn in checks.items():
        m = re.search(re.escape(cn) + r'.*?flagged=\s*(\d+) precision=([\d.]+) recall=([\d.]+)', b)
        M['P' + ck + pk] = m.group(2); M['R' + ck + pk] = m.group(3); M['F' + ck + pk] = n(m.group(1))
    for ak, an in [('Len', 'body_len'), ('Jinx', 'jinx_cos')]:
        m = re.search(r'AUROC ' + an + r'.*?= ([\d.]+) CI95=\[([\d.]+),([\d.]+)\]', b); M['auc' + ak + pk] = m.group(1); M['ci' + ak + pk] = f'[{m.group(2)}, {m.group(3)}]'
r = txt['replay']
for k, lab in [('Before', 'before #32655'), ('After', 'after #32655')]:
    m = re.search(lab + r': bot issues=(\d+) with run id=(\d+) within-run same-title dup issues=(\d+) \(([\d.]+)%\) \| cross-run title-exact=(\d+) \(([\d.]+)%\)', r)
    M['nBot' + k] = n(m.group(1)); M['nRun' + k] = n(m.group(2)); M['nWrd' + k] = n(m.group(3)); M['pctWrd' + k] = m.group(4); M['pctXrun' + k] = m.group(6)
# AIDev side check
m = re.search(r'merged PRs in sample (\d+) reverted (\d+) followup (\d+) either (\d+)', aid); M.update(nAidMerged=n(m.group(1)), nAidRev=n(m.group(2)), nAidEither=n(m.group(4)))
m = re.search(r'outcome=bad_after n=\d+ pos_rate=([\d.]+) repos=(\d+)', aid); M.update(pctAidEither=f'{100*float(m.group(1)):.2f}', nAidRepos=n(m.group(2)))
for ok, on in [('Rev', 'revert only'), ('Bad', 'revert or follow-up')]:
    b = aid[aid.find(on):]; b = b[:b.find('\n\n==') if '\n\n==' in b else None]
    for mk, mn in [('Size', 'size '), ('Ci', 'size+ci_loose'), ('Test', 'size+test_signals'), ('Parts', 'size+parts'), ('Agent', 'size+agent '), ('AgentParts', 'size+agent+parts')]:
        m = re.search(r'\n' + re.escape(mn) + r'\s*AUROC=([\d.]+) CI95=\[([\d.]+),([\d.]+)\]\s+delta_vs_size=([+-][\d.]+) CI95=\[([+-][\d.]+),([+-][\d.]+)\]', b)
        M['auc' + mk + ok] = m.group(1); M['ci' + mk + ok] = f'[{m.group(2)}, {m.group(3)}]'; M['d' + mk + ok] = m.group(4).replace('-', '$-$'); M['cid' + mk + ok] = f'[{m.group(5)}, {m.group(6)}]'.replace('-', '$-$')
L = pd.read_csv(H + '/labels/label_sample_200.csv')
M.update(nSample=n(len(L)), nSampleNP=n((L.reason == 'not_planned').sum()), nSampleDone=n((L.reason == 'completed').sum()))
os.makedirs(H + '/paper/generated', exist_ok=True)
with open(H + '/paper/generated/numbers.tex', 'w') as f:
    f.write('% generated by scripts/make_numbers.py; do not edit\n')
    for k, v in M.items():
        assert re.fullmatch(r'[A-Za-z]+', k), k
        f.write(f'\\newcommand{{\\{k}}}{{{v}\\xspace}}\n')
print(len(M), 'macros')
