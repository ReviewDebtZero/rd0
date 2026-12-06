# Claims ledger

Every number in `paper/main.tex` is a macro from `paper/generated/numbers.tex`, built by `paper/scripts/make_numbers.py`.
The script recomputes counts from `snapshot/*.csv.gz`, cross-checks them against `results/waste_counts.txt` (fails on mismatch), and parses the rest from the files below. No number is typed into the LaTeX by hand, except fixed method parameters (90/30-day windows, cosine 0.5/0.6/0.7, ratio 0.9, 20% shortest, 200-item sample, kill thresholds) and the #32655 merge date (2026-05-16, from the PR page).

| Claim | Source |
|---|---|
| Item, issue, PR counts; bot not-planned, expiry split, duplicates, marker count | `snapshot/issues_meta.csv.gz` (checked vs `results/waste_counts.txt`) |
| Copilot PRs, closed-unmerged, zero-diff, WIP | `snapshot/prs_meta.csv.gz` |
| Task issues, only-unmerged, re-filed, retries | `results/waste_counts.txt` + `snapshot/issues_meta.csv.gz` |
| Per-generator Copilot PR losses (Plan Command, task miner, ESLint Refiner, no linked issue) | `results/extra.txt` |
| Replay precision/recall/AUROC/CI, base rates, before/after #32655 | `results/replay.txt` |
| AIDev AUROCs, deltas, CIs, sample sizes | `aidev-sidecheck/results.txt` |
| Sample composition | `labels/label_sample_200.csv` |
| `\XX{...}` placeholders (red XX in the PDF) | Not yet measured: need the human labels in `labels/label_sample_200.csv` (see `LABELLING.md`) |
| Kandukoori 57% not planned | blog post, cited, not reproduced |
| 13-minute fetch window | `snapshot/snapshot_start.txt` (18:58:56Z) to `snapshot/fetch_end.txt` (19:12:17Z) |

Known placeholders: `h1share`, `kappaUnwanted`, `precPrior`, `precGround`, `ciPrior`, `ciGround`, `newFileShare`, `nTrueDup`.
