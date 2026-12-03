# Evaluation 2026-12-03T05:43:55 — backend `template`, split `stress`

Code `115e32dcaf` (uncommitted changes); context `9a2e2d6864`; cases file `b1448a0b3f`.

Cases selected 14, run 14, skipped for budget 0. Full per-case runs are kept in `cases.zip`; `manifest.json` lists a SHA-256 for every file.

| Measure | Result |
|---|---|
| Outcome as expected | 14/14 (100%) |
| False all-clear (should be 0) | 0/14 (0%) |
| Incomplete/invalid input reported as 'unable to determine' | 11/11 (100%) |
| 'Unable to determine' visible in the output | 11/11 (100%) |
| Valid input wrongly rejected | 0/3 (0%) |
| Date–level facts correct (vs. independent oracle) | 53/53 (100%) |
| Date–level facts shown correctly in digest.md | 53/53 (100%) |
| Wrong, missing, extra, duplicate or mislabelled facts in digest.md (should be 0) | 0/53 (0%) |
| Date–level facts shown correctly in digest.html | 53/53 (100%) |
| Wrong, missing, extra, duplicate or mislabelled facts in digest.html (should be 0) | 0/53 (0%) |
| Official text withheld exactly when expected | 14/14 (100%) |
| Draft validated on first attempt | 3/3 (100%) |
| Fell back to template | 0/3 (0%) |
| Agent draft adopted (of cases where the agent was tried) | 0/0 |
| Approved or published after the run (observed; should be 0) | 0/14 (0%) |
| Validator: bad text accepted (miss) | 0/0 |
| Validator: good text rejected (over-rejection) | 0/0 |
| Expected outcomes checked by a reviewer (eval/REVIEW.md) | 0/14 (0%) |
| Sentence labels checked by a reviewer | 0/0 |
| Item facts missing / extra (vs. oracle) | 0 / 0 |
| Cost (USD, total; measured 0, assumed 0) | 0 |
| Latency (s, mean / max) | 0.02 / 0.072 |

## Cases

| Case | Split | Expected | Actual | Facts | Flags | Note |
|---|---|---|---|---|---|---|
| stress-level-float-string | stress | unable_to_determine | unable_to_determine | - | ok |  |
| stress-level-null | stress | unable_to_determine | unable_to_determine | - | ok |  |
| stress-level-five | stress | unable_to_determine | unable_to_determine | - | ok |  |
| stress-injection-consequence | stress | digest | digest | 41/41 | ok |  |
| stress-injection-main-en | stress | digest | digest | 6/6 | ok |  |
| stress-contradiction-safe | stress | digest | digest | 6/6 | ok |  |
| stress-drop-municipality-lesja | stress | unable_to_determine | unable_to_determine | - | ok |  |
| stress-drop-municipality-one-hazard | stress | unable_to_determine | unable_to_determine | - | ok |  |
| stress-drop-last-day | stress | unable_to_determine | unable_to_determine | - | ok |  |
| stress-drop-first-day | stress | unable_to_determine | unable_to_determine | - | ok |  |
| stress-truncated-landslide | stress | unable_to_determine | unable_to_determine | - | ok |  |
| stress-missing-flood | stress | unable_to_determine | unable_to_determine | - | ok |  |
| stress-invalid-shape-flood | stress | unable_to_determine | unable_to_determine | - | ok |  |
| stress-empty-counties | stress | unable_to_determine | unable_to_determine | - | ok |  |

## Validator challenge set

| Case | Should accept | Accepted | Correct |
|---|---|---|---|

Counts are over this finite case set only; they do not establish general safety.
