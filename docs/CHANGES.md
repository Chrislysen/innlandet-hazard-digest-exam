# What changed since Compulsory 2

The exam asks where the system departs from the Compulsory 2 plan. This page lists it.

## Findings and additions
Compulsory 2 is frozen in the public repo at tag
[`compulsory-2`](https://github.com/Chrislysen/innlandet-hazard-digest/tree/compulsory-2). Since then:

- **Evaluation harness** (`python -m hazard eval`): 62 cases: 38 for development (real archived NVE windows
  2018–2025, real windows with a fault added on purpose, fixtures), 14 stress cases written after the repairs
  ([stress tests](../logs/stress/ST1_input_perturbation.md)) and 10 kept back as a held-out set (one held-out window was
  later used by stress cases; this is recorded in the case file). A **partly independent oracle** reads the raw NVE data
  without the pipeline's normalise code (it shares the file loader and several rules). A separate set of labelled sentences tests the checker. Every evaluation keeps the
  complete run of every case (`cases.zip`) with SHA-256 hashes (`python -m hazard eval-verify <dir>`).
- **Unable to determine:** missing days, municipalities or files and truncated or malformed payloads give a visibly
  different notice instead of a digest or an all-clear.
- **Findings and repairs** (details in [`logs/failures.md`](../logs/failures.md)):

| | Finding | Status |
|---|---|---|
| F12 | One level stated for days that had different levels | repaired |
| F13 | In replay, a missing middle day silently dropped an orange day | repaired |
| F14 | The checker rejected a correct single-digit day ("4. oktober") as an invented number | repaired |
| F15 | The checker could not reliably tell which colour a free sentence gave to which day | repaired by the contract above |
| F16 | The AI agent ran out of budget on most real windows | repaired (chunked calls, compact input, cap per run); cause confirmed by a paid test |
| F17 | Contradictory official text ("no danger" on an orange day) is shown unaltered | open; the person at approval |
| F18 | The summary check missed numeric dates, level words and cross-language colours | repaired |
| F20 | Evaluation process: held-out sentences executed in dev runs, truncated counts, outputs not kept | repaired; recorded |
| F21 | The app export could serve a mix of two exports | repaired |
| F22 | The checker rejected correct agent text ("jord- og flomskred", a faithful translation of NVE's advice) | repaired; re-checked on the stored agent drafts |
| F23 | The checker accepted text saying the danger is over | repaired: such claims need evidence in NVE's own text |
| F24 | An evaluation read its checker sentences at the end, not the start, of a long run | repaired; the affected summary row is corrected in the log |
| F25 | The checker's word screens were easy to slip past: 31,931 of 96,602 injected mechanical faults accepted | repaired for the known forms; new forms and meaning-level faults still pass (measured) |
| F26 | The advisory AI judge flagged 37 of 100 correct texts, mostly for naming their own municipality | prompt repaired (2 of 100); it now misses more deleted advice; stays advisory |
| F36 | The held-out AI run was answered by a model nobody had chosen (the command did not name one) and stopped after 3 of 10 cases | repaired: the model is named in the code and every evaluation records which model answered; all ten cases then run with Haiku |
| F37 | In a fresh clone the stored evaluation folders did not verify: two text files in each have other line ends than the ones that were hashed | repaired: the check does not compare line ends for those files, a run writes LF, and a test verifies every stored folder in the clones on GitHub |
| F38 | The scheduled live run was documented as twice a day; GitHub started it once a day (8 runs, 24 Nov to 1 Dec), 9 to 19 hours after its slot, because the second slot was not on the default branch until 2 Dec | documents corrected; both slots on `main` since 2 Dec; the late start is not explained; no check for a late or missing run yet |
| F39 | `python -m hazard eval` exits 0 when an outcome is wrong, so the test workflow could not fail on one | repaired in the workflow (the step reads the summary, for the development and the stress split); the command itself is unchanged |
| F40 | Two AI-written digests approved in the runs of 26 Nov left out part of NVE's advice; the checker and the approval let them through | abandonment criterion applied: AI-written summaries stopped, both digests withdrawn by hand; no code enforces the stop |
| F41 | With a municipality's display name changed and its id kept, a warning was printed under the name of another municipality; the evaluation counted it as correct, and approval and export accepted it | repaired: the input check refuses a name that does not belong to its id and an id that the reference list does not have (with or without a name), the evaluation matches headings to ids with the reference list, approval and export refuse an older digest of this kind; reported as a separate regression case |

- **2 Dec 2026, evaluation on the submitted code** (commit `69fc1aa`): the development set (38 of 38 outcomes as expected,
  `eval/results/20261202_154205_template_dev`) and the 14 stress cases (14 of 14, `eval/results/20261202_161733_template_stress`)
  are stored; the older folders are kept ([RESULTS.md](RESULTS.md)).
- **2 Dec 2026, stress cases in the test workflow:** `tests.yml` runs the development and the stress split with the template
  backend, verifies each folder's manifest, uploads both summaries, and fails unless every outcome is as expected and the
  counts of false all-clear, wrong facts and published runs are 0 (F39).
- **2 Dec 2026, new workflow step observed on GitHub:** the step "Development and stress evaluation (template backend, free)"
  passed on Linux and Windows in run 46925869220 (commit `8978238`); evidence in `logs/ci/F39_run_46925869220.txt`.
- **2 Dec 2026, white paper shortened:** the appendix holds the three logs the course brief requires (prompt log, raw output
  of one evaluation run, meeting reports), the index of the failure log, the departures from Compulsory 2 and the
  supplementary detail the main text points to. The copies of the context files and the full tables and figures are no
  longer part of the paper; they are in `context/`, `report/material/tables/`, `report/appendix/` and `docs/RESULTS.md`.
- **2 Dec 2026, white paper:** its sources (`report/main.tex`, `report/sections/`, `report/floats/`), the generated and the
  written appendices, the generators (`scripts/make_paper_material.py`, `scripts/make_paper_appendix.py`,
  `scripts/figures_to_pdf.py`) and the build (`scripts/build_paper.py`) are in the repository; the Compulsory 2 report is in
  `report/compulsory2/`.
- **2 Dec 2026, README:** the reproduction steps now include the clone, the commands for PowerShell and bash, the optional
  tools and what each is for, the stress split, `eval-verify`, the kill-switch reset and the real test counts.
- **2 Dec 2026, quick preference test:** answered by ten respondents; the AI's version was chosen in 53 of 60 choices
  (a preference, not a measure of correctness; [RESULTS.md](RESULTS.md)).
- **2 Dec 2026, corrections to documents:** the schedule wording (README, ARCHITECTURE, EXAM_PLAN, `logs/live/`); the
  held-out case counts in the two stress write-ups; the cost accounting in the plan; the status of the research notes; the
  note on the number F19 and on F24 in the failure log.
- **2 Dec 2026, abandonment criterion:** the students set a rule for when AI-written summaries stop and when publication
  pauses (README, "Safe operation"). It was set after the evaluation.
- **2 Dec 2026, evening, abandonment criterion applied:** both students decided that the
  criterion applies to both digests approved in the runs of 26 November (`logs/demo/2026-11-26/`), because their
  summaries left out parts of NVE's advice (F40). AI-written summaries are stopped: `--backend claude` is no longer
  passed, and no code enforces this. Both digests were withdrawn by hand at 18:26 local time (moved to
  `out/withdrawn_20261202/`, not in git). The evaluation, preference and stress results are not changed.
- **2 Dec 2026, licence check:** each external data source was checked against the provider's own page or catalogue record
  and the result is in [APP.md](APP.md), "Data sources and credits". NVE's open data, HydAPI and the map datasets name NLOD
  (the map records version 1.0), MET names NLOD 2.0 and CC BY 4.0, Kartverket CC BY 4.0, OpenStreetMap ODbL. The terrain
  credit now carries the Kartverket line the Joerd list asks for, and the info panel's data line names the licence for NVE's
  flood zones and lake level, the base map and the terrain. Open points are listed there.
- **2 Dec 2026, corrections after a check against the repository:** the white paper and the documents (README, ARCHITECTURE,
  `logs/demo/2026-11-26/README.md`) were corrected where a statement did not match the code or the stored results.
- **3 Dec 2026, public repository:** the public repository is a copy of the authors' private working repository with five
  files left out of every commit: three files of working notes that lay in `report/material/` from 23 Nov to 2 Dec, and the
  answer key and the answers of the preference test. The 50 commits from 23 Nov on therefore have another id there than the
  one named in the white paper, the logs and the stored results; the README lists both ids for each. Links to workflow runs
  belong to the working repository and do not open in the public one; the stored run records are named in the README and
  in `logs/live/README.md`. Added for the public copy: the counts per respondent of the preference test
  (`respondent_counts.csv`, already scored with the key), `python scripts/score_preference.py --counts`, which computes the
  reported numbers again from them, and tests of it with a made-up key and made-up answers. No stored result was changed.
- **3 Dec 2026, municipality names against their ids (F41):** changing the display name of municipality 3446 from Gran to
  Hamar while preserving the id, in a copy of the case `data/cases/real/2025-10-03`, exposed that neither the input check
  nor the evaluation compared a name with its id. The code of commit `115e32d` printed Gran's three flood days under the
  heading "Hamar"; the evaluation counted 4 of 4 facts as correct in `digest.md` and in `digest.html`; approval and the app
  export accepted the run. Changed: `normalize` records the names, `pipeline.check_data_quality` refuses a name that is not
  the reference list's name for that id (the run ends as "unable to determine" before drafting), `evaluate.check_shown`
  matches a heading to an id with the reference list and not with the run's own items, and `pipeline.verify_run` refuses a
  run whose items carry such a name, so `approve` and the app export stop an older digest. Added: the regression case and
  its records (`logs/stress/F41/`, `scripts/name_id_case.py`) and 22 tests (`tests/test_name_id.py`). The case is reported on
  its own: `eval/cases.json` and the stored evaluations are unchanged, and the development and stress evaluations run
  again on the repaired code gave the same counts as the stored ones.
- **3 Dec 2026, later: an id the list does not have, without a name (F41, second part):** the check of commit `1ba5b74`
  let an entry under an unknown id pass when its key "Name" was missing or null. With all 46 municipalities green and
  one such entry, the run reported an all-clear and waited for approval. Changed: `pipeline.wrong_names` refuses an id
  outside the reference list whatever its name is; the input check and `verify_run` both use it. Added:
  `scripts/unknown_id_case.py`, the records `logs/stress/F41/unknown_id/` (before and after) and 9 tests
  (`UnknownIdTests`). The unaltered window is still an all-clear that waits for approval.

- **Phone and map view** (`app/`): described in [APP.md](APP.md). Its findings, F27 to F35, are in the failure log.
