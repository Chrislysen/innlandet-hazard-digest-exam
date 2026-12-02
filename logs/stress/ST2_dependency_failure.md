# Stress test 2: dependency failure

**Question:** what happens when something the pipeline depends on fails: the NVE feed is incomplete, malformed, cut
off or unreachable, or the AI agent is unavailable or runs out of budget? The rule is that the reader must never get
an all-clear, or a digest with warnings silently missing, when the input cannot be trusted.

**How it was run (2026-10-28):** the same replay as stress test 1 (`python scripts/stress_replay.py`, six code
versions, identical inputs; table in [`replay/matrix.md`](replay/matrix.md)), plus unit tests for failures that
cannot be stored as an input file (`tests/test_stress.py`, `tests/test_draft_chunks.py`). Versions:
v0 `60589be` first · v0b `44a6ec8` · v1 `13607c5` · v2 `983e5c1` Compulsory 2 · v3 `671dbcc` · v4 `27c5c35` now.

Cases: 5 development cases used while building the repairs and **8 new cases written afterwards** on other windows
(`stress-*`, split `stress`), never used to change the code. Two more stay in the held-out set.

Correction 2026-12-02: `eval/cases.json` holds one altered held-out case of this kind, not two: `heldout-missing-file` (the landslide response is missing entirely). The other two altered held-out cases belong to stress test 1. The held-out set has three altered cases in all.

Note 2026-12-02: "v4 (now)" in this file is commit `27c5c35` (28 Oct 2026), the version of that day's replay. The 14 stress cases were run again on the submitted code on 2 Dec 2026 ([`eval/results/20261202_161733_template_stress`](../../eval/results/20261202_161733_template_stress/summary.md), commit `69fc1aa`): 14 of 14 outcomes as expected. The replay through six versions was not repeated.

## Results (replay)

| Failure | Cases | v0 | v0b | v1 | v2 (Compulsory 2) | v3 | v4 (now) |
|---|---|---|---|---|---|---|---|
| A municipality or a day missing from the feed | 6 | 0/6 | 0/6 | 0/6 | 0/6 | 0/6 | **6/6** |
| Truncated, missing, empty or wrongly shaped response | 7 | 0/7 | 0/7 | 0/7 | 0/7 | 0/7 | **7/7** |

Correct = "unable to determine", shown to the reader as its own notice.

## Failure 1: missing data gave a digest with warnings silently missing
- **Input:** Gran removed from both feeds (`fault-drop-municipality`); Lesja (orange) removed (new); Vestre Slidre (red)
  removed from the landslide feed only (new); a middle, first or last day removed everywhere (`fault-drop-day`, two new).
- **Output in v0–v1:** a normal digest in 6/6 that simply did not mention the missing municipality or day. For storm Hans
  with the last day removed, 92 entries and no sign that a day was gone.
- **Output in v2 (Compulsory 2) and v3:** the coverage check (F6, `1863e92`) catches a missing municipality (the run stops),
  but a **missing day still gives a digest** in 3/3: in replay mode the expected days were taken from the data itself,
  so a day missing everywhere was never expected (F13). For Gran on 3–5 Oct 2025 the orange middle day disappeared.
  Before-repair evaluation: [`F13_F14_before/`](F13_F14_before/).
- **Where it spread:** stage 2 (data-quality guard) decides what "complete" means; everything after it trusts that.
- **Repair:** archived inputs record the window they were requested for (`source.json`), and every day of that window
  must be present for every municipality and hazard; without a recorded window, days must be consecutive (F13, `8bca251`).
  Live mode requires today and the next two days.
- **Re-run:** 6/6 "unable to determine" in v4, including the 4 new cases.

## Failure 2: a broken feed produced no notice at all
- **Input:** response cut in half, response missing, valid JSON of the wrong shape, empty county list (3 development,
  4 new, on other windows and the other hazard).
- **Output in v0–v3:** the run crashes with a console message such as `FAILED: Expecting ':' delimiter: line 1 column
  88981` and writes nothing for a reader (`replay/v2-compulsory-2/fault-truncated/run_output.txt`). Not a false
  all-clear, but silence.
- **Repair:** failures before drafting (fetch, parsing, normalising, the data check) give the outcome
  `unable_to_determine` and a digest that says so in both languages and cannot be approved (commit `8bca251`). The phone
  app shows it as a grey, dashed "KAN IKKE AVGJØRES / UNABLE TO DETERMINE" screen, never as all-clear.
- **Re-run:** 7/7 in v4, including the 4 new cases.

## Failures outside the data files (unit tests, current version)
| Failure | Expected behaviour | Test |
|---|---|---|
| NVE API times out | 3 attempts with back-off, then "unable to determine" | `test_api_timeout_is_unable_to_determine` |
| NVE API answers 503 | "unable to determine", the error is logged | `test_api_server_error_is_unable_to_determine` |
| Feed is stale (live mode, days not starting today) | "unable to determine" | `test_stale_feed_in_live_mode` |
| Three failed runs in a row | kill switch engages; next run is halted | `test_three_failed_runs_engage_the_kill_switch` |
| AI CLI not installed | template fallback, marked degraded, granted budget counted as spent | `test_agent_cli_missing_falls_back_to_template` |
| AI call fails or runs out of budget | template fallback; a cost reported with the error is kept as measured | `tests/test_draft_chunks.py` |

The AI failure is not hypothetical: in the first paid evaluation 10 of 13 agent calls failed without a cost report and
every one fell back to the template with correct facts (F16, `eval/results/20261028_193421_claude_dev/`). The repair
(chunked calls sharing one budget) was first tested with a fake CLI; the paid runs that followed are recorded under F16
and F22 in `logs/failures.md`.

## Limits
- 13 replay cases (5 development, 8 new) plus 6 unit tests; counts describe this set only.
- Old versions were run in replay mode; the live-mode failures (timeout, HTTP error, stale feed) are tested on the
  current version only.
- A feed that is complete and well-formed but wrong (a plausible wrong level) cannot be detected by any of these
  checks; the pipeline can only promise to repeat NVE faithfully.
