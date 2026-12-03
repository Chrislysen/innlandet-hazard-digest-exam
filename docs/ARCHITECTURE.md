# Architecture

One page on how the system is put together and why. Results are in [RESULTS.md](RESULTS.md), the app in [APP.md](APP.md); every failure and
repair is in [`logs/failures.md`](../logs/failures.md).

## Five rules, and where each one lives
The design follows five rules. Rules 3, 4 and 5 were already in the Compulsory 2 skeleton (tag `compulsory-2`) as a
code checker, a no-tools agent with a budget and a kill switch, and an approval gate with hashes. Rule 2 existed in
part. Rule 1 took its present form in the exam work: at Compulsory 2 the model still wrote days and levels and code
checked them, which F15 showed could not be done reliably. The exam work tested each rule until it broke and tightened
it. The last column is the evidence that the rule holds, or where it stops holding.

| Rule | Enforced by | Broke as | Evidence now |
|---|---|---|---|
| 1. Facts never pass through the model. Days, levels, municipality and hazard are rendered by code from NVE's structured data. | `normalize.py`, `pipeline.facts_line`, the summary contract in `context/system_prompt.md` | F12, F15: one level stated for days with different levels; a free sentence could pair a colour with the wrong day | 0 of 2,023 date–level facts wrong, checked against a partly independent oracle (it does not use the pipeline's normalise code but shares the file loader and several rules) |
| 2. Unknown is an outcome of its own. Incomplete or broken input gives "unable to determine", never an all-clear. | `pipeline.check_data_quality` (every municipality, hazard and day must be assessed; every municipality id must be in the reference list and carry the name the list gives it) | F13: a missing middle day was silently dropped; F41: a warning could be printed under the name of another municipality | 7 of 7 broken inputs reported as unable; 0 of 36 false all-clears; 23 of 23 injected faults handled, replayed through six code versions |
| 3. What the model writes is screened, and the screen is itself measured. | `validate.py` (structured fields, completeness, lexical screens, claims that need evidence in the source) | F14, F18, F22, F23, F25: correct text rejected; faults accepted | 119,134 injected faults: known forms 0 of 96,602 accepted, new forms 34,902 of 82,361, meaning-level 22,532 of 22,532 (so rule 5) |
| 4. The agent can do nothing but write, within a budget, and the system can stop itself. | `draft.LOCKDOWN_FLAGS` (no tools, MCP or skills), `config.MAX_BUDGET_USD`, `MAX_DRAFT_ATTEMPTS`, timeouts, the `KILL` file after `MAX_CONSECUTIVE_FAILURES` | F16: the budget was too small for large windows; cost was not reported on failure | the flags are passed on every call (`draft.run_cli`); the check that the agent has no tools (`draft.verify_lockdown`) is an opt-in live test (`RUN_LIVE_TESTS=1`), not part of the test workflow, and nothing of its output is stored; measured and assumed cost per call, against the command-line tool's own estimate-based cap (one call reported USD 0.18 against 0.12 granted); the kill switch shown in seven runs of the live workflow on GitHub |
| 5. A person decides. No summary reaches the app without `approve`, and what was approved is what is shown. | `pipeline.approve` and `verify_run` (SHA-256 of the run's files; municipality names against their ids), `app.export` (approved runs only, one generation at a time) | F21: an export could mix two generations; F41: a digest with a wrong heading matched its own hashes | 0 of 38 runs approved or published by the system; export refuses changed files |

A sixth piece is advisory only: `judge.py`, a second model call that flags sentences NVE's text does not support. It
never gates anything and is off by default, because it did not meet the bar set for it in advance (ST4, F26).

## Stages
```
NVE API ─► fetch ─► normalize ─► data-quality guard ─► draft ─► check ─► render ─► person approves ─► export ─► app
                                      │                 │         │
                                      ▼                 │         └─ one repair attempt with the checker's feedback,
                              "unable to determine"     │            then the template
                                                        └─ AI agent (no tools) or template
```

| Stage | Module | In → out | What it guarantees |
|---|---|---|---|
| Fetch | `fetch.py` | NVE Varsom API → raw JSON per hazard | one request round with retries and a stated user agent; the raw input is kept |
| Normalise | `normalize.py` | raw JSON → `Item` (municipality, hazard, day, level, official texts) | Innlandet only; levels parsed strictly; nothing inferred |
| Guard | `pipeline.check_data_quality` | items → covered days, or a data-quality error | every municipality and hazard assessed for every day, and every municipality id in the reference list and named as the list names it (F41), else "unable to determine" |
| Draft | `draft.py` | items → one short Norwegian and English text per warning | the agent sees each distinct official text once, 15 warnings per call, a shared budget, no tools; or the template |
| Check | `validate.py` | items + draft → accepted, or a list of problems | see rule 3 |
| Render | `pipeline.render`, `render_html` | items + accepted draft → digest | facts line by code; NVE's text unabridged, or withheld if it carries a link to a site other than varsom.no or nve.no, or instruction-like text |
| Gate | `pipeline.approve`, `verify_run` | run folder → approved | hashes match what was checked; the ids in `items.json` are in the reference list and carry its names (F41); a person ran the command |
| Export, app | `app.py`, `app/` | approved runs → feed generation → phone and map view | summaries only from approved runs; pending and unable states shown as such. The app also shows today's warnings as code reads them from NVE (`live.py`), without a summary |

Each run is a folder (`out/run_*/`: `items.json`, `draft.json`, `digest.md`, `digest.html`, `log.json`), so every stage
can be inspected and replayed, and an evaluation is the same pipeline run over fixed inputs.

## The app, in three layers
The app shows what the pipeline approved, and today's warnings as code reads them from NVE, with no summary. It adds no facts about warnings; what it adds about a place (flood areas,
landslides) comes from NVE's map data, bundled or loaded as NVE's own map images. Its code is split by what it may touch:

| Layer | Modules (`app/js/`) | May touch | Tested by |
|---|---|---|---|
| Facts about a place (pure) | `geo.js`, `standpoint.js`, `wet.js`, `places.js`, `landslide.js`, `myplaces.js` (saved places and what is new for them), `weather.js` (MET's danger warnings), `snow.js` (the square a place lies in, and NVE's snow series), `river.js` (stations near a spot, a flow against NVE's sizes), `avalanche.js` (NVE's danger level per day) | numbers and data only: no page, no map, no network | node unit tests; `scripts/check_standpoint.py` against shapely (85 points, 595 checks) |
| Panel | `standui.js` | the page, through one small helper | `tests/js/standui.test.mjs`: the panel run under node with a stand-in for the page and the real bundled data, through every feed state |
| Map | `mapview.js`, `standmap.js` | the map library (MapLibre GL JS, vendored) | `scripts/check_map.py`: a scripted run in headless Chrome at desktop and phone size with every outside service unreachable (`logs/map_check.md`); how it looks, by eye |

`main.js` wires them: it owns the feed, the hash parameters and the list view, and hands the panel a fixed set of
functions. A test (`tests/js/layers.test.mjs`) fails if a module of the first layer starts to use the page, the map or
the network, or if the panel starts to use the map library directly.

Why it is cut this way: every sentence the app says about a place ("inside the area NVE has calculated for a 200-year
flood", "a warning starts on Friday") is decided in the first layer, where it can be tested without a browser and
checked against an independent calculation. Four faults were found exactly there or in the data it reads (F27 to F30).
The map layer only draws what the first layer decided. Its check reads back what the map holds (layers, paint values,
the camera, the pin, what is left after leaving) and at the same time shows that the mode survives without base map,
terrain and building tiles. It is still the part with the weakest evidence: nothing automated judges how the map looks,
animated camera moves are not exercised, and a real phone has not been used (`docs/PHONE_CHECK.md` is the list for that).

Bundled data (`app/data/`): municipality outlines (Kartverket), NVE's flood zones for 20-, 200- and 1000-year floods in
two sets (today's climate, and with a climate surcharge), registered landslides (NVE), place names (Kartverket), the
Mjøsa series. Loaded as images while a layer is on: NVE's landslide and flood susceptibility maps. Online only: the base
map, terrain and 3D building outlines. `app/data/sources.json` lists each source with what is stored and when it was
fetched.

## How it is tested
| Question | Tool | Where |
|---|---|---|
| Does the pipeline give the expected outcome and the right facts? | `evaluate.py`: 62 cases (38 development, 14 stress, 10 held-out), a partly independent oracle (headings are matched to ids with the reference list of municipalities, F41), full runs kept with hashes | `eval/`, `python -m hazard eval` (`--split stress` for the stress cases) |
| Does it survive bad input and failing dependencies? | stress cases, replay through older versions | `logs/stress/ST1`, `ST2`, `scripts/stress_replay.py` |
| What does the checker miss, and what does it wrongly reject? | fault injection into real model text, with a control on unchanged text | `logs/stress/ST3_*`, `scripts/mutate_checker.py` |
| Can a model help with meaning? | advisory judge against a bar fixed in advance; then on real unchanged text for people to review | `logs/stress/ST4_*`, `ST5_*` |
| Does it run without us, on another machine? | tests on Linux and Windows on every push, with the free development and stress evaluations (the step fails unless every outcome is as expected and the counts that should be 0 are 0, F39); a scheduled live run with two daily slots, both on `main` since 2 Dec 2026 (8 scheduled runs so far, one a day, on the code of 24 Nov, F38) | `.github/workflows/`, `logs/live/` |
| Does the app say the right thing about a place? | geometry against shapely; the panel under node with the real data; timing of the panel's own work | `scripts/check_standpoint.py`, `tests/js/`, `scripts/time_panel.mjs` |

## What can be swapped
- **The model:** Haiku 5.5 is named in `config.CLAUDE_MODEL` and always passed to the command-line tool, so the tool's
  own default never decides (F36); `HAZARD_CLAUDE_MODEL` names another one. Nothing else changes, because the model
  only writes text that is screened.
- **The drafting backend:** `--backend template` (the default of `run`, `demo`, `eval` and `app run`) is a complete, free pipeline; it is also the fallback.
  The AI backend (`--backend claude`) is kept for reproducing the evaluation; since 2 Dec 2026 the authors no longer use it for
  new digests (abandonment criterion, F40). The code still allows it: the stop is a rule, not enforced by code.
- **The source:** a new hazard or county needs a normaliser and a completeness rule (which places and days must be
  present); rules 1 to 5 do not change.

## Repository map
| Path | What it is |
|---|---|
| `src/hazard/` | the pipeline (stages above), the evaluation harness, the app export, the advisory judge |
| `context/` | what the model is given: the summary contract and the judge prompts |
| `app/`, `kiosk/` | the phone and map view; the demonstration site (`python scripts/kiosk.py`) |
| `data/` | reference data, fixtures and archived NVE windows used as cases |
| `eval/` | cases, labelled sentences, results with manifests, protocols for rating, reader test and preference test (with the preference test's scored counts per respondent; its answer key and answers are kept by the authors) |
| `logs/` | failure log, stress tests (ST1 to ST5), live runs, meeting reports, prompt log |
| `scripts/` | builders for cases and data (`make_*`, `fetch_*`), benchmarks (`mutate_checker`, `judge_*`, `stress_replay`), evidence checks (`recheck_attempts`, `check_standpoint`), operations (`live_run`, `collect_live_runs`, `kiosk`) |
| `tests/` | unit and integration tests; `tests/js/` for the app's geometry |
| `report/material/` | tables, figures and numbers generated from the result files (`scripts/make_paper_material.py`) |
| `report/main.tex`, `report/sections/`, `report/floats/` | the white paper's sources; `report/main.pdf` is built with `scripts/build_paper.py` |
| `report/appendix/` | appendix files written from the logs by `scripts/make_paper_appendix.py`. The paper includes the prompt log, the evaluation log, the meeting reports and the index of the failure log. The copies of the context files (`D_context_files.tex`) and the full tables and figures (`E_tables_figures.tex`) are generated too and are not part of the paper |
| `report/appendix_written/` | the paper's appendices written by hand |
| `report/compulsory2/` | the Compulsory 2 report |
| `scripts/figures_to_pdf.py` | turns the SVG figures of `report/material/figures/` into PDF for the paper (needs PyMuPDF) |

## What the page may ask its own server
The page is static, but four things cannot be read by a page directly (NVE's services do not allow it, or need a key),
so the server the page came from answers a few read-only lookups, all in `src/hazard/api.py` and served by both servers
under `api/`:

| Lookup | Module | Asks | Refuses |
|---|---|---|---|
| `live` | `live.py` | NVE's warnings for today, through the pipeline's fetch, normalise and guard | any parameter |
| `snow` | `snow.py` | NVE's snow model for one 1 km square | anything but the centre of a square in a box around Innlandet |
| `avalanche` | `avalanche.py` | NVE's avalanche warning for the region of a square | the same |
| `river` | `river.py` | the latest flow at one gauging station | any station not in the bundled list |

Each lookup checks its input before it asks, asks one fixed source, keeps its answers for minutes, has a brake on how
often it asks, and answers "unavailable" for anything that does not add up. None of them writes a file, approves
anything or calls a model, and `live` does not touch the kill switch. On plain file hosting the page finds no lookups
(`api/ping`) and shows only what is exported and bundled.
