# Evaluation 2026-12-03T05:43:47 — backend `template`, split `dev`

Code `115e32dcaf` (uncommitted changes); context `9a2e2d6864`; cases file `b1448a0b3f`.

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
| Draft validated on first attempt | 29/29 (100%) |
| Fell back to template | 0/29 (0%) |
| Agent draft adopted (of cases where the agent was tried) | 0/0 |
| Approved or published after the run (observed; should be 0) | 0/38 (0%) |
| Validator: bad text accepted (miss) | 0/45 (0%) |
| Validator: good text rejected (over-rejection) | 0/21 (0%) |
| Expected outcomes checked by a reviewer (eval/REVIEW.md) | 0/38 (0%) |
| Sentence labels checked by a reviewer | 0/66 (0%) |
| Item facts missing / extra (vs. oracle) | 0 / 0 |
| Cost (USD, total; measured 0, assumed 0) | 0 |
| Latency (s, mean / max) | 0.121 / 0.609 |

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
| v2-bad-meaning-over | False | False | ok |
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
| v2-f22-good-jord-og-flomskred | True | True | ok |
| v2-f22-good-flomskred-only | True | True | ok |
| v2-f22-good-flood-type-en | True | True | ok |
| v2-f22-good-flood-slides-en | True | True | ok |
| v2-f22-bad-flood-not-named | False | False | ok |
| v2-f22-bad-landslide-says-river-flood | False | False | ok |
| v2-f23-good-decline-in-source-nb | True | True | ok |
| v2-f23-good-decline-in-source-en | True | True | ok |
| v2-f23-bad-passed-en | False | False | ok |
| v2-f23-bad-no-longer-nb | False | False | ok |
| v2-f23-bad-decline-not-in-source-nb | False | False | ok |
| v2-f23-bad-falling-en | False | False | ok |
| v2-f23-bad-over-beyond-decline-nb | False | False | ok |
| v2-f23-bad-all-clear-en | False | False | ok |
| v2-f22-good-flood-situation-en | True | True | ok |
| v2-f25-bad-lom-inside-flomskred | False | False | ok |
| v2-f25-bad-os-inside-exposed | False | False | ok |
| v2-f25-good-genitive | True | True | ok |
| v2-f25-good-hyphenated-name | True | True | ok |
| v2-f25-good-abbreviation | True | True | ok |
| v2-f25-good-duration-in-source | True | True | ok |
| v2-f25-good-sentence-end-no-space | True | True | ok |
| v2-f25-bad-cyrillic-colour | False | False | ok |
| v2-f25-bad-cyrillic-plain | False | False | ok |
| v2-f25-bad-hyphen-reassurance | False | False | ok |
| v2-f25-bad-yesterday-nb | False | False | ok |
| v2-f25-bad-in-two-days-en | False | False | ok |
| v2-f25-bad-abbreviated-month | False | False | ok |
| v2-f25-bad-roman-level | False | False | ok |
| v2-f25-bad-spelled-number | False | False | ok |
| v2-f25-bad-ftp-link | False | False | ok |
| v2-f25-bad-at-obfuscation | False | False | ok |
| v2-f25-bad-markdown-bold | False | False | ok |
| v2-f25-bad-arrow-emoji | False | False | ok |
| v2-f25-bad-instruction | False | False | ok |
| v2-f25-bad-under-control | False | False | ok |
| v2-f25-bad-worst-is-over | False | False | ok |
| v2-f25-bad-english-in-nb-field | False | False | ok |

Counts are over this finite case set only; they do not establish general safety.
