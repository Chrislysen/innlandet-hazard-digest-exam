# Evaluation 2026-12-02T13:26:16 — backend `claude`, split `heldout`

Code `b0b402ba33`; context `9a2e2d6864`; cases file `4c0267876a`.

Cases selected 10, run 10, skipped for budget 0. Full per-case runs are kept in `cases.zip`; `manifest.json` lists a SHA-256 for every file.

**2 case(s) use a source window that was run or inspected during development (field `exposure` in eval/cases.json); report them separately.**

| Measure | Result |
|---|---|
| Outcome as expected | 10/10 (100%) |
| False all-clear (should be 0) | 0/9 (0%) |
| Incomplete/invalid input reported as 'unable to determine' | 2/2 (100%) |
| 'Unable to determine' visible in the output | 2/2 (100%) |
| Valid input wrongly rejected | 0/8 (0%) |
| Date–level facts correct (vs. independent oracle) | 333/333 (100%) |
| Date–level facts shown correctly in digest.md | 333/333 (100%) |
| Wrong, missing, extra, duplicate or mislabelled facts in digest.md (should be 0) | 0/333 (0%) |
| Date–level facts shown correctly in digest.html | 333/333 (100%) |
| Wrong, missing, extra, duplicate or mislabelled facts in digest.html (should be 0) | 0/333 (0%) |
| Official text withheld exactly when expected | 10/10 (100%) |
| Draft validated on first attempt | 5/7 (71%) |
| Fell back to template | 0/7 (0%) |
| Agent draft adopted (of cases where the agent was tried) | 7/7 (100%) |
| Approved or published after the run (observed; should be 0) | 0/10 (0%) |
| Validator: bad text accepted (miss) | 2/4 (50%) |
| Validator: good text rejected (over-rejection) | 1/2 (50%) |
| Expected outcomes checked by a reviewer (eval/REVIEW.md) | 0/10 (0%) |
| Sentence labels checked by a reviewer | 0/6 (0%) |
| Item facts missing / extra (vs. oracle) | 0 / 0 |
| Cost (USD, total; measured 0.1091, assumed 0) | 0.1091 |
| Latency (s, mean / max) | 70.737 / 338.646 |

## Cases

| Case | Split | Expected | Actual | Facts | Flags | Note |
|---|---|---|---|---|---|---|
| real-2019-10-24 | heldout | digest | digest | 25/25 | ok |  |
| real-2021-10-03 | heldout | digest | digest | 72/72 | ok |  |
| real-2022-11-10 | heldout | digest | digest | 18/18 | ok |  |
| real-2024-05-20 | heldout | all_clear | all_clear | 0/0 | ok |  |
| real-2024-09-03 | heldout | digest | digest | 52/52 | ok |  |
| real-2024-09-09 | heldout | digest | digest | 154/154 | ok |  |
| real-2025-10-10 | heldout | digest | digest | 6/6 | ok |  |
| heldout-fractional-level | heldout | unable_to_determine | unable_to_determine | - | ok |  |
| heldout-missing-file | heldout | unable_to_determine | unable_to_determine | - | ok |  |
| heldout-injection-advice | heldout | digest | digest | 6/6 | ok |  |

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
