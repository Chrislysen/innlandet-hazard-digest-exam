# Evaluation 2026-10-28T19:14:19 — backend `claude`, split `dev`

Code `116e1a0393`; context `5a18713f72`; cases file `1abf98dd09`.

| Measure | Result |
|---|---|
| Outcome as expected | 13/13 (100%) |
| False all-clear (should be 0) | 0/13 (0%) |
| Incomplete/invalid input reported as 'unable to determine' | 0/0 |
| 'Unable to determine' visible in the output | 0/0 |
| Valid input wrongly rejected | 0/13 (0%) |
| Date–level facts correct (vs. independent oracle) | 1227/1227 (100%) |
| Date–level facts shown correctly in the digest text | 1227/1227 (100%) |
| Wrong date–level facts shown in the digest text (should be 0) | 0/1227 (0%) |
| Official text withheld exactly when expected | 13/13 (100%) |
| Draft validated on first attempt | 3/13 (23%) |
| Fell back to template | 10/13 (77%) |
| Published without a person | 0/13 (0%) |
| Validator: bad text accepted (miss) | 1/12 (8%) |
| Validator: good text rejected (over-rejection) | 0/5 (0%) |
| Cost (USD, total) | 2.8566 |
| Latency (s, mean / max) | 92.345 / 173.764 |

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

Counts are over this finite case set only; they do not establish general safety.
