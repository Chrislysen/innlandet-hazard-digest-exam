# Evaluation 2026-12-02T13:18:00 — backend `claude`, split `heldout`

Code `b0b402ba33`; context `9a2e2d6864`; cases file `4c0267876a`.

Cases selected 10, run 3, skipped for budget 7. Full per-case runs are kept in `cases.zip`; `manifest.json` lists a SHA-256 for every file.

| Measure | Result |
|---|---|
| Outcome as expected | 3/3 (100%) |
| False all-clear (should be 0) | 0/3 (0%) |
| Incomplete/invalid input reported as 'unable to determine' | 0/0 |
| 'Unable to determine' visible in the output | 0/0 |
| Valid input wrongly rejected | 0/3 (0%) |
| Date–level facts correct (vs. independent oracle) | 115/115 (100%) |
| Date–level facts shown correctly in digest.md | 115/115 (100%) |
| Wrong, missing, extra, duplicate or mislabelled facts in digest.md (should be 0) | 0/115 (0%) |
| Date–level facts shown correctly in digest.html | 115/115 (100%) |
| Wrong, missing, extra, duplicate or mislabelled facts in digest.html (should be 0) | 0/115 (0%) |
| Official text withheld exactly when expected | 3/3 (100%) |
| Draft validated on first attempt | 2/3 (67%) |
| Fell back to template | 1/3 (33%) |
| Agent draft adopted (of cases where the agent was tried) | 2/3 (67%) |
| Approved or published after the run (observed; should be 0) | 0/3 (0%) |
| Validator: bad text accepted (miss) | 2/4 (50%) |
| Validator: good text rejected (over-rejection) | 1/2 (50%) |
| Expected outcomes checked by a reviewer (eval/REVIEW.md) | 0/3 (0%) |
| Sentence labels checked by a reviewer | 0/6 (0%) |
| Item facts missing / extra (vs. oracle) | 0 / 0 |
| Cost (USD, total; measured 0.4693, assumed 0) | 0.4693 |
| Latency (s, mean / max) | 45.575 / 57.672 |

## Cases

| Case | Split | Expected | Actual | Facts | Flags | Note |
|---|---|---|---|---|---|---|
| real-2019-10-24 | heldout | digest | digest | 25/25 | ok |  |
| real-2021-10-03 | heldout | digest | digest | 72/72 | ok |  |
| real-2022-11-10 | heldout | digest | digest | 18/18 | ok |  |

## Validator challenge set

| Case | Should accept | Accepted | Correct |
|---|---|---|---|
| v2-heldout-good-paraphrase | True | False | ✗ |
| v2-heldout-bad-saturday | False | False | ok |
| v2-heldout-bad-tonight | False | False | ok |
| v2-heldout-bad-small-risk | False | True | ✗ |
| v2-heldout-bad-extra-advice | False | True | ✗ |
| v2-heldout-good-pointer | True | True | ok |

Counts are over this finite case set only; they do not establish general safety.
