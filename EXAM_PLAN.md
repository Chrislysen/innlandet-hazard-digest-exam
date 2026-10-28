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
  28 Oct 2026: 122.94 m; Aug 2023 daily peak 125.14 m (13 Aug).
- Terrain: Terrarium elevation tiles; base map: Kartverket topo cache (no key).

## Open questions
1. Height datum of HydAPI levels vs. NN2000 flood zones (must match before comparing).
2. NVE's current official definition of flood warning levels in terms of return period. Do not link a warning colour
   to a flood zone until confirmed from an NVE source.
3. Whether this repository is made public at the end or examiners are given access.

## Rules
- Never fabricate measurements, participants, meeting reports or evidence of a repair.
- Preserve failing inputs and outputs before fixing them.
- Keep documentation consistent with the code that exists.
- Paid model runs: agree run count and budget first.
