# Exam plan (KIUA-2003)

Working repository for the exam. Compulsory 2 is frozen in the public repository
(`Chrislysen/innlandet-hazard-digest`, tag `compulsory-2`) and is not changed here.

**Deliverables:** group presentation, recorded as a video on 26 Nov 2026 (the lecturer allowed a recording in place of
the live demonstration in weeks 46–47); white paper (7–8 pages) 3 Dec 2026, 11:59, Wiseflow; repository tagged `exam`;
at least 8 meeting reports.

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
The plan as written on 28 Oct 2026. What was built, and when, is in [`docs/CHANGES.md`](docs/CHANGES.md); what was not
done is under "Status on 2 Dec 2026" below.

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
  (NVE report 2025/03); also Stange, Ringsaker, Lillehammer, Gjøvik, Elverum, Kongsvinger. This list said "not Otta"
  until 24 Nov: NVE has calculated flood areas there in other layers of the same service (20 to 22), see F27.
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
- Licences (per external review; checked against the providers' own pages on 2 Dec 2026, what was found and what is
  still open is in [`docs/APP.md`](docs/APP.md#data-sources-and-credits)): NVE flood zones NLOD, credit "Kilde: NVE"; HydAPI NLOD;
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
- Still to do on 28 Oct: Christian/Sindre approve the scenario runs; try it on a real phone (`--lan`); 200 % text zoom;
  widths below 500 px; performance. On 2 Dec 2026 the real phone, 200 % text zoom, widths below 500 px and performance on
  a phone are still open ([`docs/APP.md`](docs/APP.md), [`docs/PHONE_CHECK.md`](docs/PHONE_CHECK.md)); whether the scenario
  runs were approved is not recorded in the repository.
- Fresh clone checked 2026-10-28 (commit e94f607): 132 tests pass (1 skipped) and the template development evaluation
  matches the committed one; the only differences are the six sentences added for F22. On 3 Dec 2026 the suite has
  680 Python tests (2 skipped on the author's machine, 3 in a clean clone) and 342 JavaScript tests (README, "Run it").

## Evaluation status (28 Oct 2026)
- Template, development set: `eval/results/20261028_233502_template_dev` (commit `371f2cb`): checker bad accepted
  0/27, good rejected 0/16.
- First complete AI run (Haiku, 38 development cases, $0.51): `eval/results/20261028_211729_claude_dev`; outcome as
  expected 38/38, wrong facts shown 0/2023, agent draft used 17/29. Found F22 (checker too strict); repaired.
- Second AI run after the F22 repair ($0.50): `eval/results/20261028_222423_claude_dev`; agent draft used 23/29,
  first attempt 16/29. Its checker rows are wrong (F24, see failures.md).
- API spend, by 2 Dec 2026, against the plan's budget of $5: about $1.71 of $5 on the evaluation folders billed to the API
  key ($1.13 by 28 Oct, including a $0.12 Sonnet test; $0.58 for the two held-out AI runs on 2 Dec, F36). That is not the
  whole spend. Not in the figure: the two judge experiments ($0.21 for ST4 and $0.15 for ST5), and the first paid run
  (`20261028_193421_claude_dev`), which stored $2.86, of which $2.50 was assumed and not measured (F16), so its true cost
  is not known. A total cannot be stated exactly (`report/material/tables/T8_cost_per_run_type.csv`).
- Held-out set: not run on 28 Oct. Run on 2 Dec 2026 with the template backend and with the AI backend (see the
  status below).

## Status on 2 Dec 2026
- **Presentation:** recorded as a video on 26 Nov 2026.
- **Abandonment criterion, applied 2 Dec 2026 (evening):** both students decided that it applies to
  both digests approved in the runs of 26 November, whose summaries left out parts of NVE's advice (F40). AI-written summaries are
  stopped for the rest of the prototype (`--backend claude` is no longer passed; no code enforces this), and both digests
  were withdrawn by hand at 18:26 local time. The recording still shows the approved digest.
- **Built since 28 Oct:** listed in [`docs/CHANGES.md`](docs/CHANGES.md) and the README; the failure log runs to F41.
- **Evaluation on the submitted code (commit `69fc1aa`, 2 Dec 2026):** development set,
  `eval/results/20261202_154205_template_dev`, 38 of 38 outcomes as expected; stress cases,
  `eval/results/20261202_161733_template_stress`, 14 of 14 (`docs/RESULTS.md`).
- **White paper:** sources, generators and the draft are in `report/` (`python scripts/build_paper.py`); due 3 Dec 2026, 11:59.
- **Automation:** `tests.yml` runs the tests and the template development and stress evaluations on Linux and Windows
  on every push (the step reads the summary, because `eval` exits 0 either way, F39); `live.yml` runs the live pipeline
  on a schedule up to the human gate and keeps the kill-switch state between days. It has two daily slots, both on `main`
  since 2 Dec 2026. `logs/live/` lists 16 runs, 8 of them started by the schedule (24 Nov to 1 Dec, one a day, on the
  code of 24 Nov, started 9 to 19 hours after the slot, F38).
- **Licences:** the data sources' terms were checked against the providers' own pages on 2 Dec 2026; the result and the
  open points are in [`docs/APP.md`](docs/APP.md#data-sources-and-credits).
- **Held-out set:** run once on 2 Dec with the template backend, on commit `b615d6a`: 10 of 10 outcomes as expected,
  0 of 333 facts wrong, and of the 6 checker sentences 2 of 4 bad ones accepted and 1 of 2 good ones rejected
  (`eval/results/20261202_123945_template_heldout/`). Run the same day with the AI backend (Haiku 5.5, commit
  `b0b402b`, same pipeline code): 10 of 10 outcomes as expected, 0 of 333 facts wrong, AI draft used in 7 of 7 cases
  with a warning (`eval/results/20261202_132618_claude_heldout/`). A first AI run was answered by Opus by mistake and
  stopped after 3 of 10 cases; those three have been run twice with an AI backend (F36).
- **Meeting reports:** 01 to 08 are in `logs/meetings/`; the runs from the recording are in `logs/demo/2026-11-26/`.
- **Done on 2 Dec 2026:** the quick preference test (`eval/preference/`): ten respondents, the AI's version chosen in 53
  of 60 choices, 8 of 10 respondents lean to it, none to the template's (a preference, not a measure of correctness;
  `docs/RESULTS.md`).
- **Not done:** the blind AI-versus-template ratings (`eval/compare/PROTOCOL.md` is a proposal, no ratings exist); the
  reader test (`eval/reader_test/`, no participants); the second-author label review (`eval/REVIEW.md`, 0 of 52 cases
  and 0 of 66 sentences); a person's review of the 26 texts the advisory judge flagged (ST5,
  `logs/stress/ST5/review_sheet.csv`); the check on a real phone (`docs/PHONE_CHECK.md`).
- **Open decisions:** F17 (reassuring official text is shown unaltered; the person at approval is the guard). The two
  held-out cases on window 2025-10-10, which stress cases also used, are reported separately in the results.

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
