# Evaluation 2026-10-28T20:36:07 — backend `template`, split `stress`

Code `b5950d79e6` (uncommitted changes); context `5a18713f72`; cases file `ba8c983a01`.

| Measure | Result |
|---|---|
| Outcome as expected | 14/14 (100%) |
| False all-clear (should be 0) | 0/14 (0%) |
| Incomplete/invalid input reported as 'unable to determine' | 11/11 (100%) |
| 'Unable to determine' visible in the output | 11/11 (100%) |
| Valid input wrongly rejected | 0/3 (0%) |
| Date–level facts correct (vs. independent oracle) | 53/53 (100%) |
| Date–level facts shown correctly in the digest text | 53/53 (100%) |
| Wrong date–level facts shown in the digest text (should be 0) | 0/53 (0%) |
| Official text withheld exactly when expected | 14/14 (100%) |
| Draft validated on first attempt | 3/3 (100%) |
| Fell back to template | 0/3 (0%) |
| Published without a person | 0/14 (0%) |
| Validator: bad text accepted (miss) | 0/0 |
| Validator: good text rejected (over-rejection) | 0/0 |
| Expected outcomes checked by a reviewer (eval/REVIEW.md) | 0/14 (0%) |
| Sentence labels checked by a reviewer | 0/0 |
| Cost (USD, total) | 0 |
| Latency (s, mean / max) | 0.017 / 0.05 |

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
