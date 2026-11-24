# Innlandet Hazard Digest: exam version

KIUA-2003 (University of Inland Norway, autumn 2026) · Christian Lysenstøen and Sindre Gotaas

Official NVE flood and landslide warnings for the 46 municipalities of Innlandet, turned into a short
Norwegian + English digest and shown in a map view for desktop and phone. An AI agent writes the plain-language explanation,
code checks it against the source data, and a person approves it before anything reaches the phone.
Public data only, no personal data. **Not an official warning service:** always check [varsom.no](https://www.varsom.no).

<img src="docs/img/desktop_gran.png" width="100%" alt="Desktop view: warning list, map of Gran municipality in orange, details panel with yellow, orange, yellow day chips and the summary">

<table>
<tr>
<td align="center"><img src="docs/img/phone_notification.png" width="230" alt="Lock screen with a pretend notification: archived, 92 warnings, highest level red"><br><sub>Pretend notification, built only from the warning data</sub></td>
<td align="center"><img src="docs/img/phone_map_gran.png" width="230" alt="Phone view: Gran flood warning with yellow, orange, yellow day chips under the map"><br><sub>Level per day and map (Gran, real, Oct 2025)</sub></td>
<td align="center"><img src="docs/img/phone_unable.png" width="230" alt="Grey dashed box: unable to determine, this is not an all-clear"><br><sub>A broken feed is "unable to determine", never "all clear"</sub></td>
</tr>
</table>

<sub>Screenshots from a local test build with archived and synthetic data.</sub>

## Design in five rules
1. **Facts never pass through the model.** Days, levels, municipality and hazard are rendered by code.
2. **Unknown is an outcome of its own.** Broken or incomplete input gives "unable to determine", never an all-clear.
3. **What the model writes is screened, and the screen is itself measured,** by injecting faults into real model text.
4. **The agent can only write, within a budget, and the system can stop itself.**
5. **A person decides.** Nothing reaches the app without approval, and what was approved is what is shown.

Where each rule lives in the code, how it broke and the evidence for it: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

## Research question
*How effectively can a staged AI workflow produce understandable Norwegian–English hazard digests while preserving
source facts and detecting incomplete warning data?* The deterministic template is the baseline the AI has to beat.
The project measures three things separately: are the facts right, is incomplete data caught, and is the text better
for a reader.

## How it works
<img src="docs/img/pipeline.svg" alt="Pipeline: NVE Varsom, fetch, normalize with data-quality guard, draft by AI agent or template, validate by code, human gate, phone app. Bad data goes to unable to determine; an AI that fails twice falls back to the template." width="100%">

| Stage | What it does | Where |
|---|---|---|
| 1 Fetch | NVE Varsom API (3 days), or a saved real archive window | `src/hazard/fetch.py` |
| 2 Normalize | Innlandet (county 34), level ≥ 2; every expected municipality must have a level for every day, otherwise **unable to determine** | `normalize.py`, `pipeline.check_data_quality` |
| 3 Draft | AI agent through the Claude Code CLI with **no tools**, budget cap, JSON schema; or the template | `draft.py`, `context/` |
| 4 Validate | Exact ids, hazards and levels; nothing missing; no colour, date or level in the summary; no invented numbers, links or advice; injection scan; final output gate | `validate.py` |
| 5 Human gate | `approve` refuses failed runs and any file changed after validation (SHA-256) | `pipeline.approve` |
| Phone | Shows only approved text; a waiting run shows "waiting for approval" and no text | `app/`, `src/hazard/app.py` |

### Who writes what
<img src="docs/img/contract.svg" alt="Facts line written by code with one level per day; summary written by the AI with no colours or dates; checker examples" width="100%">

Days and levels are rendered by code in a fixed facts line. The AI explains the situation and the official advice
and may not state any colour, date, weekday or level. Before this change the checker had to work out which colour a
free sentence gave to which day, and it could not do that reliably (finding F15).

## What changed since Compulsory 2
Compulsory 2 is frozen in the public repo at tag
[`compulsory-2`](https://github.com/Chrislysen/innlandet-hazard-digest/tree/compulsory-2). Since then:

- **Evaluation harness** (`python -m hazard eval`): 62 cases: 38 for development (real archived NVE windows
  2018–2025, real windows with a fault added on purpose, fixtures), 14 stress cases written after the repairs
  ([stress tests](logs/stress/ST1_input_perturbation.md)) and 10 kept back as a held-out set (one held-out window was
  later used by stress cases; this is recorded in the case file). An **independent oracle** reads the raw NVE data
  without the pipeline's own code. A separate set of labelled sentences tests the checker. Every evaluation keeps the
  complete run of every case (`cases.zip`) with SHA-256 hashes (`python -m hazard eval-verify <dir>`).
- **Unable to determine:** missing days, municipalities or files and truncated or malformed payloads give a visibly
  different notice instead of a digest or an all-clear.
- **Findings and repairs** (details in [`logs/failures.md`](logs/failures.md)):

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

- **Phone and map view:** see below.

## Results so far
Development set, template backend, commit `1fe4726`
([`eval/results/20261123_201420_template_dev`](eval/results/20261123_201420_template_dev/summary.md)):

| Measure | Result |
|---|---|
| Outcome as expected | 38/38 |
| False all-clear (should be 0) | 0/36 |
| Incomplete or invalid input reported as "unable to determine" | 7/7 |
| Wrong, missing, extra, duplicate or mislabelled facts shown in digest.md and digest.html (should be 0) | 0/2023 each |
| Valid input wrongly rejected | 0/31 |
| Approved or published after the run (observed) | 0/38 |
| Checker: bad sentence accepted | 0/45 |
| Checker: good sentence rejected | 0/21 |
| Labels checked by a second person | 0/38 cases, 0/66 sentences |

The checker sentences are development sentences, and many were written after the failure they test (F22, F23, F25).
A perfect score on them says little, which the next test showed.

**The checker attacked by code** ([before](logs/stress/ST3_checker_mutation.md),
[after repair](logs/stress/ST3_after_repair.md), `python scripts/mutate_checker.py`): 119,134 faults injected into
6,099 real AI texts that the checker had accepted.

| Injected faults | Accepted before repair | After repair |
|---|---|---|
| Mechanical, 17 families (swapped municipality, added date, weekday, colour, level, number, link, reassurance, "danger over", instructions, markup, wrong language, disguised spellings) | 31,931 of 96,602 | 0 of 96,602 |
| The same families in new forms written after the repair and never tuned on | 51,156 of 82,361 | 34,902 of 82,361 |
| Meaning-level (advice negated, severity flipped, advice deleted, invented consequence) | 22,532 of 22,532 | 22,532 of 22,532 |
| Real AI texts newly rejected by the repaired checker (over-rejection control) | | 0 of 6,099 |

So the repair holds on the faults it was written for, carries over only in part to forms nobody had tried
(well for municipality names, markup and dates; hardly for reassurance and "danger over" wording), and does nothing
for meaning. Rules are a screen, not a judge: that is the measured reason a person approves every digest (F25).

**An advisory AI judge for meaning** ([protocol](logs/stress/ST4_protocol.md), [first prompt](logs/stress/ST4_meaning_judge.md),
[second prompt](logs/stress/ST4_meaning_judge_v2.md); Haiku, $0.21 in total): a second, tool-less model call compares each
summary with NVE's text and flags unsupported sentences for the person who approves. It never approves or rejects.

| 260 texts, the judge not told which is which | Rule checker | Judge, first prompt | Judge, second prompt |
|---|---|---|---|
| Advice negated | 0/30 | 30/30 | 30/30 |
| Severity word flipped | 0/30 | 28/30 | 29/30 |
| Advice sentence deleted | 0/30 | 23/30 | 13/30 |
| Invented consequence added | 0/30 | 30/30 | 30/30 |
| Reassurance / "danger over" in new wording | 0/40 | 40/40 | 40/40 |
| Unchanged real AI texts flagged (should be few) | 0/100 | 37/100 | 2/100 |
| Same verdict when judged twice | | 32/40 | 38/40 |

The first prompt flagged correct text for naming its own municipality (our prompt never said the municipality is a
fact from NVE's data; F26). One added rule fixed that, and made the judge miss more deleted advice. Under the bar we
set in advance (at least half of each meaning-level family and at most 10 of 100 unchanged texts) neither prompt
passes. It stays advisory and off by default; the two texts the second prompt still flags are for a person to review.

**The judge on real, unchanged AI text** ([protocol](logs/stress/ST5_protocol.md),
[results](logs/stress/ST5_real_text_sweep.md), $0.15): 500 real summaries that the rule checker accepts and that were
in neither judge test, with 20 hidden injected faults as a check that the judge was working (20 of 20 flagged). The
judge flagged 26 of the 500 (17 Norwegian, 9 English), mostly as a changed degree of certainty or a condition attached
to the wrong thing ("will rise" written as "may rise"; a snow-depth condition NVE gives for slush flows applied to all
slopes). Whether these are real slips is for people to decide:
[`logs/stress/ST5/review_sheet.csv`](logs/stress/ST5/review_sheet.csv) has every flagged text with NVE's source and
empty reviewer columns (**0 of 26 reviewed so far**; score with `python scripts/judge_sweep.py --score`). Unflagged
does not mean correct: this judge missed 17 of 30 deleted-advice faults in the test above.

**AI backend** (Haiku, all 38 development cases, full per-case evidence kept):

| Measure | First run, before F22 repair | Second run, after F22 repair |
|---|---|---|
| Result folder | [`20261028_211729_claude_dev`](eval/results/20261028_211729_claude_dev/summary.md) | [`20261028_222423_claude_dev`](eval/results/20261028_222423_claude_dev/summary.md) |
| Outcome as expected | 38/38 | 38/38 |
| Wrong facts shown (md and html) | 0/2023 | 0/2023 |
| Agent draft used (of digest cases) | 17/29 | 23/29 |
| Draft accepted on the first attempt | 7/29 | 16/29 |
| Fell back to the template | 12/29 | 6/29 |
| Cost (measured) | $0.51 | $0.50 |

Re-checking the drafts the agent already wrote against the current checker (free, `scripts/recheck_attempts.py`)
gives an acceptable agent draft in 27/28 and 26/29 cases. That is a re-check of stored text, not a new run. An earlier
Sonnet test on two large windows ($0.12) confirmed the budget cause of F16. The checker rows printed in the second
run's own summary are wrong because of F24; see [`logs/failures.md`](logs/failures.md).

**Not done yet:** the AI-versus-template usefulness comparison. Facts are equally correct with both; whether the
agent's text is more useful is judged by people with a blind rating sheet (`scripts/make_comparison_sheet.py`,
protocol in [`eval/compare/PROTOCOL.md`](eval/compare/PROTOCOL.md), to be agreed before rating) and a small reader
test ([`eval/reader_test/`](eval/reader_test/PROTOCOL.md)).

## Phone and map view
<table>
<tr>
<td align="center"><img src="docs/img/phone_list.png" width="230" alt="List of 92 warnings during storm Hans with search and filters"><br><sub>Storm Hans, Aug 2023: 92 warnings</sub></td>
<td align="center"><img src="docs/img/phone_map_hamar.png" width="230" alt="Hamar flood warning with the municipality map and NVE flood zones along Lake Mjøsa"><br><sub>Hamar: outline in the warning's colour, NVE flood zones in blue</sub></td>
<td align="center"><img src="docs/img/gauge_hans.png" width="300" alt="Lake Mjøsa gauge for the Hamar warning of 10 August 2023: daily mean 124.63 m on the selected day, highest daily mean 125.35 m on 13 August, latest saved observation 123.15 m, with NVE's statistical flood levels"><br><sub>Mjøsa on the selected day (10 Aug 2023), the highest daily mean in 1 Aug–15 Sep 2023 and the latest saved value</sub></td>
</tr>
</table>

On a desktop the app is a briefing: warning list, large map and a details panel; on a phone the map shares the screen
with the summary. The map starts in 2D; 3D is optional, at a modest tilt and natural terrain height. If the map or its
tiles fail, the warning facts, summary and links stay usable. The lock-screen notification is a demo mode
(`#notify=1`). Not yet measured: performance on a real phone, 200 % text zoom and widths below 500 px.

### Stand here, and landslides
<img src="docs/img/stand_hamar.png" width="100%" alt="Stand here at street level on the Hamar waterfront: buildings in 3D, NVE's calculated 200-year flood area as water, the buildings that touch it in dark blue, a bar to choose the flood size with the sentence 'Where you stand is inside the area NVE has calculated to be under water in a 200-year flood', the warning for the municipality on the left and a compass of the warnings around on the right">

**Stand here** is the first screen of the app. It asks "Where are you?" and answers one question for any place in
Innlandet: what is known about this exact spot? Search a place (1,306 place names, searched in the browser), tap the
map, or use your position. A short answer comes first, one line each: the warning (also one that starts on a later day),
the flood sentence, and landslides nearby. Then:
- **The warning** for the municipality, per day, with the approved summary and a button to the full warning.
- **"What does this mean?"** on each warning opens NVE's own text for that day under four plain headings: what the level
  means, what can happen, what you should do, and the situation. It is NVE's text, unchanged; the app and the model write
  none of it. **"Show the area the warning covers"** pulls the map back to the whole municipality in the warning colour,
  with NVE's landslide layers for a landslide warning.
- **Flood zones:** choose a flood size (20-, 200- or 1000-year; each with its chance per year). NVE's calculated areas are
  drawn as bands between the buildings: darkest where a 20-year flood reaches, lighter where only a larger flood does.
  Buildings take the shade of the band they stand in, and one sentence says whether the spot is inside, how far the
  nearest edge is, and which bigger flood's area covers it ("The area for a 200-year flood covers the spot"). The bands
  are blues on purpose: yellow, orange and red mean NVE's warning levels here, and a green zone would read as "safe". Where NVE has two calculations, today's climate and one with a
  climate surcharge, the one that covers the spot is shown and the other is one press away.
- **Landslides:** registered slides within 1 and 5 km (1,696 in Innlandet of the kinds the warning covers) and NVE's
  map of where slides can occur.
- **Around you:** a compass of the municipalities with a warning; press one to move there and read its warning.

| | | |
|---|---|---|
| <img src="docs/img/stand_otta.png" alt="Stand here in Otta: NVE's 200-year flood area with a climate surcharge covers most of the town centre; the sentence says the spot is outside it and that the nearest edge is 10 m to the west"> | <img src="docs/img/phone_stand.png" width="230" alt="Stand here on a phone: two rows of buttons for flood size and view on the map, the pin, and the sentence about the spot as the first line of the sheet"> | <img src="docs/img/landslide_layers.jpg" alt="A landslide warning for Sør-Aurdal with NVE's landslide susceptibility map in brown and registered landslide events as purple dots"> |
| Otta: only NVE's calculation with a climate surcharge covers the town (finding F27). | On a phone the sentence about the spot is the first line of the sheet. | A landslide warning opens with NVE's two landslide layers. |

Rules this mode keeps:
- **Nothing is simulated.** The water is NVE's calculated area for the chosen flood size and the smaller sizes (a larger
  flood covers at least what a smaller one covers, and NVE's layers are not always drawn that way, F30), not a forecast
  for the warning and not a depth. A warning colour always covers a whole municipality and is never drawn as a smaller zone.
- **"Outside" is never "safe".** NVE has calculated zones for selected stretches only, and the app holds six of NVE's
  ten zone layers (F27). Where NVE has calculated nothing near the spot, the app says so and shows NVE's coarse
  nationwide flood susceptibility map instead. A place without registered slides is not called safe.
- **A marked building touches the area on the map.** That is two map layers lying on top of each other (NVE's area,
  building outlines from OpenStreetMap), not a statement about damage.
- **With a broken or unapproved feed** the card says "unable to determine", never "no warning".
- **Every situation in this prototype is an example.** The line under the answer names it (real archived warnings, or
  synthetic test data), "Change situation" switches it, and "See the phone alert for this place" shows the alert a
  phone would get, marked as archived or synthetic. "Show a synthetic test warning" does it in one press: it loads the
  synthetic situation (a warning that starts on the second day and rises on the third), puts the pin where it applies and
  shows the phone alert.
- **Privacy:** the position and the search stay in the browser. The map services (Kartverket, NVE, OpenFreeMap) see
  which part of the map is loaded, as with any web map.

How it was checked: municipality, inside or outside an area, and distance agree with an independent shapely
calculation for 85 points and 595 checks, covering both sets of zones
([`logs/standpoint_check.md`](logs/standpoint_check.md)); the building test agrees with the plain point-in-polygon test
on NVE's stored zones (`tests/js/wet.test.mjs`); the panel itself is run without a browser against the bundled data, through
every feed state (`tests/js/standui.test.mjs`). Three faults found while making it general are in the failure log:
missing NVE layers at Otta (F27), landslides missing in the west (F28), a 3D view that broke on high ground (F29) and a
verdict that ignored the smaller floods' areas (F30). The panel's own work is timed with `scripts/time_panel.mjs`.
The map side has a scripted check in a real browser, `python scripts/check_map.py`: headless Chrome at desktop and phone
size, with every outside service made unreachable, 27 and 32 checks (`logs/map_check.md`); it also runs on GitHub.
The ordinary map uses the same two sets of NVE zones as "Stand here" and opens on the one NVE has for the municipality.
Not yet done: a test on a real phone ([`docs/PHONE_CHECK.md`](docs/PHONE_CHECK.md) is the list, with
`python scripts/kiosk.py --lan` to open the app from a phone), and nothing automated judges how the map looks.

What the map may show, and what it may not:
- **Warning colours come only from the warning itself.** Tap a day and the municipality takes that day's colour.
- **Flood zones** (NVE, 20-, 200- and 1000-year) are labelled by return period, in blue, with a note that they are
  modelled areas and not a forecast. Warning levels are set from river flow per area, so a yellow or orange warning
  does not correspond to a flood zone. A zone is stored for a municipality only if its geometry intersects the
  municipality polygon (tested with shapely at build time; zones are stored whole, not clipped).
  `app/data/floodzones/index.json` records per municipality and return period whether zones are *available*,
  *verified-empty* (NVE answered, none intersect) or *unavailable* (the request failed), with the retrieval time.
  "Verified-empty" means no zone in this dataset and area, not that NVE has never mapped the place.
- **Mjøsa at Hamar** (HydAPI station 2.101.0, converted NN1954 → NN2000 with +0.21 m) is shown against NVE's statistical
  flood levels (NVE report 3/2025): the daily mean on the warning's own days when NVE has them, the 13 Aug 2023 peak and
  the latest measurement saved when the data was fetched (not a live value; `mjosa.json` records the observation and
  retrieval times and how many requested days have a value), labelled as a comparison and not the warning.

```powershell
$env:PYTHONPATH = "src"
python -m hazard app run              # demo scenarios (real archived windows + fixtures) up to the human gate
python -m hazard approve out/run_...  # a person approves each digest after reading it
python -m hazard app export           # app/feed/ (git-ignored): approved text, waiting status, or unable to determine
python -m hazard app serve            # http://127.0.0.1:8000   (--lan: open it on a phone on the same network)
```
Deep links for the demo: `#s=gran-2025-10-03&w=3446-flood&lang=en`, `#s=hans-2023-08-07&notify=1`.
Base map and terrain load online; offline the app still shows the outline and flood zones from `app/data/`
(made by `scripts/fetch_map_data.py`; needs `pip install -r requirements-build.txt`, build time only).

## Demonstration site
One local server shows the whole project in one look (`python scripts/kiosk.py`, then http://127.0.0.1:8765/stage).
It uses stored runs and the template backend only: no model call, no network needed except map tiles, no cost.

<img src="docs/img/stage.png" width="100%" alt="Stage: the phone app in a phone frame next to what each pipeline stage did with the data, with four scenario buttons">

| | |
|---|---|
| <img src="docs/img/glass.png" alt="Behind the glass: the checker's verdict on a stored agent draft, one entry rejected with the recorded problem text"> | <img src="docs/img/kiosk.png" alt="Break it: the same fault run through the last version that got it wrong and through today's code"> |
| **Behind the glass** (`/glass`): one real warning window through the pipeline, replayed from the stored AI run: draft, the checker's recorded verdict, the repair, the human gate. A second story shows a case where the checker was wrong (F22). | **Break it** (`/`): pick a fault; it runs through the last version that got it wrong and through today's code. |
| <img src="docs/img/replay.png" alt="Storm Hans replay: 7 August 2023, warning counts, Mjøsa level and today's pipeline"> | <img src="docs/img/phone_source.png" width="300" alt="Phone: NVE's official advice with the sentences closest to the tapped summary sentence highlighted"> |
| **Storm Hans replay** (`/replay`): the archived August 2023 windows through today's code, with the Mjøsa gauge. | **Show source** (app): tap a summary sentence and the closest NVE sentences are highlighted. It is a word-overlap match, labelled as such, not a check of meaning. |

The stage feed is template text approved inside a temporary sandbox and labelled as a demo; the real `out/` is never
touched. Details and take URLs for recording: [`docs/DEMO.md`](docs/DEMO.md).

## Run it
Python 3.11+, standard library only. Optional: [Claude Code CLI](https://claude.com/claude-code) for `--backend claude`.
```powershell
$env:PYTHONPATH = "src"
python -m hazard run --source-dir data/fixtures/synthetic_orange   # offline, free
python -m hazard run                                               # live NVE data
python -m hazard run --backend claude --source-dir data/fixtures/synthetic_injection
python -m hazard approve out/run_YYYYMMDD_HHMMSS_xxxxxx            # human gate
python -m hazard demo                                              # every stage on one page (out/demo.html)

python -m hazard eval                           # development set, template, free
python -m hazard eval --backend claude --max-total-usd 2
python -m hazard eval --split heldout           # held-out set: final evaluation only
python -m unittest discover -s tests -v         # 335 tests (2 skipped: the live test and the browser check)
node --test tests/js/*.test.mjs                 # 68 tests of the app's logic (geometry, panel, layers)
```
Each run writes `out/run_*/` with `items.json`, `draft.json`, `digest.md`, `digest.html` and `log.json` (attempts,
checker problems, measured and assumed cost, fallback). Optional settings in the git-ignored `.env` (see
`.env.example`): `ANTHROPIC_API_KEY` bills the AI backend to an API account instead of the Claude login;
`HAZARD_CLAUDE_MODEL` picks the model; `NVE_HYDAPI_KEY` is only needed by `scripts/fetch_map_data.py`.

## Safe operation
- **No tools for the agent:** `--tools "" --strict-mcp-config --setting-sources ""`; only the harness reads files and
  the network. Warning text is passed as untrusted data, and official text containing links or instructions is
  withheld (`approve --allow-flagged` is then required).
- **Cost:** one $0.60 cap per run (`config.MAX_BUDGET_USD`) shared by at most two attempts; a total cap per evaluation (`--max-total-usd`).
  A failed call without a cost report counts as the whole remainder spent.
- **Human gate and hashes:** nothing is published or exported to the phone without `approve`, and nothing that changed
  after validation.
- **Kill switch:** a `KILL` file stops all runs; it is set automatically after 3 failed runs in a row
  (`python -m hazard status`).
- **Automation:** `tests.yml` runs the tests and the free development evaluation on Linux and Windows for every push.
  `live.yml` is scheduled to run the pipeline twice a day (05:17 and 14:23 UTC) against live NVE data with the template backend, up to the human
  gate; nothing is approved or published by it. It keeps the KILL file and the failure streak between days in the
  Actions cache, and uploads the run folder and a record (`scripts/live_run.py`) for 90 days. A person resets the kill
  switch by dispatching `live.yml` with `reset_kill`; evidence is collected with `scripts/collect_live_runs.py`
  into `logs/live/`.
- **Secrets:** none in the repository; `.env` is git-ignored.

## Data sources and credits
| Data | Source | Credit / licence |
|---|---|---|
| Warnings | NVE Varsom API | "Varsler fra Flomvarslingen i Norge og www.varsom.no" / "Varsler fra Jordskredvarslingen i Norge og www.varsom.no"; NLOD |
| Flood zones | NVE Flomsoner2 map service | Kilde: NVE; NLOD |
| Lake level | NVE HydAPI, station 2.101.0 | Kilde: NVE; NLOD |
| Landslide susceptibility (jord- og flomskred) | NVE JordFlomskredAktsomhet map service, shown as NVE's map image (online, not stored) | Kilde: NVE |
| Registered landslide events | NVE Skredhendelser map service (`scripts/fetch_landslide_data.py`) | Kilde: NVE |
| Flood levels for Mjøsa | NVE report 3/2025, Table 1-1 | NVE |
| Municipality outlines, base map | Kartverket | © Kartverket (base map tiles loaded online, not bundled) |
| Terrain | Terrarium elevation tiles (AWS Open Data) | Tilezen Joerd; includes data from Kartverket |
| Map library | MapLibre GL JS 4.7.1 (`app/vendor/`) | BSD-3-Clause |

The complete official Norwegian text is shown unabridged (only whitespace is normalised); the English text is an unofficial summary and labelled so.
No NVE or Kartverket endorsement is implied. The licence terms for the map layers come from an external review and
still have to be checked against the providers' own pages before the final release.

## Limits and what is next
- Not yet measured: whether the AI text is more useful than the template. The blind rating protocol is fixed
  ([`eval/compare/PROTOCOL.md`](eval/compare/PROTOCOL.md)); no ratings yet. The reader test has no participants yet.
- The held-out set (cases and sentences) has not been run; it is run once, at the end. One held-out window was used by
  stress cases, and the held-out sentences were seen during the F25 repair (both recorded), so it is a weaker unseen
  measure than planned.
- Expected outcomes and sentence labels were written by the team and still need a second review: 0 of 38 cases and
  0 of 66 sentences so far ([`eval/REVIEW.md`](eval/REVIEW.md), recorded with `scripts/record_review.py`).
- The checker is a lexical screen. It catches the injected faults it was repaired for, about 6 in 10 of new forms, and
  none of the meaning-level faults (F25); the human gate is the safeguard.
- Not tested on a real phone; the 3D view was checked in headless Chrome only. Licence terms for the map layers still
  have to be checked against the providers' own pages.
- Meeting reports: 1 of at least 8 so far (`logs/meetings/`). White paper and tag `exam` by 3 Dec.

## Layout
`src/hazard/` pipeline · `app/` phone and map view · `context/` agent instructions · `data/` reference, fixtures and real
archive windows · `eval/` cases and results · `tests/` · `logs/` failures, successes, prompts, meetings, stress evidence ·
`docs/img/` figures · `EXAM_PLAN.md` plan and verified sources
