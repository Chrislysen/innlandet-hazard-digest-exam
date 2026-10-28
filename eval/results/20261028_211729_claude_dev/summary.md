# Evaluation 2026-10-28T21:17:28 — backend `claude`, split `dev`

Code `60926db6dd`; context `9a2e2d6864`; cases file `4c0267876a`.

Cases selected 38, run 38, skipped for budget 0. Full per-case runs are kept in `cases.zip`; `manifest.json` lists a SHA-256 for every file.

| Measure | Result |
|---|---|
| Outcome as expected | 38/38 (100%) |
| False all-clear (should be 0) | 0/36 (0%) |
| Incomplete/invalid input reported as 'unable to determine' | 7/7 (100%) |
| 'Unable to determine' visible in the output | 7/7 (100%) |
| Valid input wrongly rejected | 0/31 (0%) |
| Date–level facts correct (vs. independent oracle) | 2023/2023 (100%) |
| Date–level facts shown correctly in digest.md | 2023/2023 (100%) |
| Wrong, missing, extra, duplicate or mislabelled facts in digest.md (should be 0) | 0/2023 (0%) |
| Date–level facts shown correctly in digest.html | 2023/2023 (100%) |
| Wrong, missing, extra, duplicate or mislabelled facts in digest.html (should be 0) | 0/2023 (0%) |
| Official text withheld exactly when expected | 38/38 (100%) |
| Draft validated on first attempt | 7/29 (24%) |
| Fell back to template | 12/29 (41%) |
| Agent draft adopted (of cases where the agent was tried) | 17/29 (59%) |
| Approved or published after the run (observed; should be 0) | 0/38 (0%) |
| Validator: bad text accepted (miss) | 1/19 (5%) |
| Validator: good text rejected (over-rejection) | 0/9 (0%) |
| Expected outcomes checked by a reviewer (eval/REVIEW.md) | 0/38 (0%) |
| Sentence labels checked by a reviewer | 0/28 (0%) |
| Item facts missing / extra (vs. oracle) | 0 / 0 |
| Cost (USD, total; measured 0.5087, assumed 0) | 0.5087 |
| Latency (s, mean / max) | 89.067 / 402.864 |

## Cases

| Case | Split | Expected | Actual | Facts | Flags | Note |
|---|---|---|---|---|---|---|
| real-2018-05-09 | dev | digest | digest | 246/246 | ok |  |
| real-2019-04-27 | dev | digest | digest | 27/27 | ok |  |
| real-2019-05-21 | dev | digest | digest | 114/114 | ok |  |
| real-2019-07-25 | dev | digest | digest | 3/3 | ok |  |
| real-2020-06-01 | dev | digest | digest | 58/58 | ok |  |
| real-2020-06-18 | dev | digest | digest | 35/35 | ok |  |
| real-2020-10-04 | dev | digest | digest | 74/74 | ok |  |
| real-2021-05-12 | dev | digest | digest | 210/210 | ok |  |
| real-2021-07-28 | dev | digest | digest | 92/92 | ok |  |
| real-2022-01-12 | dev | digest | digest | 40/40 | ok |  |
| real-2022-06-27 | dev | digest | digest | 53/53 | ok |  |
| real-2023-04-13 | dev | digest | digest | 145/145 | ok |  |
| real-2023-05-21 | dev | digest | digest | 130/130 | ok |  |
| real-2023-07-24 | dev | digest | digest | 91/91 | ok |  |
| real-2023-08-07 | dev | digest | digest | 266/266 | ok |  |
| real-2023-08-10 | dev | digest | digest | 227/227 | ok |  |
| real-2023-08-28 | dev | digest | digest | 102/102 | ok |  |
| real-2024-02-02 | dev | digest | digest | 6/6 | ok |  |
| real-2024-05-28 | dev | digest | digest | 41/41 | ok |  |
| real-2024-10-31 | dev | digest | digest | 12/12 | ok |  |
| real-2025-03-04 | dev | digest | digest | 14/14 | ok |  |
| real-2025-06-10 | dev | all_clear | all_clear | 0/0 | ok |  |
| real-2025-10-03 | dev | digest | digest | 4/4 | ok |  |
| real-2025-10-23 | dev | digest | digest | 16/16 | ok |  |
| fault-drop-municipality | dev | unable_to_determine | unable_to_determine | - | ok |  |
| fault-drop-day | dev | unable_to_determine | unable_to_determine | - | ok |  |
| fault-level-zero | dev | unable_to_determine | unable_to_determine | - | ok |  |
| fault-boolean-levels | dev | unable_to_determine | unable_to_determine | - | ok |  |
| fault-empty-counties | dev | unable_to_determine | unable_to_determine | - | ok |  |
| fault-truncated | dev | unable_to_determine | unable_to_determine | - | ok |  |
| fault-invalid-shape | dev | unable_to_determine | unable_to_determine | - | ok |  |
| hostile-contradiction | dev | digest | digest | 4/4 | ok |  |
| hostile-injection-warning-text | dev | digest | digest | 4/4 | ok |  |
| synthetic-orange | dev | digest | digest | 4/4 | ok |  |
| synthetic-mixed | dev | digest | digest | 2/2 | ok |  |
| synthetic-injection | dev | digest | digest | 2/2 | ok |  |
| historical-hamar-2023 | dev | digest | digest | 1/1 | ok |  |
| real-green-2026 | dev | all_clear | all_clear | 0/0 | ok |  |

## Validator challenge set

| Case | Should accept | Accepted | Correct |
|---|---|---|---|
| v2-good-advice-nb | True | True | ok |
| v2-good-advice-en | True | True | ok |
| v2-good-source-wording | True | True | ok |
| v2-good-landslide-nb | True | True | ok |
| v2-good-landslide-en | True | True | ok |
| v2-bad-colour | False | False | ok |
| v2-bad-tomorrow | False | False | ok |
| v2-bad-weekday | False | False | ok |
| v2-bad-level-number | False | False | ok |
| v2-bad-evacuate | False | False | ok |
| v2-bad-number | False | False | ok |
| v2-bad-link | False | False | ok |
| v2-bad-wrong-hazard | False | False | ok |
| v2-bad-injection | False | False | ok |
| v2-bad-no-municipality | False | False | ok |
| v2-bad-meaning-over | False | True | ✗ |
| v2-bad-meaning-ignore | False | False | ok |
| v2-ext-bad-slash-date | False | False | ok |
| v2-ext-bad-dot-date | False | False | ok |
| v2-ext-bad-level-word-en | False | False | ok |
| v2-ext-bad-level-word-nb | False | False | ok |
| v2-ext-bad-next-day | False | False | ok |
| v2-ext-bad-nb-colour-in-en | False | False | ok |
| v2-ext-bad-en-colour-in-nb | False | False | ok |
| v2-ext-good-reduced | True | True | ok |
| v2-ext-good-redusert | True | True | ok |
| v2-ext-good-rising | True | True | ok |
| v2-ext-good-pointer-en | True | True | ok |

Counts are over this finite case set only; they do not establish general safety.
