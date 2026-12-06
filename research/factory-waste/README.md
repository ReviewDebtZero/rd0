# Factory waste audit of github/gh-aw

Planned churn vs real waste in a public agent software factory (gh-aw), plus an AIDev side check on revert prediction.
CPU and the free GitHub API only; no model calls. Draft paper: `paper/` (FSE 2027 IVR, 4 pages + 1 page of references).

## Snapshot (frozen)
- Issues and PRs: REST `GET /repos/github/gh-aw/issues?state=all&per_page=100&sort=created&direction=asc`, started `snapshot/snapshot_start.txt` (2026-12-06T18:58:56Z), finished 19:12:17Z (`snapshot/fetch_end.txt`). 45,135 issues and 26,449 PRs created before the start time.
- Closed-unmerged PR diffs: GraphQL `search(type:ISSUE, query:"repo:github/gh-aw is:pr is:closed is:unmerged created:<day>")`, one query per day 2025-08-12..2026-12-06; no day hit the 1,000-result cap.
- Grounding: `git clone --filter=blob:none https://github.com/github/gh-aw`, `git ls-tree -r` at the last `main` commit of the creation day and the day before.
- `snapshot/issues_meta.csv.gz`, `snapshot/prs_meta.csv.gz`: per-item metadata and per-issue check outputs (no bodies). The raw 294 MB JSONL is not committed; re-fetch with `scripts/fetch_rest.py` (states will have moved on).

## Results
| File | Content |
|---|---|
| `results/waste_counts.txt` | Issues by actor x close reason, per-generator shares, PRs by actor x status, zero-diff/WIP, retry loops (`scripts/analyze.py`) |
| `results/extra.txt` | Expiry x report-title split, Copilot PRs by source-issue generator, monthly unmerged share (`scripts/extra.py`) |
| `results/replay.txt` | Offline replay: precision/recall/AUROC of title dedup, lexical TF-IDF (rd0-jinx tokenizer), prior failure, grounding, body-length baseline; before/after gh-aw PR #32655 (`scripts/replay.py`) |
| `aidev-sidecheck/results.txt` | AIDev merged agent PRs (n=218,231): revert-only and revert-or-follow-up AUROC with repo-bootstrap CIs (`aidev-sidecheck/score_c.py`) |
| `labels/label_sample_200.csv` | 200 closed bot issues for human labels (150 flagged, 50 unflagged; seed 0). Unlabelled. See `LABELLING.md` |

**AIDev side check, revert prediction:** PR size alone AUROC 0.7004 [0.6472, 0.7587] on 101 reverts among 218,231 merged agent PRs. Adding CI-loosening: −0.0016 [−0.0034, 0.0000]; adding test signals: −0.0201 [−0.0492, +0.0045]; adding all static parts: −0.0331 [−0.0723, −0.0005]. Size wins; no trust signal adds anything.

## Reproduce
```bash
pip install rd0-jinx pandas numpy scikit-learn pyarrow
export FW_DATA=$PWD/data/ GH_AW_CLONE=/path/to/gh-aw   # GH_TOKEN for the fetch scripts
python scripts/fetch_rest.py && python scripts/fetch_unmerged.py
python scripts/analyze.py && python scripts/replay.py && python scripts/extra.py
# AIDev (https://huggingface.co/datasets/hao-li/AIDev, CC-BY-4.0): AIDEV_DATA=<parquet dir>/ WORK=<scratch>/
python aidev-sidecheck/test_oracle.py && python aidev-sidecheck/files.py && python aidev-sidecheck/score_c.py
python paper/scripts/make_numbers.py && (cd paper && latexmk -pdf main.tex)
```
`fetch_rest.py` writes `snapshot_start.txt` only in the original run; record the start time yourself when re-fetching.
