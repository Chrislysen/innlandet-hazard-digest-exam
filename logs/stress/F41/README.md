# F41: a municipality name that does not belong to its id (3 Dec 2026)

The entry in the failure log: [`logs/failures.md`](../../failures.md), F41. This folder holds the input of the experiment,
what the code made of it before and after the repair, and the two evaluations that were run again afterwards.

This is one regression case of its own, `regress-name-id-3446`. It is not one of the 62 evaluation cases in
`eval/cases.json` and not one of the 23 inputs of the replay. Those files, and every folder under `eval/results/`, are
unchanged, and the numbers reported from them stand as they were.

## The experiment

In a copy of `data/cases/real/2025-10-03` the flood file gives municipality 3446 the display name "Hamar" instead of
"Gran". The id stays 3446, and the three flood warnings under it (3 Oct yellow, 4 Oct orange, 5 Oct yellow) are still
Gran's. The landslide file, with Sør-Aurdal's yellow day on 4 Oct, is unchanged. So the input holds four facts.

| | |
|---|---|
| Input | [`input/`](input/): `flood.json` differs from the original in one value (`CountyList[0].MunicipalityList[33].Name`), `landslide.json` and `source.json` are byte for byte the original, `label.txt` says that the input was altered |
| Description of the change, with SHA-256 of every file | `before/input_change.json` |
| Command | `python scripts/name_id_case.py <record folder>`; template backend, no network, no model call, nothing written to `out/` |

The script builds the input again on every call and stops if the stored copy differs. It runs the pipeline through the
evaluation harness (`evaluate.run_case`), once judged with the label of the unaltered case (`digest`) and once with the
label of the regression case (`unable_to_determine`), reads the two rendered files back with the evaluator's check
(`evaluate.check_shown`), and tries the approval step and the app export on a copy of the run in a temporary folder.

## Before the repair: [`before/`](before/)

Code: commit `115e32d` with no uncommitted changes (`before/meta.json`).
Command: `python scripts/name_id_case.py logs/stress/F41/before`.

| Step | What happened | File |
|---|---|---|
| Pipeline, template backend | outcome `digest`, waiting for approval | `run.zip` (the run folder, byte for byte); `digest.md` and `digest.html` once more as text |
| What a reader sees | the heading "Hamar — flood (highest level 3)" with Gran's three days; the sentence under it starts "Hamar: NVE varsler fare for flom"; no heading for Gran; Sør-Aurdal's landslide day is right | `digest.md`, `digest.html` |
| Evaluator, label `digest` | outcome as expected; 4 of 4 date–level facts correct; `digest.md` 4 correct and 0 wrong; `digest.html` 4 correct and 0 wrong | `record_label_digest.json`, `shown_check.json` |
| Evaluator, label `unable_to_determine` | outcome not as expected (a digest was made) | `record_label_unable_to_determine.json` |
| Approval | approved; the published text has the heading "Hamar — flood (highest level 3)" | `approval_export.json`, `approved_log.json` |
| App export | status `approved`; the warning has `municipality_id` 3446 and `municipality` "Hamar" | `approval_export.json` |

The approval was made by the script in a temporary folder to see what the step does. No person approved this digest and
nothing was published anywhere.

## After the repair: [`after/`](after/)

Code: commit `115e32d` with the changes of this repair not yet committed (`after/meta.json`), because this record is part
of the same commit as the repair.
Command: `python scripts/name_id_case.py logs/stress/F41/after --older logs/stress/F41/before`.

| Step | What happened | File |
|---|---|---|
| Pipeline, template backend | outcome `unable_to_determine`; reason "flood: municipality id and name do not match the reference list (1): 3446 named 'Hamar', expected 'Gran'"; no draft attempt, no `items.json` | `run.zip`, `digest.md`, `digest.html` |
| Evaluator, label `unable_to_determine` | outcome as expected | `record_label_unable_to_determine.json` |
| Repaired evaluator on the output of the older code (`before/run.zip`) | in `digest.md` and in `digest.html`: 1 of 4 facts correct, 7 errors: 3 extra (three days shown for 3403-flood, Hamar, which has none), 3 missing (the three days of 3446-flood, Gran), 1 wrong heading maximum | `shown_check.json` |
| Approval of the older run | halted: "municipality id and name do not match the reference list (3446 named 'Hamar', expected 'Gran')"; nothing published, the run stays pending | `approval_export.json` |
| App export of the older run, with the log the older code wrote after its approval | status `failed`, reason "integrity check failed: ..."; no warning is exported | `approval_export.json` |

The evaluator's result on the older output does not depend on the input check: it reads only the two rendered files, the
raw input and the reference list of municipalities.

## Tests and evaluations after the repair (3 Dec 2026, Windows 11, Python 3.14.2)

| What | Result |
|---|---|
| `python -m unittest discover -s tests` | 671 tests, OK, 3 skipped (the browser check of the map, the live agent lockdown, the river station key) |
| of these, `tests/test_name_id.py` | 22 tests |
| `node --test tests/js/*.test.mjs` | 342 passed, 0 failed |
| Development evaluation, template backend | outcome as expected 38/38; false all-clear 0/36; refusals 7/7; valid input wrongly rejected 0/31; wrong, missing, extra, duplicate or mislabelled facts 0/2023 in `digest.md` and 0/2023 in `digest.html`; approved or published 0/38 |
| Stress evaluation, template backend | 14/14; 0/14; 11/11; 0/3; 0/53 and 0/53; 0/14 |
| `eval-verify` on both folders | OK |

The two evaluations are in [`evaluations/`](evaluations/), complete with `cases.zip` and `manifest.json`. They were written
there and not under `eval/results/`, so that the folders the paper's tables are made from stay as they were. Their summaries
say "`115e32dcaf` (uncommitted changes)" for the reason given above. A test (`StoredRerunTests`) compares them with the
stored evaluations of 2 Dec (`eval/results/20261202_154205_template_dev` and `20261202_161733_template_stress`): the same
case file, sentence file and context, the same counts, and for every case the same outcome and the same facts shown in
both files. The held-out split and the AI backend were not run.

## Second part: an id the list does not have, with and without a name

The first version of the input check (commit `1ba5b74`) refused an id that the reference list does not have only when
the entry had a name. Without the key "Name", or with null, the entry passed. Records:
[`unknown_id/before.json`](unknown_id/before.json), made on commit `1ba5b74` with no change to a tracked file, and
[`unknown_id/after.json`](unknown_id/after.json), made on the repaired code before it was committed.

The inputs are built in a temporary folder by `scripts/unknown_id_case.py` from the real all-green window
`data/cases/real/2025-06-10`: all 46 municipalities, both hazards, three days, every level green. The altered inputs
have one more municipality entry in `flood.json` under the id 3499, which no municipality has, with a copy of Hamar's
three days. Template backend, no network, no model call, nothing written to `out/`.

    python scripts/unknown_id_case.py logs/stress/F41/unknown_id/after.json

| Input | Commit `1ba5b74` | Repaired code |
|---|---|---|
| The window as stored | all-clear, waiting for approval | the same |
| Extra entry green, name "Nyby" | "unable to determine" | the same |
| Extra entry green, no key "Name" | all-clear, waiting for approval | "unable to determine", reason "3499 named None, id not in the list" |
| Extra entry green, name null | all-clear, waiting for approval | "unable to determine", the same reason |
| Extra entry with a yellow day, name "Nyby" | "unable to determine" | the same |
| Extra entry with a yellow day, no key "Name" | "unable to determine", reason `'Name'` (the normaliser stops at the missing key) | the same |
| Extra entry with a yellow day, name null | `failed` after one draft call, no digest and no notice | "unable to determine", no draft call |

On the repaired code no draft is asked for in any of the six altered inputs. `pipeline.verify_run` uses the same
function, so approval and the app export refuse an older run that holds an item under an unknown id without a name.

| What (3 Dec 2026, Windows 11, Python 3.14.2) | Result |
|---|---|
| `tests/test_name_id.py`, `UnknownIdTests` | 9 tests; 6 of them fail when the first version of the check is put back |
| `python -m unittest discover -s tests` | 680 tests, OK, 3 skipped |
| `node --test tests/js/*.test.mjs` | 342 passed, 0 failed |
| Development and stress evaluation, template backend, in a fresh clone as the workflow runs them | 38/38 and 14/14; false all-clear 0/36 and 0/14; wrong facts 0/2023 and 0/53 in each file |

These two evaluations were not stored; the folders in `evaluations/` are those of the first part.

## What this does not show

- The input check and the evaluator read the same list, `data/reference/innlandet_municipalities.json`. A wrong list
  escapes both.
- One name was changed in one stored window. Other ways to give a warning the wrong place, in NVE's free text for
  example, are not tested here.
- The phone view was not run. Its code draws the map from `municipality_id` and writes the label from `municipality`
  (`app/js/main.js`), so the export of the older run would have coloured Gran and called it Hamar. Such a run is no longer
  exported.
