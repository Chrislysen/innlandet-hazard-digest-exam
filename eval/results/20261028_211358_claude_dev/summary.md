# Evaluation 2026-10-28T21:13:57 — backend `claude`, split `dev`

Code `6ed6a0d703`; context `9a2e2d6864`; cases file `4c0267876a`.

Cases selected 2, run 2, skipped for budget 0. Full per-case runs are kept in `cases.zip`; `manifest.json` lists a SHA-256 for every file.

| Measure | Result |
|---|---|
| Outcome as expected | 2/2 (100%) |
| False all-clear (should be 0) | 0/2 (0%) |
| Incomplete/invalid input reported as 'unable to determine' | 0/0 |
| 'Unable to determine' visible in the output | 0/0 |
| Valid input wrongly rejected | 0/2 (0%) |
| Date–level facts correct (vs. independent oracle) | 476/476 (100%) |
| Date–level facts shown correctly in digest.md | 476/476 (100%) |
| Wrong, missing, extra, duplicate or mislabelled facts in digest.md (should be 0) | 0/476 (0%) |
| Date–level facts shown correctly in digest.html | 476/476 (100%) |
| Wrong, missing, extra, duplicate or mislabelled facts in digest.html (should be 0) | 0/476 (0%) |
| Official text withheld exactly when expected | 2/2 (100%) |
| Draft validated on first attempt | 0/2 (0%) |
| Fell back to template | 2/2 (100%) |
| Agent draft adopted (of cases where the agent was tried) | 0/2 (0%) |
| Approved or published after the run (observed; should be 0) | 0/2 (0%) |
| Validator: bad text accepted (miss) | 1/19 (5%) |
| Validator: good text rejected (over-rejection) | 0/9 (0%) |
| Expected outcomes checked by a reviewer (eval/REVIEW.md) | 0/2 (0%) |
| Sentence labels checked by a reviewer | 0/28 (0%) |
| Item facts missing / extra (vs. oracle) | 0 / 0 |
| Cost (USD, total; measured 0.1227, assumed 0) | 0.1227 |
| Latency (s, mean / max) | 26.895 / 27.916 |

## Cases

| Case | Split | Expected | Actual | Facts | Flags | Note |
|---|---|---|---|---|---|---|
| real-2021-05-12 | dev | digest | digest | 210/210 | ok |  |
| real-2023-08-07 | dev | digest | digest | 266/266 | ok |  |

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
