# Labelling protocol: label_sample_200.csv

**Sample.** 200 closed bot-filed gh-aw issues (seed 0): 150 drawn at random from issues flagged by any check (lexical cosine >= 0.7, prior failure, grounding), 50 at random from unflagged ones. 141 closed not planned, 59 completed. The check outputs are in the file; annotators should hide those columns (`jinx_cos`, `prior_fail`, `ungrounded`, `reason`) while labelling.

**Annotators.** Two people, A and B, label independently, then meet to settle disagreements. The adjudicated label is used for precision; the independent labels are used for agreement.

**Questions per issue** (open the `url`; read the body, linked PRs and closing comment):
1. `unwanted`: did someone hope this work would land, and it did not land (`1`)? Or was it a report, digest, smoke test or auto-expiring status issue meant to be short-lived (`0`)? Use `?` if you can't tell.
   - Example `0`: a daily "[aw] workflow failed" report closed by the expiry job.
   - Example `1`: a "[copilot-opt] ..." task whose Copilot PR closed unmerged with no diff.
2. `dup_of`: the number of an earlier issue or PR doing the same work, or empty. Same topic with different requested work is not a duplicate.
3. `paths_wrong` (only if the issue names repository paths): `1` if a named path is wrong (does not exist, wrong directory, made up), `0` if the paths are correct, `new` if they name files the issue proposes to create.

**Statistics.** Cohen's kappa per question on the independent labels (kill the churn/waste split if kappa < 0.6 on `unwanted`). Precision per check on its flagged items with Wilson 95% CIs. Unflagged items give a rough miss rate only.

**AI labels are not human labels.** No AI first-pass labels exist for this sample on the audit machine; the earlier pilot's AI labels were not available here. If AI first-pass labels are added, they go only in `ai_first_pass_NOT_HUMAN`. They must never be copied into the A/B columns, shown to annotators before they label, or used for any reported number.
