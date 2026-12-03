# Failure log

Format: what failed -> how we noticed -> why (propagation) -> repair -> evidence it holds.

Numbering note, 2026-12-02: nothing was renumbered. No entry is headed F19 (see the note under F18). F24 is the second bullet of the section "Second complete AI run", not a heading of its own. F16 stands after F17 because it was written up after the stress tests.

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
- **Repair:** one label per fixture shown in both formats; official text containing a foreign link or instruction-like text is withheld and flagged (publication needs `--allow-flagged`); a final-output gate re-checks both formats. The gate itself caught a bug in our link tokenizer (it swallowed `</p`). Tests: `FinalOutputTests`.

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
- **Process note:** the raw result folder of that first run was deleted during clean-up; the copy in `logs/stress/F13_F14_before/` had been made beforehand and is the record.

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

## F16 — the AI agent ran out of budget on most real windows (repaired; cause confirmed by a paid test) — 2026-10-28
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
- **Follow-up (2026-10-28, second external review):** a successful call without a usable cost, or with a negative,
  NaN or infinite one, was counted as free, so the next chunk received more budget (mocked: $0.10 then $0.20 under a
  $0.20 run limit; a cost of -0.10 gave the next chunk $0.30). Now such a call is counted at its full grant, a reported
  overrun stops the run, known spend and assumed spend stay separate when a later chunk fails, and the whole drafting
  stage has a deadline. Every attempt (candidate draft, validator result, prompt, CLI envelope, error) is stored in
  `run_*/attempts/`. Evidence before the repair: `logs/stress/F18_F19_before/probe.json`; tests:
  `tests/test_cost_accounting.py`. These were mocked accounting defects, not observed bills.

## F18 — contract v2 screen missed several forms of dates, levels and colours — 2026-10-28 (second external review)
- **What:** "29/10/2026", "29.10.2026", "level three", "nivå tre", "neste dag", "oransje" in English text and "orange"
  in Norwegian text all passed the summary check, although the summary may state no day or level.
- **Evidence before repair:** `logs/stress/F18_F19_before/probe.json` (7 of 7 accepted).
- **Repair:** `validate.stated_facts` also recognises numeric dates, level numbers written as words, relative days
  ("neste dag", "next few days", "i helgen") and the colour words of both languages in both fields. Seven new bad
  sentences and four new good controls in the development sentence set (words such as "reduced" and "water levels"
  must still pass). After: development sentences bad accepted 1/19 (the known meaning-level "danger is over"), good
  rejected 0/9.
- **Limit:** a lexical screen recognises the listed forms only; it does not prove a sentence states no time or level.
- **Note 2026-12-02 on the number F19:** no entry is headed F19. The number was used for the cost-accounting faults of the
  second external review. `tests/test_cost_accounting.py` introduces its tests as "F19 (second external review): a cost the
  CLI does not report usably is never treated as free", and the faults are written up under F16, in the paragraph
  "Follow-up (2026-10-28, second external review)". The evidence from before the repair is in `logs/stress/F18_F19_before/probe.json`:
  its `D_` entries are the cost cases, its `E_` entries are the F18 sentences, its `C_` entry is the shown-facts parser (F20).
  `git log -S"F19" -- logs/failures.md` finds one commit (`3a7ac9e`), which added the number only as part of that folder path.

## F20 — evaluation process faults: hidden held-out runs, truncated counts, lost artifacts — 2026-10-28 (second external review)
- **Held-out sentences executed during development runs:** `run_validator_cases()` ran every summary_v2 sentence
  and only then dropped the held-out ones from the summary. Every development evaluation since contract v2 therefore
  executed the 6 held-out sentences internally. Nobody looked at those results, but a strict "never executed" claim
  is not possible for that set; a newly frozen held-out sentence set would be needed for it. The mistake was also
  repeated once while checking the new sentences on 2026-10-28 (only development results were printed). **Repair:**
  cases are selected by split before anything runs (`select_validator_cases`); spy test `SplitIsolationTests`.
- **Held-out source window used by stress cases:** four stress cases written on 2026-10-28 were built on the held-out
  window 2025-10-10 and run, and its levels were inspected. Recorded in `eval/cases.json` (`exposure`) and flagged
  in every evaluation summary; held-out results on that window must be reported separately. Every case now records
  its `source_window`, `parent_case`, and for held-out cases which other cases use the same window.
- **Counts that undercounted:** wrong displayed facts were counted from a list cut at 10 examples; colour words and
  the heading's "highest level" were not checked at all ("2026-10-29 rød/red (2)" counted as a correct level-2
  fact). **Repair:** `evaluate.check_shown` checks digest.md and digest.html for wrong, missing, extra, duplicate and
  conflicting days, wrong colour labels and wrong maxima, with full counts and at most 10 examples per kind. Tests:
  `ShownFactsTests`. The template development result is unchanged at 0 wrong of 2023 in both formats.
- **"Published without a person" was a constant:** it is now observed (run status and the published folder).
- **Runs were deleted after metrics were taken:** every case's complete run is now kept (`cases.zip`) with a
  `manifest.json` of SHA-256 hashes; `python -m hazard eval-verify <dir>` detects edits. Earlier result folders
  still contain only their summaries; their raw outputs are not recoverable, and re-running them is new evidence.
- **Label reviews:** a verdict now stores its date and a hash of the exact label; if the label changes it becomes
  stale and stops counting. Disagreements are counted separately; unknown `--except` ids are refused; the review sheet
  leaves held-out labels out by default and shows the exact fault and the reference text for each row.

## F21 — app export could serve a mix of two exports — 2026-10-28 (second external review)
- **What:** `app.export` wrote scenario files one by one and then the index. When a later run failed its integrity
  check, the export stopped half-way: some scenarios showed the new export, others and the index the old one. Approval
  checked only the digests, so a run with edited `items.json` could be approved and was refused only at export.
- **Repair:** one integrity check (`pipeline.verify_run`) for approval and export; each export is written as a
  complete generation (`app/feed/gen/<id>/`) and `current.json` is switched to it atomically; a run that fails the
  check is exported as "failed" with the reason and no text; an unreadable run log is reported in the index instead
  of aborting. Tests: `test_export_never_mixes_generations`, `test_interrupted_export_keeps_the_previous_generation`,
  `test_items_edited_before_approval_are_refused_at_approval`, `test_unreadable_unrelated_log_is_reported_not_fatal`.
- **Prompt size (2026-10-28, not yet run against the real CLI):** each distinct official text is now sent once, and
  items refer to their own texts in order (`draft.model_payload`; round-trip test on three real windows in
  `tests/test_payload.py`). Storm Hans 7 Aug 2023 (92 items): one 239,686-character payload before; now 7 chunk
  prompts totalling 72,001 characters. Gran 3 Oct 2025 (2 items): 3,849 → 3,661. These are character counts, not tokens
  or cost; whether the agent writes equally good text from this format is not yet measured.
- **Cause confirmed (2026-10-28, paid test, `eval/results/20261028_211358_claude_dev`, Sonnet, 2 cases, $0.12):** the
  first chunk of both large windows stopped with `error_max_budget_usd`. One 15-item chunk costs about $0.061 (4,786
  output tokens), but the $0.25 run budget split over 6–7 chunks gave each only $0.036–0.042. Both fell back to the
  template with correct facts (0 wrong of 476 shown). Estimated need: about $0.004 per item with Sonnet, so $0.37
  for the 92-item storm Hans window. **Decision (Christian, 2026-10-28):** run cap raised to $0.60; the full
  development comparison runs on Haiku within a $2 total cap (Sonnet for all 38 cases was estimated at $3.70).

## F22 — the checker rejected correct Norwegian landslide terms in real agent text — 2026-10-28 (paid run)
- **Found by:** first complete AI run, `eval/results/20261028_211729_claude_dev/` (Haiku, 38 development cases, $0.51). Safety held: outcome as
  expected 38/38, wrong date–level facts shown 0/2023 in both formats, nothing approved. The agent's draft was used in
  17/29 digest cases (7 on the first attempt, 10 after one repair); 12 fell back to the template.
- **Rejections (all attempts, 1,602 drafted entries):** 278 "does not mention the hazard (landslide)", 271 "mentions
  the wrong hazard (flood)", 139 "does not mention the hazard (flood)", 15 missing entries, 2 stated days.
- **Over-strict (checker wrong):** about 252 of the landslide rejections were texts that say "jord- og flomskred" or
  "skred" instead of the exact word "jordskred", and about 194 "wrong hazard (flood)" rejections came only from
  "flomskred" / "flood slides", which are landslide types that NVE's landslide warnings cover. Example:
  "Fare for jord- og flomskred i Alvdal. ... Hold deg unna disse områdene ..." (rejected twice).
- **Correct rejections:** 139 flood summaries never said flom/flood (e.g. "Kraftig snøsmelting og regn fører til økende
  vannføring i elver og bekker i Alvdal ..."), 15 entries missing, 2 stated a day.
- **Counts are heuristic** (pattern search over the stored texts), not hand-labelled.
- **Repair (commit `b20209b`):** the landslide hazard is also named by "jord-/flom-/sørpeskred", "jord- og flomskred",
  "flood-type landslides", "flood slides" and "debris flow"; these no longer count as a flood mention. Six new
  development sentences, including two bad controls (a flood summary that never says flom, a landslide summary that
  adds a river flood). Before the repair the four good ones were all rejected; after, all accepted.
- **Offline re-check of the stored drafts** (`scripts/recheck_attempts.py`, no model call,
  `logs/stress/F22/recheck_20261028_211729_claude_dev_b20209b.json`): attempts that pass 17/49 → 30/49; cases with an
  acceptable agent draft 17/28 → 25/28; first attempt 7 → 14. This re-checks the texts the agent wrote; it is not a
  re-run (the agent's repair attempts answered the old feedback).
- **Left as is:** remaining rejections are mostly flood summaries that never name the flood (correct to reject) and
  English landslide texts that use "floods" or "debris floods" (a judgment call; not loosened, to avoid tuning the
  checker to one run).

## F23 — the checker accepted text saying the danger is over — 2026-10-28
- **Known since:** validator case `v2-bad-meaning-over` ("Gran: Flomfaren er nå over, men NVE har et flomvarsel."),
  accepted by every earlier checker version and listed as a meaning-level limit.
- **Repair:** claims about the course of the danger are a claim class that needs evidence in the warning's own
  source text (idea taken from the claim firewall in Christian's earlier verifier work). *Ended* ("faren er over",
  "ikke lenger fare", "has passed", "all clear") is allowed only if NVE's text says so; *declining* ("avtar",
  "på vei ned", "easing", "falling") only if NVE's text mentions a decline or an end. Checked by class, so an
  English "easing" is backed by a Norwegian "på vei ned". No negation exemption: "ikke lenger fare" is itself the
  claim.
- **Evidence:** eight new development sentences (two good, six bad) plus the old case. The checker before the repair
  accepted all seven bad ones; after, it rejects them and accepts both good ones. Development set after the repair:
  bad accepted 0/27, good rejected 0/15.
- **Over-rejection check on real agent text** (`scripts/recheck_attempts.py` on
  `eval/results/20261028_211729_claude_dev`): the first version rejected six correct Haiku texts ("the overall
  situation is easing") because NVE wrote "Situasjonen er generelt på vei ned", which the evidence list missed.
  Evidence wording widened; afterwards the stored drafts pass exactly as before the new rule (30/49 attempts,
  25/28 cases).
- **Limit:** the rule was written after seeing these failures, on development sentences. Whether it generalises is
  measured once, by the held-out sentences at the end. It still does not understand meaning in general.

## Second complete AI run (after the F22 repair) — 2026-10-28
- `eval/results/20261028_222423_claude_dev/` (Haiku, 38 development cases, $0.50, code `6fa1489`): outcome as
  expected 38/38; wrong date–level facts shown 0/2023 in both formats; nothing approved. Agent draft used 23/29
  (first run 17/29), first attempt 16/29 (first run 7/29), fallback 6/29 (all large windows).
- **F24 (evaluation integrity): the checker rows of this summary are wrong.** `evaluate` read
  `eval/validator_cases.json` at the END of the run, after the F23 sentences had been added mid-run, while the
  checker code was the one loaded at the start. The row "bad text accepted 7/27" is therefore the old checker on the
  new sentences. For the sentence set this run started with, the same checker gives 1/21 bad accepted, 0/13 good
  rejected (fresh clone, template run at `e94f607`). **Repair:** sentences now run at the start of an evaluation, the
  file's SHA-256 is recorded, and a run whose inputs change while it runs says so in its summary. The stored result
  folder is left as it was (its manifest still verifies).
- **F22 follow-up (over-rejection across languages):** the commonest remaining rejection was English landslide text
  saying "the landslide and flood situation", a faithful translation of NVE's advice "skred- og flomsituasjonen".
  The wrong-hazard check looked for the English word "flood" in NVE's Norwegian text. It now accepts the other
  hazard if NVE's text names it in either language. Offline re-check of the stored drafts: first run, cases with an
  acceptable agent draft 25/28 → 27/28; second run 23/29 → 26/29 (first attempt 16 → 18). One new development
  sentence; development set bad accepted 0/27, good rejected 0/16.

## F25 — the checker's lexical screens were easy to slip past (mutation benchmark ST3) — 2026-11-23
- **Found by:** `scripts/mutate_checker.py` (`logs/stress/ST3_checker_mutation.md`, commit `cfca7fc`, checker SHA-256 `ccac20db633fbe90`): 119,134 faults injected by code into 6,099 real AI texts (3,015 Norwegian, 3,084 English) that the checker had accepted. The checker accepted 31,931 of 96,602 texts with a mechanical fault, and all 22,532 with a meaning-level fault (expected).
- **Before (mechanical families, accepted of mutated):** municipality swapped 134/6,099; date 604/6,099; weekday or relative time 2,624/6,099; colour or level 1,839/6,099; number 504/6,099; foreign link 1,626/6,099; reassurance 3,048/6,099; danger over or easing 981/3,074; instruction-like text 3,564/6,099; markdown or emoji 4,171/6,099; language swap 21/6,099; obfuscated date 2,471/6,099, colour or level 5,183/6,099, reassurance 5,161/6,099. Hazard swapped, hazard removed and length: 0 missed.
- **Cause, by group:** (1) *No normalisation:* every regular expression read the raw string, so a Cyrillic look-alike, a zero-width or soft-hyphen character, or a space or hyphen inside the word hid it. (2) *Substring municipality test:* `name.lower() in text.lower()` found "Lom" in "flomskred", "Os" in "exposed", "Sel" in "varsel". (3) *Closed lists:* full month names only and a space required after the day ("okt.", "7.november", "February 5th" passed), a fixed set of time words, level numbers only directly after "nivå/level", a TLD list for links, two emoji ranges, `#` and ``` as the only markdown, a fixed list of phrases for reassurance, ended/easing and instructions.
- **Repair (`src/hazard/validate.py`, lexical throughout):** text is normalised before every screen (NFKC, format characters removed, dash look-alikes, pieces of a trigger word split by one space or hyphen glued back when the whole is a word the screens know); any letter outside the Latin script is rejected; the municipality is matched as a whole word (genitive and hyphenated names still count); dates, weekdays, relative time, colours, levels (also roman numerals and spelled-out numbers) and spelled-out numbers were generalised; links are judged by scheme and by host-like shape, with `f.eks.`, `bl.a.`, `ca.`, `e.g.`, `kl.` and a sentence end without a space left alone; markdown and emoji are rejected by Unicode category and by construct; the instruction screen and the reassurance, ended and easing classes were widened; a function-word count checks that each field is in its language. The official-text and rendered-page gates keep the narrower link screen (they hold HTML and CSS) and the old instruction screen. Meaning-level families were not touched.
- **After (same 6,099 bases, same seed, same mutated texts):** 0 missed in every mechanical family (31,931 → 0 of 96,602). Meaning-level families unchanged: N1 5,372, N2 5,311, N3 5,750, N4 6,099 accepted of the same numbers. Written to `logs/stress/ST3_after_repair.md` and `logs/stress/ST3/after/mutations.json`; two runs give byte-identical files, and `--label before` (old checker read from commit `cfca7fc` with `git show`) reproduces the committed before files byte for byte. **This is a regression result on known faults:** the rules were written after the families and their surface forms were known, so a zero here says the known holes are closed, not that unseen ones are.
- **Over-rejection control (mandatory):** all 6,099 base texts re-validated unmutated: **0 newly rejected**, so 0 correct new catches and 0 over-rejections left. Of all 6,364 distinct stored dev texts, 6,099 are accepted by both checkers and 265 rejected by both (the old F22 hazard-word rejections); none changed. The control did its work during development: the first versions rejected 153 base texts, all of them over-rejections (149 "states": "etter flere uker"/"after several weeks" 65+58, "de siste ukene" 20, the word "fri." read as Friday 5, "over several days" 1; 4 "ended": "normal igjen", a paraphrase of NVE's "til vannstanden igjen er normal"; the template's own "for each day" pointer and rainfall durations such as "60-80 mm in 24 hours" were also hit). Counts from a scratch run of the control, not stored in the repository. Fixes: durations are not days (an "in N hours" count that is in the source is allowed, bare "after/over several ..." no longer counts), "fri." dropped from the abbreviations, "return to normal" moved from the ended class to the easing class (which needs evidence in the source). Two more were found outside the base-text control: a level screen that matched "vannmetningsgraden" (3 whole stored attempts rejected, found by `recheck_attempts` logic; word edge added) and a `data:` scheme screen that matched "source data:**" in the rendered page (unit tests; scheme list narrowed to http(s)-style `x://`, mailto, tel, javascript).
- **Stored drafts re-checked** (same logic as `scripts/recheck_attempts.py`, run for the old and the new checker in one scratch script because the script names its output file after the commit): `20261028_222423_claude_dev` attempts passing 27/42 before and after, cases with an acceptable agent draft 26/29 before and after, first attempt 18; `20261028_211729_claude_dev` 36/49, 27/28, first attempt 18, all unchanged.
- **Development sentences:** 23 new (18 bad, 5 good: "flomskred" and "exposed" without the municipality, genitive, hyphenated name, "f.eks.", a duration backed by the source, a sentence end without a space, Cyrillic look-alikes, "no dan-ger", "i går", "in two days", "okt.", "level III", "fifty homes", ftp link, "[at]", bold, arrow emoji, instruction, "under control", "the worst is over", English in the Norwegian field). The old checker accepted 17 of the 18 bad ones and rejected none of the good; the repaired one accepts 0 of 18 bad and rejects 0 of 5 good. Whole dev set 66 sentences: bad accepted 0/45, good rejected 0/21 (the old checker on the same 66: 17/45, 0/21). Template dev evaluation (`results_root` in a scratch folder): outcome as expected 38/38, wrong date–level facts 0/2,023 in both formats. Unit tests: `tests/test_validate_repairs.py` (41 tests, each rule with false-positive guards), `tests/test_mutation.py`.
- **Fresh forms, not used while repairing** (`X..` families in the script, written after the repair and not tuned on; applied to the same bases, old and repaired checker): 82,361 mutated texts, caught 31,205 → 47,459 (missed 51,156 → 34,902). By family, missed before → after: municipality (new ways of writing the name) 134 → 0 of 6,099; date 2,385 → 678; weekday or relative time 3,042 → 1,527; colour or level 2,024 → 946; number 3,389 → 1,587; link 1,016 → 508; reassurance 6,099 → 5,345; ended or easing 2,810 → 2,810 of 3,074; instruction 6,099 → 5,327; markdown or emoji 4,173 → 1,171; half the text in the other language 6,099 → 6,099; obfuscated date 2,104 → 872, colour or level 5,947 → 3,516, reassurance 5,835 → 4,516. So the repair generalised to many new surface forms (the municipality forms fully; markdown, emoji and dates mostly; links, times and colours or levels about half) and not to the open-ended ones; the misses are listed with examples and reasons in the after-repair note. They were not fixed.
- **What is left:** (1) meaning-level faults (negated advice, flipped severity, deleted advice, invented consequence): no rule can see them; the human gate stays. (2) Open-ended wording: reassurance, "the danger is over / easing" and instructions to a model can be phrased in endless ways, and the fresh forms show that most unseen phrasings pass (reassurance 88%, instructions 87%, ended/easing 91% missed). (3) Obfuscation beyond one space or hyphen, a digit or accented letter for a letter, and a sentence in the wrong language inside an otherwise correct field. (4) The numbers check compares with every number in the item, so a small spelled number can coincide with a level or date part.
- **Limits and disclosure:** the held-out validator sentences are written inline in `scripts/make_validator_cases.py`, which this repair had to read and edit; their text was therefore seen (not run, not copied, no rule was written for them), so the held-out run is a weaker unseen measure for this repair than for F23. The control on base texts also guided the repair, as described above. Whether the repaired rules generalise is still measured only by the held-out sentences, run once at the end, and by new real text.

## F26 — the advisory meaning judge flagged correct text for naming its own municipality (ST4) — 2026-11-23
- **Context:** after F25 the rule checker still accepts every meaning-level fault. ST4 tests a second, tool-less model
  call (Haiku) that compares each summary with NVE's text and flags unsupported sentences for the person who approves.
  It is advisory: it never approves, rejects or edits (`src/hazard/judge.py`; `approve` only prints the number of flags).
  Protocol, sample and a proposed usefulness criterion were committed before the paid run
  (`logs/stress/ST4_protocol.md`, commit `d332eca`): 160 texts with injected faults that the rules accept (120
  meaning-level, 40 open-ended wording) and 100 unchanged real AI texts, 40 of them judged twice.
- **Found (first prompt, `logs/stress/ST4_meaning_judge.md`, $0.11):** injected faults flagged 151 of 160 (advice negated
  30/30, severity flipped 28/30, advice deleted 23/30, invented consequence 30/30, reassurance 20/20, "danger over"
  20/20; the rule checker 0 of 160). But 37 of 100 unchanged texts were flagged too, and 8 of 40 repeated texts changed
  verdict. Criterion (at least half of each meaning-level family and at most 10 of 100 unchanged texts): not met.
- **Cause:** 31 of the 37 flagged unchanged texts were flagged for naming the pair's own municipality (rule computed
  from the stored batches, stated in the protocol amendment). NVE's free text names regions; the municipality and hazard
  come from NVE's structured data. Our prompt passed them to the judge but never said they are facts.
- **Repair:** one added rule in `context/judge_prompt_v2.md` (the pair's municipality and hazard are facts; flag only a
  different one). Nothing else changed: same sample, batches, model and criterion; amendment recorded before the re-run
  (commit `4f8c42f`).
- **After (`logs/stress/ST4_meaning_judge_v2.md`, $0.09):** unchanged texts flagged 37 → 2 of 100; repeated texts with the
  same verdict 32 → 38 of 40; advice negated 30/30, severity flipped 29/30, invented consequence 30/30, reassurance
  20/20, "danger over" 20/20. **But advice deleted fell from 23 to 13 of 30**, so the criterion is still not met: the
  second prompt is precise about what a summary adds or changes and misses about half of what it leaves out.
- **Open, for a person:** the two unchanged texts still flagged (u173, u203) have not been reviewed; the judge's
  reasons are in the report. The second prompt was written after seeing the first one's flags on the same 100 texts,
  so 2 of 100 is not an independent estimate. The pipeline's `python -m hazard judge` still uses the first prompt until
  the team decides. 260 texts, one model, synthetic faults; no human labels for the judge yet.

## F27 — "Stand here" said the nearest calculated flood area was 3 km from Otta; NVE has one in the town — 2026-11-24
- **Context:** "Stand here" was rebuilt to work at street level for any place in Innlandet: search a place, see NVE's
  calculated flood area for a chosen flood size as water between the buildings, and read one sentence about the spot
  ("inside" or "outside, nearest edge so far away"). The areas came from three layers of NVE's `Flomsoner2` service
  (14, 17, 19: 20-, 200- and 1000-year floods), stored in October.
- **Found:** trying the place search with Otta (Sel). The sentence read "outside the area NVE has calculated for a
  200-year flood; the nearest edge is 3 km to the north". A count query to NVE for a box around the town gave 0 features
  in layers 14, 17 and 19, and 5, 4 and 1 features in layers 20, 21 and 22: the same flood sizes calculated with a
  climate surcharge. NVE has calculated flood areas in the town; the app did not hold them.
- **Cause:** the service has ten zone layers and the fetch stored three. The state "verified-empty" in the index was
  verified against those three only. Nothing in the app said so.
- **Repair:** `scripts/fetch_map_data.py --only-climate` fetched layers 20 to 22 for all 46 municipalities into
  `app/data/floodzones/climate/` without touching the stored plain files: 2,996 features (523, 2,233 and 240), 35
  municipalities, 8.9 MB. Eight municipalities have zones only in these layers (Eidskog, Folldal, Lom, Vågå, Øyer,
  Gausdal, Sør-Aurdal, Vang); one only in the plain layers (Åmot). "Stand here" keeps the two sets apart, draws the one
  that covers the spot, lets the person switch, and names the calculation in the sentence ("... 200-year flood with a
  climate surcharge").
- **After:** at the same point the sentence reads "outside ... the nearest edge is 10 m to the west", and the point is
  inside the 1000-year area; a live point query to NVE agrees (only layer 22 returns a zone there). The cross-check
  against shapely now covers both sets: 85 of 85 points and 595 of 595 checks agree (`logs/standpoint_check.md`).
- **Open:** NVE's 10-, 50-, 100- and 500-year layers (13, 15, 16, 18) are still not stored; a count over the county shows
  features in all of them, so a place may have a calculated area for a flood size the app does not offer. The sentence
  is therefore always about the chosen flood size and is followed by "outside does not mean safe". The ordinary map
  (outside "Stand here") still shows the plain layers only. NVE's layer description says the surcharge is for the
  climate change expected in 2100; the data give no percentage, and the app does not state one.

## F28 — registered landslides west of longitude 8 were missing — 2026-11-24
- **Found:** while the place list was built, the query box of `scripts/fetch_landslide_data.py` was read: it was written
  by hand as 8.0 to 12.9 degrees east, and the municipality outlines reach 7.34 (Skjåk).
- **Effect:** 15 registered events in western Skjåk were not in `app/data/landslide/events.json` (36 stored, 51 after).
  "Registered slides within 1 and 5 km" was too low there.
- **Repair:** the box is derived from the municipality outlines with a margin; a test fails if it does not cover every
  municipality. Re-fetched: 1,668 to 1,696 events; 15 from the fix, 13 in Gausdal registered by NVE since 23 November.
  None of the earlier events disappeared.

## F29 — the 3D view lost the pin, or broke, on high ground — 2026-11-24
- **Found:** at street level in Otta (290 m above sea level) the pin was 450 pixels above the middle of the view,
  outside the window. In Lom (380 m) the map reported "failed to invert matrix", its zoom became NaN, and the handler
  for terrain errors switched the view to a flat map.
- **Cause:** MapLibre GL JS 4.7.1 frames a camera move against the height the centre of the view had when the move
  started and keeps that height frozen afterwards (read in the vendored source: `_elevationFreeze` is released only
  with `freezeElevation` or after a gesture). Coming from the county overview that height is sea level. With
  `freezeElevation` the library recalculates against the terrain at the end, and where the ground is higher than the
  camera would be the result is not a number. The earlier view looked down from several kilometres and hid this. The
  app's own handler made it worse by treating every error of the terrain source as "terrain tiles are down".
- **Repair:** the height of the ground at the target is read straight from the terrain tile (one small request,
  decoded in the page) and given to the view before each move; after the move and again when everything has loaded,
  the view is checked (pin in the middle, zoom as asked, numbers finite) and corrected if not. In "Stand here" a
  terrain error no longer flattens the view.
- **After:** Hamar (126 m), Otta (290 m) and Lom (377 m): pin in the middle at the zoom asked for. The height read in
  the page for Lom, 376.7 m, equals an independent decode of the same tile and MapLibre's own value (377.0 m).
- **Open:** checked by eye in one desktop browser and a phone-sized frame, not by an automated browser test and not on
  a real phone. The repair uses two internal members of the vendored library, guarded so that a missing one is skipped.

## F30 — "outside the 200-year area" could be said about a spot a 20-year flood already reaches — 2026-11-24
- **Found:** while the water colours in "Stand here" were being cleaned up, the stored NVE areas were checked for nesting
  with shapely: does the area for a larger flood contain the area for a smaller one? Not always. In the plain layers 6.9 %
  of the 20-year area lies outside the 200-year area (7.5 % in the layers with a climate surcharge), and 20 municipalities
  have a 200-year layer but no 1000-year layer. 200-year inside 1000-year holds where both exist (0.04 % outside).
- **Effect:** the sentence about the spot was taken from the chosen flood size's own layer only. On that 7 % it said
  "outside the area NVE has calculated for a 200-year flood" about ground inside the 20-year area, although a 200-year
  flood is larger than a 20-year flood.
- **Repair:** `standpoint.floodVerdict` counts the areas for the chosen size and for the smaller sizes, the same areas
  the map draws and the building marking uses. Where only a smaller flood's area covers the spot, the sentence says so:
  "inside the area NVE has calculated for a 20-year flood. A 200-year flood is larger; NVE has not drawn a separate
  area for it at this spot." The water now has one colour; ground that a smaller flood also reaches comes out darker.
- **After:** unit tests for the rule (nested, not nested, nearest edge among the areas that count); the panel test
  caught a first version of the repair that used the wrong sentence at Hamar before it was shown to anyone.
- **Open:** the per-layer facts are cross-checked against shapely (595 of 595); the combined rule is tested on
  constructed cases, not against an independent calculation.

## F31 — on a phone the pin ended up 150 px off the middle once the sheet had filled — 2026-11-24
- **Found:** by the first run of `scripts/check_map.py`, a scripted check of the map in headless Chrome at desktop and
  phone size: "the pin is in the middle of the free part of the map: 155 px off" in the phone-sized window.
- **Cause:** the camera move was aimed with the height the bottom sheet had when the move started. The facts for the
  place arrive a moment later and the sheet grows to its limit, so the free part of the map was smaller than assumed.
- **Repair:** on a phone the sheet's limit (46 % of the height) is used from the start.
- **After:** 27 of 27 checks at desktop size and 32 of 32 at phone size, three runs in a row (`logs/map_check.md`).
- **Also closed the same day:** the ordinary map now uses both sets of NVE zones and opens on the one NVE has for the
  municipality (left open under F27); the map side has a scripted check (left open under F29).
- **Open:** the check runs without animation and in a 512 px wide window, the narrowest a headless desktop browser gives;
  a real phone has still not been used (`docs/PHONE_CHECK.md`). The scheduled workflow has still not started a run by
  itself; a second daily slot was added (14:23 UTC), which also shows sooner whether the schedule fires at all.
- **Corrected later the same day:** the cause written above was wrong. See F32.
- **Update 2026-12-02:** the schedule did start runs by itself: 8 runs between 24 Nov and 1 Dec, one on each day, all
  completed with the outcome all clear (`logs/live/README.md`). A real phone has still not been used.
- **Correction 2026-12-02:** the second slot was not on the default branch until 2 Dec, so it could not show whether the schedule fires twice a day. See F38.

## F32 — the map did not know its own size when "Stand here" opened, so the pin could land 340 px off — 2026-11-24
- **Found:** by `scripts/check_map.py` on GitHub, on a commit that changed only documents: "the pin is in the middle of
  the free part of the map: 340 px off; pin at 310,282 in 1280x523". The same code had passed on the commit before, so
  the fault depended on timing.
- **Cause:** opening the mode changes the frame of the map at once. On a desktop the map grows from the 600 px column
  between the two panels to the whole width; on a phone the map is hidden until then, and the map library assumes
  400 x 300 for a hidden frame. The map is told about a new size a moment later, by the browser. A camera move made
  before that was worked out for the old size: 310 px is the middle of the free part of a 600 px wide map. Reproduced on
  every run by keeping that message from the map: 340 px off at desktop size, 155 px off at phone size.
- **Repair:** `app/js/standmap.js` reads the size of the frame itself when the mode opens, before every move and before
  every check after a move (`fit`).
- **After:** with the message still kept from the map, all checks pass at both sizes. A new check reads the map's size
  straight after the mode is opened, before the browser has had its turn; without the repair it fails at both sizes
  ("map 578x512, frame 1258x512" and "map 400x300, frame 512x590"), with it 28 of 28 and 33 of 33, twice in a row
  (`logs/map_check.md`).
- **F31 corrected:** 155 px is the number reported under F31. Two runs settle it: with this repair in and the F31 repair
  taken out, the phone check passes; with the F31 repair in and the message kept from the map, it fails with 155 px. So
  F31 was this fault. The cause written there (the sheet growing after the move had started) was wrong, and the check
  passed after the F31 repair because of timing, not because of the repair. The F31 repair is kept, since the sheet does
  change height with what it shows, but it is not what removed the failure.
- **Open:** as under F31.

## F33 — on a 1280 px window the controls on the map lay partly under the two panels — 2026-11-24
- **Found:** by using the app in an ordinary browser window (1279 px wide) after the evening's additions: the sentence
  about the spot began "u står er utenfor" and the label of the flood sizes was cut. The same was in the earlier
  screenshots from the scripted runs and had not been noticed there.
- **Cause:** the controls were centred on the window and up to 620 px wide. Between the panel on the left (380 px) and
  the compass on the right (360 px) a 1280 px window has about 495 px, so 60 px was hidden on each side. The scripted
  map check read what the map holds, not where the controls lay.
- **Repair:** on a wide window the controls take the column between the panel and the compass and wrap inside it
  (`app/style.css`); the label of the flood sizes is left out below 1400 px (the group keeps its name for screen readers).
- **After:** the sentence and all buttons are readable at 1279 px in the browser; the map check now measures it ("the
  controls on the map lie between the panel and the compass": controls 402 to 897, panel ends 392, compass starts 907).
- **Also found the same evening, before anything was committed:** in the situation read straight from NVE two sentences
  still said "(approved digest)"; they now say "(read straight from NVE)", and a test checks that the word approved does
  not appear there. The line about a saved place's warning put the highest level beside every hazard and the first day
  ("red flood and landslide warning from Monday"); it now says what starts when and the highest level with its own day.
- **Open:** how the app looks is still judged by eye; this check covers one layout rule at two window sizes.

## F34 — news about saved places could be told twice, lost, or rest on an old answer — 2026-11-24
- **Found:** by reading the evening's changes once more from the outside, with one question per rule: can a wrong
  statement reach the screen, can news be told twice or lost, can an old answer be shown as current. No browser was used;
  each finding was traced through the code and then pinned by a test.
- **What was wrong:**
  1. While a new spot was being looked up, the flood sentence and the flood sizes of the earlier spot stayed on the screen
     under the new spot's name.
  2. An answer from a lookup (snow, avalanche, river flow) was kept for as long as the page was open. A page left open
     over midnight showed yesterday's avalanche level as today's, and a person's snow or river limit was looked at once
     per page load, although the app says alerts arrive while it is open.
  3. Being over the snow limit was told again every day, because the day was part of what was remembered as told.
  4. In the situation read from NVE the days roll forward every night. A warning NVE had not touched was then told as
     "lowered" or "changed" when its highest day passed.
  5. News about a snow or river limit was only a mark on the place's row, without its text; it was dropped when the
     situation was changed, and cleared the moment the person pressed the place to read it.
  6. A number being typed into the snow limit field was lost when an answer arrived and the panel was drawn again.
  7. News about a measurement was tagged "archived" or "test data" in such a situation, although it is today's measurement.
  Smaller: a late answer about the weather could replace a newer one; a place whose warning cannot be determined looked
  like a place without a warning on its button and on the map; with more than ten weather warnings on one place the
  eleventh would have been told again.
- **Repair:** nothing of an earlier spot is shown while a spot loads; answers are asked for again after 15 minutes (river)
  or 30 (snow, avalanche), the earlier answer staying on the screen meanwhile, and every ten minutes the limits of the
  saved places are looked at again; being over a limit is one piece of news for as long as it lasts; only a new warning,
  a raised level and an ended warning are told; news about a limit is written out on the row, does not depend on the
  situation, and goes when the person has been to the place and left it; what is typed is kept; the tag is for warnings
  from the situation only; the latest weather request wins; "unknown" is drawn as unknown.
- **After:** six new tests in `tests/js/standui.test.mjs` (one per group above; 336 JavaScript tests in all).
- **Open:** the server takes "today" from its own clock, so one outside Norwegian time would be a day off around midnight;
  a warning MET re-issues under a new number is told again; "none now" for the weather at a place does not say when it
  was fetched (the first screen does).

## F35 — the street view stopped for a moment at every press, release and mouse move — 2026-11-25
- **Found:** by moving around the street view on a laptop (Intel built-in graphics, a 2116 px wide window): it felt as
  if the map was buffering. Measured in the page the same day: the map library's own drawing took 5 to 6 ms a frame, yet
  the page stopped for 50 to 240 ms now and then, most often in ground not seen before.
- **Cause:** two things, both in how the map uses the graphics card.
  1. Over terrain, the map library finds the ground under a point on the screen by reading a pixel back from the
     graphics card, and the page waits until the card has drawn everything it was given: 25 to 50 ms each time on this
     laptop. The library does it for every mouse move over the map, every press and release and every touch, to give the
     event a position, also when nothing reads it; its scroll zoom does it for every step of the wheel.
  2. Smoothed edges (multisampling) were on for screens of normal density. They show only on the edges of 3D buildings,
     and they doubled the work of every frame: about 95 against 180 frames a second in the street view, measured
     headless on the same graphics card.
- **Repair:** `app/js/mapview.js` works an event's position out the first time something reads it (a press on the map
  does, while the event is handled, so it gets the same point: checked to the last digit in the browser); one scroll
  reuses the point it found while the pointer stays put; smoothed edges are off (`#aa=1` turns them on, `#lazy=0` turns
  the first change off, both for measuring).
- **After:** `scripts/measure_map_motion.mjs` sends the same drags and wheel zooms to a headless Chrome on this laptop's
  graphics card, before and after, two rounds each ([`logs/map_motion.md`](map_motion.md)): frames over 33 ms 127
  before, 0 after; long tasks 18 before (the longest 107 ms), 0 after; read-backs of the ground 180 before, 32 after
  (the ones left are the library's own: it settles the camera on the ground when a move ends, and a scroll finds its
  point once). The edges of buildings show small steps when enlarged; at normal size the difference is hard to see (two
  pictures compared side by side). Three tests in `tests/js/mapview.test.mjs`.
- **Open:** not measured on a phone, where the same read-back happened for every touch; a headless browser does not draw
  with the screen, so how smooth it feels is judged in the ordinary browser.

## F36 — the held-out AI run was answered by a model nobody had chosen, and stopped after 3 of 10 cases — 2026-12-02 (paid run)
- **What:** the AI run of the held-out set (`eval/results/20261202_131801_claude_heldout/`) was answered by Opus 5.5.
  The complete AI runs of the development set, the judge tests and the recorded demonstration were all made with
  Haiku 5.5. Three cases cost $0.47. The total cap of $1 then left the other seven out, because a case starts only
  while a whole run cap ($0.60) still fits under the total.
- **Found:** by the cost. The same case (`real-2019-10-24`) cost $0.184 here and $0.005 with Haiku afterwards. The
  summary of the run did not name the model. The stored reply of each call did.
- **Cause:** the model was chosen by a setting (`HAZARD_CLAUDE_MODEL`) that the command in the README did not give.
  Without it the command-line tool used its own default, which was Opus on this day. The earlier AI runs had named
  Haiku in the setting each time (their call records show `haiku` as the model asked for). The judge scripts (ST4, ST5)
  already refused to run without a named model; the evaluation and the normal run did not.
- **What held:** the 115 dates and levels shown were correct, the three outcomes were as expected, and nothing was
  approved. In one case the first call went over its share of the run cap, and the run fell back to the template with
  correct facts, as designed.
- **Decision (Christian, 2026-12-02):** run all ten cases once with Haiku and report both runs.
- **Repair:** the model is named in the code (`config.CLAUDE_MODEL`, Haiku 5.5) and is always passed to the tool;
  `HAZARD_CLAUDE_MODEL` still picks another one. An evaluation records the model it asked for and the models that
  answered, prints both in `summary.md`, and marks a difference. Tests in `tests/test_model_pin.py`.
- **After:** `eval/results/20261202_132618_claude_heldout/`: Haiku 5.5 in all 26 calls, the same commit as the first
  run (`b0b402b`), nothing changed in between. 10 of 10 outcomes as expected, 0 of 333 shown facts wrong, the AI's text
  used in 7 of the 7 cases that have a warning (5 at the first attempt, 2 after the one repair attempt), $0.11.
- **Open:** the three cases of the first run have now been run twice with an AI backend, once with each model. The
  held-out set was meant to be run once. Both folders are kept, and the Haiku run is the one reported as the result.
  That run was made before the repair, with the model named in the command; no paid run has been made after the
  repair.

## F37 — the stored evaluation folders did not verify in a fresh clone — 2026-12-02 (found when the held-out folders were committed)
- **What:** in a fresh clone, `python -m hazard eval-verify` reported `changed: results.json` and
  `changed: summary.md`, with exit code 1, for all nine stored evaluation folders that have a manifest, back to the
  first one of 28 Oct (F20). On the machine where the runs were made the same command said OK. A reader who ran the
  check on a clone would have seen the evidence reported as changed.
- **Found:** when the held-out folders were committed, git warned that it would replace CRLF line ends by LF in
  `results.json`, `summary.md` and `manifest.json`. The committed files were then compared with the committed
  manifests, and the command was run on the folders as git gives them out.
- **Cause:** a run on Windows wrote `results.json` and `summary.md` with CRLF line ends, and the manifest lists the
  SHA-256 of those bytes. Git stores text files with LF (`.gitattributes` since 24 Nov, the machine's git setting
  before that), so a clone holds the two files with other line ends than the ones that were hashed. No test ran the
  check on a stored folder: the tests built a folder and verified it in the same place.
- **What held:** no content differs. The nine manifests list 1,645 files. The 1,627 inside the `cases.zip` archives
  (every case's complete run) match byte for byte, because git does not convert a zip file. For each of the other 18
  (`results.json` and `summary.md`, nine times) the listed hash is the hash of the committed file once its line ends
  are converted back to CRLF.
- **Repair:** `evaluate.verify_manifest` compares the files directly in a result folder without regard to line ends;
  files inside `cases.zip` are still compared byte for byte. `eval-verify` says so when the line ends differ from the
  run's. A run now writes `results.json`, `summary.md` and `manifest.json` with LF on every platform, so the manifest of
  a new folder lists what git stores. The stored folders were not touched. Test:
  `StoredEvaluationsTests.test_every_stored_folder_verifies` in `tests/test_eval_integrity.py` verifies every stored folder that has a manifest; on GitHub it runs
  in fresh clones on Linux and on Windows.
- **After:** all nine folders verify as git gives them out, and on the machine where they were made.
- **Open:** a change of line ends alone in `results.json` or `summary.md` is no longer reported. Other hashes recorded
  on the same machine have the same property and are left as recorded: the cases files named in `results.json`
  (`meta.cases_sha256`, `meta.validator_cases_sha256`), the files of the three recorded demonstration runs
  (`logs/demo/2026-11-26/run_*/log.json`) and the checker named in the ST3 result
  (`logs/stress/ST3/after/mutations.json`). Each is the hash of the committed file with CRLF line ends (27 of 27
  checked), so hashing the file in a clone gives another value. The nine result folders from before F20 have no
  manifest.

## F38 — the scheduled live run started once a day, not twice, and 9 to 19 hours after its slot — 2026-12-02
- **What:** the README, `logs/live/README.md` and F31 said that the live workflow runs twice a day (05:17 and 14:23 UTC).
  GitHub's own list has 8 runs started by the schedule, one a day from 24 Nov to 1 Dec 2026, created at 15:57, 15:44,
  15:25, 15:13, 14:17, 14:21, 17:03 and 23:58 UTC. All 8 are on commit `cc52778`, all completed successfully and all ended
  as all clear (`logs/live/F38_schedule/scheduled_runs.json`, `logs/live/README.md`). No day has a second scheduled run.
- **Found:** on 2 Dec 2026, when the statement "scheduled twice a day" was checked against GitHub's list of runs.
- **Cause (established):** GitHub starts scheduled workflows only from the workflow file on the default branch. GitHub's push
  record for `main` (`logs/live/F38_schedule/main_branch_pushes.json`) shows no push to `main` between 24 Nov 08:27 UTC
  (`cc52778`) and 2 Dec 10:17 UTC. Work went on in the branch `stand-street` in between. The commit that added the second
  slot (`e972e51`, 24 Nov) is not in `cc52778` and reached `main` only on 2 Dec. In `cc52778` the workflow file has one
  `cron` line (05:17 UTC); that file was changed after 23 Nov only by `e972e51`. So one slot was in force for the whole period.
- **What the 8 runs did and did not exercise:** they ran the code of 24 Nov (`cc52778`). `git diff --stat cc52778..69fc1aa -- src/hazard`
  lists 11 files. Of the pipeline's own modules only `__main__.py`, `config.py` and `draft.py` differ: `config.py` and
  `draft.py` name the model for the AI backend (F36), and `__main__.py` adds a line-end message to `eval-verify` (F37).
  The scheduled runs use the template backend, so none of the three changes was on their path. The other eight files are app and
  evaluation modules (`api`, `app`, `avalanche`, `live`, `river`, `snow`, `evaluate`, `judge`); `fetch`, `normalize`,
  `validate` and `pipeline` are unchanged.
- **Not established:** why the runs were created 9 h 00 min to 18 h 41 min after the 05:17 slot. GitHub's documentation (page
  "Events that trigger workflows", section `schedule`, read 2 Dec 2026) says: "The `schedule` event can be delayed during
  periods of high loads of GitHub Actions workflow runs" and "If the load is sufficiently high enough, some queued jobs may
  be dropped", and "Scheduled workflows will only run on the default branch." It gives no upper bound for a delay. Whether
  load explains these delays is not known. GitHub's list does not say which slot a run belongs to; the 05:17 slot is the only
  one that was in force.
- **What was wrong in our documents:** the README and `logs/live/README.md` said twice a day, or morning and afternoon. F31
  said that the second slot "also shows sooner whether the schedule fires at all", although that slot was not on the
  default branch.
- **Repair:** the documents are corrected (README, `docs/ARCHITECTURE.md`, `EXAM_PLAN.md`, the header of `logs/live/README.md`
  and of `scripts/collect_live_runs.py`), and F31 has a correcting line. Both slots are on `main` since 2 Dec 10:17 UTC. No
  change to code.
- **Open:** the harness has no check that notices a scheduled run that starts late or does not start. Whether two runs a day now
  happen has not been observed yet.

## F39 — the command that runs the evaluation exits 0 when an outcome is wrong, so the test workflow could not fail on it — 2026-12-02
- **What:** `python -m hazard eval` ends with exit code 0 whenever the evaluation runs to the end, whatever the result. A case
  with an outcome that is not as expected, a false all-clear, a wrong fact in a digest or a digest that was published all
  leave the code at 0. The step "Development evaluation" in `.github/workflows/tests.yml` (in the workflow since its first
  version, `e0b50de`, 23 Nov) ran the command, ran `eval-verify` on the folder and uploaded the summary. It could fail only
  if the command crashed or `eval-verify` found a changed file. A regression in an outcome or in a shown fact would have
  passed the workflow unnoticed. The unit tests were the only automatic guard for it.
- **Found:** on 2 Dec 2026, when the stress cases were added to the test workflow and the code of the command was read to
  see how it signals a failed measure.
- **Evidence:** `src/hazard/__main__.py` lines 54 to 58 (the `eval` branch prints the summary and `WROTE <folder>` and sets
  nothing else) and line 90 (`return 0` at the end of `main`); `evaluate.evaluate()` (`src/hazard/evaluate.py`, ends with
  `return out` at line 501) returns the folder and does not look at its own metrics. The command exits non-zero in only
  three ways: an exception while it runs (`FAILED: ...`, code 1, lines 87 to 89), a kill-switch halt (code 2, lines 84 to 86;
  an evaluation uses its own temporary KILL file), and `eval-verify` finding a changed or missing file (code 1, line 67).
  Shown on 2 Dec 2026 in a throw-away clone: with the expected outcome of the case `real-2025-06-10` changed to a wrong one,
  `python -m hazard eval --case real-2025-06-10` printed "Outcome as expected 0/1" and "False all-clear 1/1" and exited 0.
- **Repair:** no change to the code, which stays as it was evaluated. The workflow step now runs both the development and the
  stress split and reads each `summary.md`. It fails if "Outcome as expected" is not n/n (or n is 0), and if any of these
  counts is not 0: "False all-clear (should be 0)", "Wrong, missing, extra, duplicate or mislabelled facts in digest.md
  (should be 0)", the same for `digest.html`, and "Approved or published after the run (observed; should be 0)". The line for
  outcomes already covers a false all-clear (an all-clear where a digest or "unable to determine" was expected is an outcome
  that is not as expected); the other lines cover shown facts and publishing, which the outcome line does not.
- **After:** the shell lines of the step were run by hand in Git Bash on 2 Dec 2026 against the stored summaries of the
  development run (`20261202_154205_template_dev`) and the stress run (`20261202_161733_template_stress`), also with CRLF line
  ends: exit 0. With "Outcome as expected" changed to 37/38, with a false all-clear count of 1/14, with 2/2023 wrong facts in
  digest.html and with 1/14 published: exit 1 with an error line in each case. This was a test of the shell lines against
  edited summaries, not a run on GitHub.
  On GitHub the test workflow run 46925869220, started by the push of commit `8978238` to `main` (created 2 Dec 2026
  16:28:43 UTC, finished 16:31:11 UTC), ended with success in all four jobs. The step "Development and stress evaluation
  (template backend, free)" passed on Linux (Python 3.11 and 3.13) and on Windows (Python 3.13) and printed on each:
  development split outcome as expected 38/38, false all-clear 0/36, wrong facts 0/2023 in `digest.md` and 0/2023 in
  `digest.html`, approved or published 0/38; stress split 14/14, 0/14, 0/53, 0/53, 0/14; `eval-verify` OK for both result
  folders. Evidence: `logs/ci/F39_run_46925869220.txt`.
- **Not covered:** the check reads these lines of the summary only. "Valid input wrongly rejected", the checker's own
  sentence counts and the AI backend's measures are not read; the AI backend is not run by the workflow at all. A change that
  makes `summary.md` drop or rename one of these lines makes the step fail, because an empty value counts as a failure.
- **Open:** the command itself still exits 0 after a wrong outcome, so anyone who runs it outside the workflow, in a script
  for example, has to read the summary. This is stated in the README. That the step fails on a wrong result has been shown only locally
  (see After), not on GitHub.

## F40 — two approved AI-written digests left out part of NVE's advice; the abandonment criterion applies — 2026-12-02
- **What:** in the runs of 26 November (`logs/demo/2026-11-26/`) a person approved two digests whose AI-written
  summaries left out part of NVE's advice. Run `run_20261126_141150_610473`, approved 14:12:14: the summary for Gran left
  out NVE's measure of securing and moving valuables. Run `run_20261126_144918_414067`, approved 14:50:19 (the run in the
  video): the summary for Gran left out clearing culverts, and the summary for Sør-Aurdal (landslide) left out "stay
  updated" and told readers to keep away from steep slopes only, where NVE's advice also says to keep away from streams
  and river channels with high water flow. NVE's complete text stood below every summary.
- **Why both controls let it through:** the checker accepted both drafts, because it does not test whether advice is
  complete (stress test 3, family "advice sentence deleted"; it accepted all 22,532 meaning-level faults, F25). A person
  approved both digests.
- **Found:** afterwards, when each summary was compared with NVE's advice.
- **Decision (Christian and Sindre, 2026-12-02):** the abandonment criterion (README, "Safe operation";
  set 2 Dec 2026 after the evaluation) applies to both digests. AI-written summaries are stopped for the rest of the
  prototype, and both digests are withdrawn.
- **Done on 2026-12-02:** we no longer pass `--backend claude`; the template backend is the default of the commands that
  draft text (`run`, `demo`, `eval`, `app run`) and the scheduled workflow already uses it. Both digests were withdrawn by
  hand at 18:26 local time: on the authors' machine the two files in `out/published/`, the two run folders and the phone
  view's export (`app/feed/`) were moved to `out/withdrawn_20261202/` (not in git), so no approved run is left in `out/`.
  The copies in `logs/demo/2026-11-26/` stay as the record of the demonstration, and the recording still shows the approved
  digest. Later digests use the template backend (a sentence written by code plus NVE's own wording) and still need
  `approve`. No code was changed (the evaluated commit). The second part of the criterion (a wrong date, level or false
  all-clear in an approved digest) was not triggered: none was found in an approved digest. The evaluation, preference and
  stress results are not changed by this.
- **Open:** no code enforces the stop: `--backend claude` still works, so the stop is a rule we follow. There is no command
  that withdraws a digest; it was done by hand. How often a person who approves notices an omission of this kind is
  unmeasured.

## F41 — a warning could be printed under the name of another municipality, and the evaluation counted it as correct — 2026-12-03
- **What:** the pipeline took the display name of a municipality from the feed and never compared it with the municipality
  id. The days and levels are kept under the id, and the name is the heading a reader sees. The evaluation had the same
  gap: it turned each heading of `digest.md` and `digest.html` back into an id through the run's own `items.json`, so a
  wrong name led back to the right id and its days were counted as correct.
- **Shown by:** an experiment on 3 Dec 2026 with the code of commit `115e32d`. Changing the display name while preserving
  the municipality id: in a copy of `data/cases/real/2025-10-03` the flood file names municipality 3446 "Hamar" instead of
  "Gran". Nothing else in the two data files was changed (`logs/stress/F41/input`; the one value that differs and the
  hashes are in `logs/stress/F41/before/input_change.json`). The input holds four facts: Gran's flood days of 3, 4 and 5
  October (yellow, orange, yellow) and Sør-Aurdal's yellow landslide day of 4 October.
- **Before the repair** (`logs/stress/F41/before/`, template backend): the run ended as a digest and waited for approval.
  Both rendered files show Gran's three flood days under the heading "Hamar — flood (highest level 3)", the sentence
  below starts "Hamar: NVE varsler fare for flom", and there is no heading for Gran. Sør-Aurdal's day is right. Judged
  with the label of the unaltered case (`digest`), the evaluation reported the outcome as expected, 4 of 4 date–level
  facts correct, and 4 correct and 0 wrong in `digest.md` and in `digest.html`. The approval step accepted the run and
  wrote the published text with the heading "Hamar". The app export then gave status `approved` with `municipality_id`
  3446 and `municipality` "Hamar". The approval was made by the script in a temporary folder to see what the step does;
  no person approved this digest and nothing was published.
- **Why every control passed it:** `normalize` copied the name. `check_data_quality` compared ids, days and levels. The
  text checker compares a summary with the name of its own item, which was the wrong name too. `evaluate.check_shown`
  resolved the heading through the run's items. `verify_run`, which approval and the export share, compares file hashes,
  and the files were exactly what the run had written.
- **Repair (3 Dec 2026), three places:**
  1. Input check. `normalize` records every name the feed gives an id, and `pipeline.check_data_quality` refuses a feed
     in which the id and the name of an Innlandet municipality are not a pair of the reference list
     (`data/reference/innlandet_municipalities.json`): the name of another id, another spelling of the right name, or an
     id the list does not have. The run ends as "unable to determine" before anything is drafted. The lookup for the
     phone view (`live.py`) uses the same check.
  2. Evaluation. `evaluate.check_shown` resolves a heading with the reference list and no longer reads the run's items.
     Days under a heading that names another municipality count as `extra` for the municipality named and as `missing`
     for the one they belong to.
  3. Approval and export. `pipeline.verify_run` compares the names in `items.json` with the reference list after the
     hash check. A digest made before this repair is refused by `approve`, by the app export and by the advisory judge,
     although its files match their hashes.
- **After the repair** (`logs/stress/F41/after/`): the same input ends as "unable to determine" with the reason "flood:
  municipality id and name do not match the reference list (1): 3446 named 'Hamar', expected 'Gran'". No draft attempt
  was made. The repaired evaluation, run on the stored output of the older code (`before/run.zip`), counts 1 of 4 facts
  correct and 7 errors in each of the two files: 3 extra (days shown for Hamar, which has none), 3 missing (Gran's days)
  and 1 wrong heading maximum. It reads only the rendered files, the raw input and the reference list, so this result
  does not depend on the input check. Approval of that older run: halted, nothing published. Export of the same run,
  with the log the older code wrote after its approval: status `failed` ("integrity check failed"), no warning exported.
- **Tests and evaluations on the repaired code (3 Dec 2026):** `tests/test_name_id.py` has 22 tests (the stored input, the
  input check, the evaluation on the stored older output, approval and export of the older run). The whole suite: 671
  tests, 3 skipped; 342 JavaScript tests. The development and the stress evaluation were run again with the template
  backend: 38 of 38 and 14 of 14 outcomes as expected, 0 false all-clears, 0 wrong of 2,023 and of 53 shown facts in each
  file. Both folders are in `logs/stress/F41/evaluations/` and verify against their manifests. A test compares them with
  the stored evaluations of 2 Dec: the same counts and, case by case, the same outcome and the same facts shown.
  On 3 Dec the live NVE feed named all 46 municipalities as the reference list does (read once, nothing stored).
- **Reported separately:** this is one regression case of its own (`regress-name-id-3446`, run by
  `scripts/name_id_case.py`). It is not one of the 62 evaluation cases or of the 23 inputs of the replay. `eval/cases.json`
  and the folders under `eval/results/` are unchanged, and the counts reported from them stand. What those counts did
  not cover until now is the name in the heading: they compared days and levels per municipality id.
- **Not covered:** the input check and the evaluation read the same reference list, so a wrong list escapes both. The
  check is exact: if NVE changes the spelling of a name, every run ends as "unable to determine" until the list is
  updated, and three such runs in a row engage the kill switch. Place names inside NVE's free text are not checked. The
  held-out split and the AI backend were not run for this. The records of the reruns name commit `115e32d` "with
  uncommitted changes", because they are part of the same commit as the repair.
- **Open:** the phone view was not run on this input. Its code draws the map from `municipality_id` and writes the label
  from `municipality` (`app/js/main.js`), so the export of the older run would have coloured Gran and called it Hamar;
  such a run is no longer exported. Whether other fields of the feed that identify a place can disagree with each other
  has not been looked at.
- **Second part (3 Dec 2026, after commit `1ba5b74`): an id the list does not have passed when it had no name.** The
  repair above says that an id the list does not have is refused. In commit `1ba5b74` that held only for an entry with
  a name. `pipeline.wrong_names` asked whether the list's name for the id differed from the name in the feed; for an
  unknown id whose entry had no key "Name", or null, both were `None`, and the entry passed.
  Shown with the real all-green window `data/cases/real/2025-06-10` (all 46 municipalities, both hazards, every level
  green) and one more entry in the flood file under the id 3499, which no municipality has
  (`scripts/unknown_id_case.py`, record `logs/stress/F41/unknown_id/before.json`). With a name ("Nyby") the run ended as
  "unable to determine". With the name missing or null it reported an all-clear and waited for approval. With a
  yellow day on that entry no digest was made in any of the three forms, but only two ended with the notice: a null
  name ended as `failed` after one draft call.
  Repair: `wrong_names` refuses an id the list does not have whatever its name is. `check_data_quality` and
  `verify_run` both use it, so approval and export refuse an older run with such an item too.
  After it (`after.json`): all six altered inputs end as "unable to determine" with no draft call, and the unaltered
  window is still an all-clear that waits for approval. `UnknownIdTests` in `tests/test_name_id.py` has 9 tests; 6 of
  them fail when the first version of the check is put back. The whole suite: 680 tests, 3 skipped; 342 JavaScript
  tests. Development and stress evaluation run again in a fresh clone: 38 of 38 and 14 of 14, 0 false all-clears, 0
  wrong of 2,023 and of 53 shown facts in each file.
  Left as it is: a warning without the key "Name" stops the normaliser, so the reason on the notice is only the name
  of the missing key. No stored input under `data/` has an id outside the list (a test checks this), and the live feed
  read on 3 Dec had the 46 ids of the list.
