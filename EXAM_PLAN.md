# Exam plan (KIUA-2003)

Working repository for the exam. Compulsory 2 is frozen in the public repository
(`Chrislysen/innlandet-hazard-digest`, tag `compulsory-2`) and is not changed here.

**Deadlines:** live demonstration weeks 46–47 (9–22 Nov 2026); white paper (7–8 pages) 3 Dec 2026, 11:59, Wiseflow;
repository tagged `exam`; at least 8 meeting reports.

## Research question
How effectively can a staged AI workflow produce understandable Norwegian–English hazard digests while preserving
source facts and detecting incomplete warning data?

| Sub-question | Evidence |
|---|---|
| Does the AI improve usefulness over the deterministic template? | Same cases, both backends, one human-review rubric (and the small reader test). The template is the baseline the AI must beat. |
| Does it preserve the source meaning? | Structured facts and date–level pairs checked automatically; advice, uncertainty and NO/EN consistency reviewed by us. |
| Do the safeguards prevent misleading output without refusing everything? | Injected incomplete data, malformed responses and hostile text, before and after repairs; count bad outputs accepted AND valid inputs rejected. |

"Easier to understand" is a hypothesis until measured. A finding that the template is as good or better is a valid result.

## Phases

| When | Outcome | Done when |
|---|---|---|
| 29 Oct – 3 Nov | **Correct facts.** Canonical warning records (municipality, hazard, day, level, source id/version). Fix: the template applies the maximum level to every day (yellow 29 Oct + orange 30 Oct is rendered as "orange from 29 to 30 Oct" and the validator accepts it). Distinct outcomes: digest, all-clear, unable to determine, fallback, withheld text, halted. | Regression tests for mixed levels and gaps; the run log names the outcome. |
| 29 Oct – 3 Nov | **Evaluation harness.** 30–40 cases, mostly real archived warnings (Aug 2023 storm Hans, May–Jun 2024), plus labelled synthetic edge and must-reject cases. Expected outcomes written by hand, not by the validator. Development and held-out sets split by incident. | One command prints counts and denominators per measure. |
| 4 – 8 Nov | **Two stress tests.** Input perturbation (wrong types, misleading text, injection) and dependency failure (missing days or municipalities, malformed or truncated payload, timeout, stale data). For each: failing input and output preserved → stage where it propagates → repair → original and related unseen cases re-run. | Evidence files in `logs/stress/`; the failure log is updated. |
| 5 – 12 Nov | **Phone and map view.** Pretend notification → 3D map of the municipality → NVE flood zones (20/200/1000-year) → Mjøsa water level vs. Aug 2023 peak → summary, per-day levels, official text, provenance, approval status. Shows only approved digests; unknown data is shown as "unable to determine". | Runs offline from saved data for the demo. |
| 9 – 22 Nov | **Demo and reader test.** Small exploratory comparison with real readers: official text vs. template digest vs. AI digest (vs. map view). Questions: which municipality, hazard, dates, whether the level changes. Measure accuracy and time. | Results from real participants only, no personal data. |
| 23 Nov – 2 Dec | **White paper and release.** Results with counts, failures and limits; ≥ 8 meeting reports; tag `exam`. | Fresh clone reproduces the evaluation. |

## Measures (always with counts and denominators)
- Correct date–level associations.
- Incorrect outputs accepted by the validator (misses) and correct outputs rejected (over-rejection).
- Incomplete feeds handled as "unable to determine" (never all-clear).
- Agent success vs. fallback rate; cost and latency per run.
- Reader accuracy and time per presentation.

## Verified data sources (28 Oct 2026)
- Warnings: NVE Varsom API (no key).
- Flood zones: `https://kart.nve.no/enterprise/rest/services/Flomsoner2/MapServer` (no key, GeoJSON). Hamar mapped May 2025
  (NVE report 2025/03); also Stange, Ringsaker, Lillehammer, Gjøvik, Elverum, Kongsvinger; not Otta.
- Water level: NVE HydAPI station 2.101.0 "Hamar (Mjøsa)", parameter 1000; key in `.env` (see `.env.example`).
  Stored in **NN1954**; at Hamar NN2000 = NN1954 + 0.21 m (NVE report 3/2025, sect. 2.2). 28 Oct 2026 16:00 UTC:
  122.94 m NN1954 = 123.15 m NN2000. Aug 2023 daily peak 125.14 m NN1954 (13 Aug) = 125.35 m NN2000.
- Mjøsa statistical flood levels (NVE report 3/2025, Table 1-1, NN2000, valid for the whole lake except north of
  Lillehammer, unchanged to 2100): mean flood 123.7, 5-yr 124.1, 10-yr 124.4, 20-yr 124.8, 50-yr 125.7, 100-yr 126.3,
  200-yr 127.0, 1000-yr 128.9 m. NVE recommends adding 30 cm safety margin in practical use, and 50 cm for waves at Hamar.
- Warning levels (Varsom, "Slik lages flomvarsel"): yellow = flow between mean flood (2–3-year) and 5-year flood;
  orange = 5- to 50-year; red = above 50-year. Varsom: locally there can be little connection between return period
  and damage. These are flow thresholds per area, so the 20/200/1000-year map layers are NOT yellow/orange/red.
- Terrain: Terrarium elevation tiles; base map: Kartverket topo cache (no key).
- Licences (per external review, to be checked before use): NVE flood zones NLOD, credit "Kilde: NVE"; HydAPI NLOD;
  Kartverket topo CC BY 4.0 "© Kartverket" (zoom 12–20 contains Geovekst data: no offline tile bundle without
  permission); Terrarium: keep Tilezen/Joerd source attributions.

## Map view: what may be shown
- Measured Mjøsa level (converted to NN2000) on a scale with NVE's statistical levels (mean, 5, 20, 50, 200, 1000-yr)
  and the Aug 2023 peak. Labelled as a comparison, not as the warning.
- Flood-zone layers labelled by return period ("area under water in a 200-year flood"), never by warning colour.
- The warning's colours only from the warning itself.

## Phone and map view: status (28 Oct 2026)
- Built: `app/` (`python -m hazard app run|export|serve`), 8 scenarios incl. Storm Hans (real), Gran level change (real),
  injection and broken feed. Desktop briefing layout (list, map, details) and phone layout; scenario titles in NO and
  EN. Tests: `tests/test_app.py`.
- Mjøsa gauge shows the daily mean on the selected day (HydAPI, real scenarios), the highest daily mean in the window
  and the latest saved value.
- Still to do: Christian/Sindre approve the scenario runs; try it on a real phone (`--lan`); 200 % text zoom; widths
  below 500 px; performance.
- Fresh clone checked 2026-10-28 (commit e94f607): 132 tests pass (1 skipped) and the template development evaluation
  matches the committed one; the only differences are the six sentences added for F22.

## Evaluation status (28 Oct 2026)
- Template, development set: `eval/results/20261028_233502_template_dev` (commit `371f2cb`): checker bad accepted
  0/27, good rejected 0/16.
- First complete AI run (Haiku, 38 development cases, $0.51): `eval/results/20261028_211729_claude_dev`; outcome as
  expected 38/38, wrong facts shown 0/2023, agent draft used 17/29. Found F22 (checker too strict); repaired.
- Second AI run after the F22 repair ($0.50): `eval/results/20261028_222423_claude_dev`; agent draft used 23/29,
  first attempt 16/29. Its checker rows are wrong (F24, see failures.md).
- API spend so far about $1.13 of $5 (including a $0.12 Sonnet test).
- Held-out set: not run. Run once, at the end.
- Automation (branch `ci`): `tests.yml` runs the tests and the template development evaluation on Linux and Windows on every push; `live.yml` runs the live pipeline daily up to the human gate and keeps the kill-switch state between days (evidence in `logs/live/`).

## Where to continue (updated 23 Nov 2026)
**Deadlines:** recording of the group presentation **Thursday 26 Nov 2026** (the lecturer allowed a recording); white
paper (7–8 pages) 3 Dec 2026, 11:59, Wiseflow; repository tagged `exam`; at least 8 meeting reports.

**Done since 28 Oct (git log):** kiosk and storm Hans replay (4 Nov); demonstration site `/stage`, `/glass`, `/replay`,
real approved feed and NVE landslide events (23 Nov); `tests.yml` and a daily `live.yml` with the kill switch shown in
7 demonstration runs (`logs/live/`); "Stand here" 3D view with landslide layers; mutation benchmark of the checker
(119,134 faults; `logs/stress/ST3_*.md`) and the F25 repair; template evaluation re-run at 1fe4726 (38/38, 236 tests);
material for the white paper in `report/material/` (`python scripts/make_paper_material.py`). Advisory AI judge tested (ST4, two prompts, neither meets the bar set in advance; F26) and run over 500 real unchanged texts (ST5: 26 flagged, **0 of 26 reviewed by a person**: `logs/stress/ST5/review_sheet.csv`, each reviewer saves `review_sheet_<name>.csv`, then `python scripts/judge_sweep.py --score`). API spend so far about $1.56 of $5. Not done: the items under
"People" below (items 6 and 7 have candidates or evidence maps only).

**Hard requirements, in this order:**
1. **Recording by Thursday 26 Nov.** Take list in `docs/DEMO.md`; approve or reject the demo digests written on 23 Nov
   (agent-written, local, git-ignored; one says "moderat fare for flom", read it against NVE's text first).
2. **At least 8 meeting reports.** 1 so far. Write them as meetings happen; never reconstruct.
3. **White paper, due 3 Dec 11:59:** LaTeX, NeurIPS preprint, 7–8 pages, written by us (agent output is not
   acceptable as report text). Appendices: prompt logs (choose from `report/material/prompt_log_candidates.md`), raw
   output of one full evaluation run, meeting reports. Departures from Compulsory 2 must be stated and justified.
4. **At the end:** run the held-out set once (cases and sentences; no held-out run exists); tag `exam`; make the
   repository public (the course requires a publicly accessible repository).

**People (only Christian and Sindre can do these), points rather than pass/fail:**
1. Agree `eval/compare/PROTOCOL.md` (a proposal). Then generate the blind sheet:
   `python scripts/make_comparison_sheet.py eval/results/20261028_222423_claude_dev`, rate separately, score with
   `python scripts/score_comparison.py eval/compare/20261028_222423_claude_dev`. No ratings exist.
2. Reader test (`eval/reader_test/PROTOCOL.md`): `responses.csv` has no rows; run it or say in the paper that it was not.
3. Sindre: label review in `eval/REVIEW.md` (`scripts/record_review.py`): 0 of 38 cases and 0 of 66 sentences so far.
4. Decide: F17 (reassuring official text); whether held-out window 2025-10-10 stays held out (it was exposed); whether
   the API keys pasted in the chat are rotated.
5. Fix stale text before the tag: `README.md` says USD 0.25 per run (code: 0.60) and old review counts; `docs/DEMO.md`
   says 133 tests (236); frozen report and this repository spell an author name differently (`changes_since_compulsory2.md`).
6. Collect prompt-log examples (`report/material/prompt_log_candidates.md`, candidates only; confirm the wording).
7. Reflection section for the white paper (what we would specify differently; where human judgment was needed): none
   written. Evidence map with what is missing: `report/material/rubric_evidence_map.md`.

**Feedback from the presentation** (including any failure seen on the recording) must be addressed in the white paper.

## Open questions
1. ~~Height datum~~ resolved: NN1954 + 0.21 m.
2. ~~Warning levels vs. return period~~ resolved (see above); the link is via flow, not via map layers.
3. ~~Public or access~~ resolved: the course text requires a publicly accessible repository; make it public at the end.
4. ~~F15~~ repaired by contract v2: days and levels only in the code-rendered facts line; see failures.md.

## Rules
- Never fabricate measurements, participants, meeting reports or evidence of a repair.
- Preserve failing inputs and outputs before fixing them.
- Keep documentation consistent with the code that exists.
- Paid model runs: agree run count and budget first.
