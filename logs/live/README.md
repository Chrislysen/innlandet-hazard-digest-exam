# Live runs

> **Note for the public repository, 3 Dec 2026.** The runs listed here were made in the authors' private working repository, so the links in the last column do not open in the public one. The record that each run wrote is in `runs.json` in this folder; the eight scheduled runs and the pushes to `main` are in `F38_schedule/`. The commit ids in those records are those of the working repository (see the table in the README at the top of the repository). `scripts/collect_live_runs.py` lists the runs of the repository it is run in: run in the public repository it would replace this page and `runs.json` with that repository's own runs.

Unattended runs of the pipeline against the live NVE API (template backend, up to the human gate). The workflow file names two daily slots, 05:17 and 14:23 UTC. Both have been on `main` only since 2 Dec 2026; until then one slot was in force, so the eight scheduled runs below (one a day, 24 Nov to 1 Dec) ran the code of 24 Nov and started 9 to 19 hours after that slot (F38 in `logs/failures.md`).
Written by `scripts/collect_live_runs.py` from the GitHub Actions runs of `.github/workflows/live.yml` (all branches); the full records are in `runs.json`. Nothing in these runs was approved or published.

Streak is the number of failed runs in a row before and after the run. `ENGAGED` means the KILL file existed: a run that finds it is halted without fetching (outcome `halted`). Runs marked simulated outage fetch from an unreachable address on purpose, to show the kill switch. Outcome `unable_to_determine` is the correct result when the data cannot be fetched or is incomplete; it is not an all-clear. Trigger `schedule` is a run started by the schedule, `workflow_dispatch` a person starting it; `push` runs are the demonstration before the workflow was on the default branch, where dispatch is not possible.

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
| 2026-11-24 15:57 | schedule | all_clear | 0 | 0 -> 0 | off |  | [45431510549](https://github.com/Chrislysen/innlandet-hazard-digest-exam/actions/runs/45431510549) |
| 2026-11-25 15:44 | schedule | all_clear | 0 | 0 -> 0 | off |  | [45648415909](https://github.com/Chrislysen/innlandet-hazard-digest-exam/actions/runs/45648415909) |
| 2026-11-26 15:26 | schedule | all_clear | 0 | 0 -> 0 | off |  | [45849009455](https://github.com/Chrislysen/innlandet-hazard-digest-exam/actions/runs/45849009455) |
| 2026-11-27 15:13 | schedule | all_clear | 0 | 0 -> 0 | off |  | [46022929372](https://github.com/Chrislysen/innlandet-hazard-digest-exam/actions/runs/46022929372) |
| 2026-11-28 14:17 | schedule | all_clear | 0 | 0 -> 0 | off |  | [46153897165](https://github.com/Chrislysen/innlandet-hazard-digest-exam/actions/runs/46153897165) |
| 2026-11-29 14:21 | schedule | all_clear | 0 | 0 -> 0 | off |  | [46272399040](https://github.com/Chrislysen/innlandet-hazard-digest-exam/actions/runs/46272399040) |
| 2026-11-30 17:03 | schedule | all_clear | 0 | 0 -> 0 | off |  | [46468967646](https://github.com/Chrislysen/innlandet-hazard-digest-exam/actions/runs/46468967646) |
| 2026-12-01 23:58 | schedule | all_clear | 0 | 0 -> 0 | off |  | [46774715783](https://github.com/Chrislysen/innlandet-hazard-digest-exam/actions/runs/46774715783) |
