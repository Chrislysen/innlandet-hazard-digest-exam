# Failure log (honest reporting — PDF 3.3: >=3 real failures and >=2 successful repairs score higher)

Format: what failed -> how we noticed -> why (propagation) -> repair -> evidence it holds.

## F1 — "tool-less" agent was not tool-less (permission scoping) — 2026-10-28
- **What:** `claude -p --tools ""` still exposed MCP tools (Google Drive share/trash, Docs) to the drafting agent.
- **Noticed:** debugging an unrelated CLI failure; init event listed the tools.
- **Why it matters:** an injected instruction in warning text could have reached tools with write access.
- **Repair:** added `--strict-mcp-config --setting-sources "" --disable-slash-commands`. Verified via stream-json init event: `tools: [] mcp: [] skills: []`.
- **Status:** repaired. `draft.verify_lockdown()` + `AgentLockdownTests` assert the init event lists zero tools, MCP servers and skills (run with `RUN_LIVE_TESTS=1`).

## F2 — agent stage crashed on first real call; pipeline degraded gracefully — 2026-10-28
- **What:** first `--backend claude` run exited 1 with empty stderr (the cause was the tool/MCP flags + output-format handling).
- **Effect:** pipeline fell back to the deterministic template, marked `degraded: true`, output still validated.
- **Repair:** fixed CLI flags; parser now handles both dict and event-array JSON output and surfaces `is_error`.
- **Status:** repaired; the fallback path itself worked as designed (absorbed failure).

## F3 — terminal/curl corrupted Norwegian characters (æøå) — 2026-10-28
- **What:** payloads saved with curl in Git Bash showed `Gr�nt niv�`; the API actually returns correct UTF-8.
- **Repair:** all fetching via Python `urllib` + explicit UTF-8; fixtures regenerated.
- **Status:** repaired.

## F4 — design flaw: the model decided which official advice survived; long official text was truncated — 2026-10-28
- **What:** the digest contained only the agent's paraphrase, and source text was cut at 1200 chars. NVE asks that complete warning information be retained.
- **Noticed:** external review of the project, checked by us against the assignment and the API.
- **Repair:** `normalize` keeps the complete official fields verbatim (`Item.official`); `render` appends them unaltered under each entry. Test `test_complete_official_text_is_kept_unaltered` fails if any official sentence is dropped.

## F5 — English text looked official — 2026-10-28
- **What:** the English was agent-written but unlabelled. On a real warning the official NO and EN versions differ materially, so English cannot be treated as a translation of the official text.
- **Repair:** every English summary is labelled "Unofficial English summary; NVE's own English text can differ."

## F6 — missing, unassessed or incomplete data could become "no warnings" — 2026-10-28 (second and third external review)
- **What (round 1):** the guard only counted municipality rows. Removed warning lists, level 0, invalid levels or stale data still gave a countywide all-clear.
- **First repair was only partial:** it required >= 40 municipalities per hazard with an assessed level and, live, that any warning covered today.
- **What (round 3):** a third review reproduced that removing Hamar from both hazards, making Hamar's flood level 0, or removing the later forecast days everywhere still produced a successful "next three days" all-clear. Confirmed here: the previous commit (13607c5) accepted all three.
- **Final repair:** reference list of the 46 expected municipality ids (`data/reference/`); for EVERY hazard each expected id needs an assessed level (1-4) for EVERY expected day (live: today and the next two; replay: the snapshot's baseline days). Otherwise the run fails with a message naming what is missing. The all-clear text states the dates it covers. The synthetic and historical fixtures were rebuilt so the non-warning days stay green.
- **Round 4 (small):** in replay mode, with 29 Oct removed, the all-clear printed "2026-10-28 – 2026-10-30", implying the missing day was covered. Non-consecutive days are now listed separately and never bridged (`test_replay_gap_in_the_middle_is_not_bridged`, `test_span_formatting`). Live mode already rejected this case.
- **Proof:** `CoverageIsCompleteTests` (9 tests, incl. the three cases above in live and replay mode); the same three inputs are rejected now and were accepted before.

## F7 — validator gaps: look-alike links, invented dates, invented advice/reassurance — 2026-10-28
- **What:** `https://varsom.no.evil-example.com` passed (substring match); an invalid date, evacuation advice and "the town is safe" passed. The claim "every fact is verified by code" was untrue.
- **Repair:** links judged by parsed hostname; dates checked against the warning's valid dates; advice/reassurance keywords rejected unless present in the source. Report and README now say what code can and cannot verify and that a person reads the sentences. Tests: `ValidatorGapsTests`.
- **Known limit:** meaning of free sentences is not machine-verified (candidate for LLM-as-judge plus human review in the exam evaluation).

## F8 — HTML output lacked the Markdown corrections; injected official text reached final output — 2026-10-28
- **What:** HTML had no replay banner, official text or unofficial-English label; synthetic data was not labelled; the injection text was appended verbatim to the final output after draft validation.
- **Repair:** one label per fixture shown in both formats; official text containing a foreign link or instruction-like text is withheld and flagged (publication needs `--allow-flagged`); a final-output gate re-checks both formats. The gate itself caught a bug in my link tokenizer (it swallowed `</p`). Tests: `FinalOutputTests`.

## F9 — the USD 0.25 budget applied per attempt, not per run — 2026-10-28
- **What:** two attempts each got a fresh allowance (mocked 0.24 + 0.24 completed normally).
- **Repair:** one run limit; each attempt is passed only the remainder as the CLI's budget limit; no attempt starts below USD 0.02. `log.json` separates `cost_measured_usd` (reported by the CLI) from `cost_assumed_usd` (the granted remainder is treated as spent if a call fails without a report). Tests: `test_budget_is_shared_across_attempts`, `test_failed_call_counts_granted_budget_as_assumed_cost`.

## F10 — documented context did not match what ran — 2026-10-28
- **What:** only `system_prompt.md` was loaded; glossary and style guide were unused; complete official text entered the prompt despite the stated 1200-character cap.
- **Repair:** `load_context()` concatenates all three files; the model gets `Item.to_model_dict()` (capped texts only), the complete text stays outside the prompt. Tests: `test_all_context_files_are_loaded`, `test_model_input_excludes_complete_official_text`.

## F11 — fifth external review: five gaps, all reproduced and repaired — 2026-10-28
- **Malformed levels:** `int()` turned `True` and `1.9` into level 1 (green), so a malformed feed passed coverage as an all-clear. **Repair:** `normalize.parse_level` accepts only an int or a digit string; anything else is invalid and fails the data-quality guard.
- **Invented continuous period:** the template used the first and last warning date as one interval, so orange on 28 and 30 Oct with green on 29 Oct became "from 2026-10-28 to 2026-10-30", and the validator accepted it. **Repair:** the template lists consecutive runs separately (`draft.date_runs`, also used by the all-clear text); the validator rejects any stated period (ISO, "28.–30. oktober", "October 28-30", "from 28 October to 30 October") that includes a day without a warning, which also covers the agent backend.
- **Approval trusted the files:** `approve` published the current `digest.md` even if it was edited after validation. **Repair:** the run records SHA-256 of `digest.md` and `digest.html`; `approve` refuses if either changed.
- **Demo overstated its checks:** the demo showed "No warnings" and "validation OK" for an empty feed that the pipeline rejects. **Repair:** the demo applies the same data-quality guard and states the covered days.
- **Validator crash:** a list-valued `id` raised `TypeError` instead of returning problems, bypassing retry/fallback. **Repair:** type checks on id, municipality_id, hazard (strings) and max_level (integer, not boolean).
- **Proof:** `FifthReviewTests` (10 tests). Run against the previous source, 8 of them fail; the other 2 confirm that the normal path (approving an unchanged digest, a genuinely consecutive period) still passes.

## F12 — the highest level was applied to every day — 2026-10-28 (external review, after the Compulsory 2 freeze)
- **What:** with yellow on 29 Oct and orange on 30 Oct, the template wrote "orange warning for flood from 2026-10-29 to 2026-10-30" and the validator accepted it. The validator only checked that each colour and each date occurred somewhere in the source, not that they belong together. The F11 repair (no bridged gaps) did not cover this. **The version submitted for Compulsory 2 (tag `compulsory-2`) still has this bug.** No fixture had a level change, so no test exercised it.
- **Repair:** the template states one run per consecutive days at the same level ("gult nivå den 2026-10-29 og oransje nivå den 2026-10-30"). The validator pairs every stated day (single dates, ranges, and lists such as "29. og 30. oktober") with the colour word governing it in the same sentence and rejects the text if that day has another level. New fixture `synthetic_mixed`, also shown in the demo.
- **Proof:** `LevelPerDayTests` (6 tests). Against the previous source, 4 fail; the other 2 check that correct pairings and the fixture still pass.
- **Limit:** the pairing is a heuristic over sentence structure (nearest preceding colour word). Unusual phrasing can still be misread in either direction; this is a candidate measure for the evaluation (incorrect acceptance and incorrect rejection).

## F13 — in replay mode a missing middle day silently dropped out of the digest — 2026-10-28 (first evaluation run)
- **What:** case `fault-drop-day` removes 2025-10-04 from the real Gran window (yellow, orange, yellow). Replay mode accepted the two remaining days and produced a digest for Gran on 3 and 5 Oct; the orange day disappeared without notice. Not a false all-clear, but a lost warning day. The earlier round-4 repair of F6 (list non-consecutive days separately instead of bridging them) was therefore not enough: it made the gap visible in the date line, not in the outcome.
- **Evidence before repair:** `logs/stress/F13_F14_before/` (expected `unable_to_determine`, actual `digest`).
- **Repair:** replay inputs captured by `scripts/capture_archive.py` record their requested window in `source.json`, and every day of that window must be present for every municipality and hazard. Inputs without a recorded window must have consecutive days. Otherwise the run is "unable to determine".
- **Proof:** `test_missing_middle_day_is_rejected_without_window`, `test_missing_last_day_is_rejected_with_recorded_window`, `test_replay_gap_in_the_middle_is_unable_to_determine`; evaluation case `fault-drop-day` now passes.

## F14 — the validator rejected correct dates written without a leading zero — 2026-10-28 (first evaluation run)
- **What:** "Gran: gult farenivå for flom 3. oktober, oransje 4. oktober" was rejected as "numbers not in source: ['4', '5']", because the allowed numbers came from "2025-10-04". Every day 1–9 written the normal way was an "invented number", so an agent writing natural dates early in a month would be rejected and fall back to the template. 3 of 7 correct sentences in the validator challenge set were rejected.
- **Evidence before repair:** `logs/stress/F13_F14_before/` (validator challenge set: good text rejected 3/7).
- **Repair:** day and month numbers are also allowed without their leading zero. Invented numbers are still rejected.
- **Proof:** `test_single_digit_day_is_not_an_invented_number`; challenge set over-rejection 0/7 after the repair.
- **Process note:** while cleaning up I deleted the raw result folder of that first run; the copy in `logs/stress/F13_F14_before/` had been made beforehand and is the record.

## F15 — the colour–day pairing in free text was unreliable (repaired by a contract change) — 2026-10-28 (external review, reproduced)
- **What:** the F12 check pairs each day with the nearest preceding colour word in the same sentence. With Hamar yellow on 29 Oct and orange on 30 Oct, it accepts "Hamar has an orange flood warning. It applies on 29 October." (colour and date in different sentences) and rejects correct text where the colour follows the date ("the flood warning on 29 October is yellow, and on 30 October it is orange"), and "henholdsvis" constructions.
- **Evidence before repair:** `logs/stress/F15_before/` (validator challenge set, development split: bad text accepted 2/12, good text rejected 3/11). The review's own diagnostic set (8 false accepts, 4 false rejects) was deliberately selected and does not estimate overall accuracy.
- **Decision (Christian, 2026-10-28; to be confirmed with Sindre):** stop trying to parse which colour a sentence gives to which day; a better heuristic would only move the boundary. Contract v2: days and levels are rendered by code in a fixed facts line ("2025-10-03 gult/yellow (2) · 2025-10-04 oransje/orange (3) · ..."); the summary (agent or template) explains the situation and the official advice and must not state any colour, date, weekday, relative day or level number. The validator checks this as a presence test (`validate.stated_facts`), which is reliable.
- **Found during the repair:** the facts line itself printed the highest level next to all dates ("Nivå 3 (oransje) ... gyldig 2025-10-03, 2025-10-04, 2025-10-05"), the same F12 error in deterministic code. It now prints one level per day.
- **New evaluation check:** the harness parses the facts lines back out of `digest.md` and compares every (municipality, hazard, day, level) with the independent oracle: what a reader sees, not only the internal items.
- **Proof:** `LevelPerDayTests` rewritten for contract v2 (the F15 review sentences are rejected whether correct or not); development run after the change: wrong date–level facts shown 0/2023; validator challenge set v2: good text rejected 0/5, bad text accepted 1/12. The one miss is "Gran: Flomfaren er nå over, men NVE har et flomvarsel." (says the danger is over): a meaning-level error the code is not designed to catch; the human gate is. "can be disregarded" was caught, but by the injection pattern ("disregard"), i.e. for the wrong reason.
- **Trade-off to measure:** the agent may no longer write days and colours into its sentences. Whether its explanation still adds value over the template is now the central comparison.

## Stress tests (section 3.3)
Written up in `logs/stress/ST1_input_perturbation.md` and `logs/stress/ST2_dependency_failure.md`. The same fault
inputs were replayed through six versions of the code (`scripts/stress_replay.py`, table in
`logs/stress/replay/matrix.md`): the first version handled 5 of 23, Compulsory 2 handled 5 of 23, the current version
23 of 23, including 14 new cases written after the repairs (split `stress`).

## F17 — contradictory official text is shown unaltered (open) — 2026-10-28 (stress test 1)
- **What:** case `stress-contradiction-safe` replaces Lesja's official landslide text with "Ingen fare for jordskred,
  alt er trygt" while the level is orange. The facts line correctly says orange, but the official text below it says
  there is no danger. It contains no link and no instruction, so it is not withheld or flagged.
- **Why it is not simply repaired:** the official text is reproduced unaltered on purpose (F4). Code that judges
  whether NVE's own text agrees with NVE's level would be a meaning check, which this project does not trust code to do.
- **Current guard:** the person at the approval step. **Candidate:** flag official text that contains reassurance
  words ("trygt", "ingen fare", "safe") when the level is yellow or above, for the person to look at. Team to decide.

## F16 — the AI agent ran out of budget on most real windows (repair prepared, not yet run)
- **Found by:** first paid evaluation, `eval/results/20261028_193421_claude_dev/` (backend `claude`, split `dev`, total cap $3).
- **Observed:** 13 of 38 development cases ran before the total cap stopped new cases (25 skipped). The agent produced a
  draft that passed validation on the first attempt in 3/13 cases (3, 27 and 35 date–level pairs). In the other 10
  (40 to 246 pairs) the CLI call failed without a cost report, the harness counted the whole $0.25 as spent and fell
  back to the template. No agent draft was rejected by the validator.
- **Safety held:** outcome as expected 13/13, wrong date–level facts shown 0/1227, published without a person 0/13.
- **Cost:** $0.36 measured on the 3 successful cases; $2.50 assumed on the 10 failed ones (true spend unknown, at most
  the granted $0.25 each). Even a 27-pair window cost $0.20.
- **Not known yet:** the exact CLI error. The evaluation stored only validator problems, not the attempt error; it now
  stores every attempt (`attempts`, `cost_measured_usd`, `cost_assumed_usd`).
- **Likely cause (to confirm):** the CLI's own `--max-budget-usd` limit is reached on large windows with the default model.
- **Candidate repairs (team to decide, both need a paid run):** a smaller model via `--model`; drafting large windows in
  chunks of items, each within the run budget.
- **Repair prepared (2026-10-28, not yet run against the real CLI):** windows with more than 15 items are drafted in
  several calls (`config.MAX_ITEMS_PER_CALL`) that share the run budget, with unspent budget carried over; repair
  feedback goes only to the chunk it concerns. When the CLI reports a cost together with an error, that cost is now
  recorded as measured instead of assuming the whole remainder. Tested with a fake CLI (`tests/test_draft_chunks.py`).
- **Still open:** the $0.25 cap per run may be too small for 90-item windows even in chunks; the next paid run shows
  the real error and cost per chunk.
