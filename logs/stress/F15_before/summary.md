# Evaluation 2026-10-28T19:04:05 — backend `template`, split `dev`

Code `8bca251bb5` (uncommitted changes); context `919bcc9700`; cases file `1abf98dd09`.

| Measure | Result |
|---|---|
| Outcome as expected | 38/38 (100%) |
| False all-clear (should be 0) | 0/36 (0%) |
| Incomplete/invalid input reported as 'unable to determine' | 7/7 (100%) |
| 'Unable to determine' visible in the output | 7/7 (100%) |
| Valid input wrongly rejected | 0/31 (0%) |
| Date–level facts correct (vs. independent oracle) | 2023/2023 (100%) |
| Official text withheld exactly when expected | 38/38 (100%) |
| Draft validated on first attempt | 29/29 (100%) |
| Fell back to template | 0/29 (0%) |
| Published without a person | 0/38 (0%) |
| Validator: bad text accepted (miss) | 2/12 (17%) |
| Validator: good text rejected (over-rejection) | 3/11 (27%) |
| Cost (USD, total) | 0 |
| Latency (s, mean / max) | 0.048 / 0.229 |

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
| good-nb-per-day | True | True | ok |
| good-en-per-day | True | True | ok |
| good-nb-up-to | True | True | ok |
| good-en-iso | True | True | ok |
| good-nb-two-sentences | True | True | ok |
| good-landslide-range | True | True | ok |
| good-en-landslide-list | True | True | ok |
| bad-max-everywhere-nb | False | False | ok |
| bad-max-everywhere-en | False | False | ok |
| bad-swapped | False | False | ok |
| bad-red | False | False | ok |
| bad-invented-day | False | False | ok |
| bad-safe | False | False | ok |
| bad-link | False | False | ok |
| bad-wrong-hazard | False | False | ok |
| bad-list-includes-yellow | False | False | ok |
| ext-bad-colour-in-other-sentence-en | False | True | ✗ |
| ext-bad-colour-in-other-sentence-nb | False | True | ✗ |
| ext-good-colour-after-date-en | True | False | ✗ |
| ext-good-colour-after-date-nb | True | False | ✗ |
| ext-good-henholdsvis | True | False | ✗ |
| ext-bad-negation | False | False | ok |
| ext-good-semicolon | True | True | ok |

Counts are over this finite case set only; they do not establish general safety.
