# Live runs

One unattended run per day of the pipeline against the live NVE API (template backend, up to the human gate).
Written by `scripts/collect_live_runs.py` from the GitHub Actions runs of `.github/workflows/live.yml` (all branches); the full records are in `runs.json`. Nothing in these runs was approved or published.

Streak is the number of failed runs in a row before and after the run. `ENGAGED` means the KILL file existed: a run that finds it is halted without fetching (outcome `halted`). Runs marked simulated outage fetch from an unreachable address on purpose, to show the kill switch. Outcome `unable_to_determine` is the correct result when the data cannot be fetched or is incomplete; it is not an all-clear. Trigger `schedule` is the daily run, `workflow_dispatch` a person starting it; `push` runs are the demonstration before the workflow was on the default branch, where dispatch is not possible.

| Date (UTC) | Trigger | Outcome | Items | Streak | KILL | Notes | Run |
|---|---|---|---|---|---|---|---|
| 2026-11-23 17:34 | push | all_clear | 0 | 0 -> 0 | off |  | [45229168544](https://github.com/Chrislysen/innlandet-hazard-digest-exam/actions/runs/45229168544) |
| 2026-11-23 17:35 | push | unable_to_determine | n/a | 0 -> 1 | off | simulated outage | [45229299123](https://github.com/Chrislysen/innlandet-hazard-digest-exam/actions/runs/45229299123) |
| 2026-11-23 17:36 | push | unable_to_determine | n/a | 1 -> 2 | off | simulated outage | [45229468844](https://github.com/Chrislysen/innlandet-hazard-digest-exam/actions/runs/45229468844) |
| 2026-11-23 17:37 | push | unable_to_determine | n/a | 2 -> 3 | off -> ENGAGED | simulated outage | [45229614267](https://github.com/Chrislysen/innlandet-hazard-digest-exam/actions/runs/45229614267) |
| 2026-11-23 17:37 | push | halted | n/a | 3 -> 3 | ENGAGED |  | [45229723904](https://github.com/Chrislysen/innlandet-hazard-digest-exam/actions/runs/45229723904) |
| 2026-11-23 17:38 | push | all_clear | 0 | 3 -> 0 | ENGAGED -> off | human reset | [45229811290](https://github.com/Chrislysen/innlandet-hazard-digest-exam/actions/runs/45229811290) |
| 2026-11-23 17:38 | push | all_clear | 0 | 0 -> 0 | off |  | [45229879024](https://github.com/Chrislysen/innlandet-hazard-digest-exam/actions/runs/45229879024) |
| 2026-11-24 08:26 | workflow_dispatch | all_clear | 0 | 0 -> 0 | off |  | [45356058396](https://github.com/Chrislysen/innlandet-hazard-digest-exam/actions/runs/45356058396) |
