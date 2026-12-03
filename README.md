# Innlandet Hazard Digest: exam version

KIUA-2003 (University of Inland Norway, autumn 2026) · Christian Lysenstøen and Sindre Gotaas

**Reading the white paper next to this repository:** nine of the commit ids it cites have another id here, and links to workflow runs do not open here. See [Commit ids and run links in this public repository](#commit-ids-and-run-links-in-this-public-repository).

Official NVE flood and landslide warnings for the 46 municipalities of Innlandet, turned into a short
Norwegian + English digest and shown in a map view for desktop and phone. An AI agent writes the plain-language explanation,
code checks it against the source data, and a person approves it before anything reaches the phone.
Since 2 Dec 2026 the authors no longer use AI-written summaries for new digests (see "Safe operation", abandonment criterion).
Public data only, and the service stores no personal data (places a person saves stay in their own browser). **Not an official warning service:** always check [varsom.no](https://www.varsom.no).

<img src="docs/img/desktop_gran.png" width="100%" alt="Desktop view: warning list, map of Gran municipality in orange, details panel with yellow, orange, yellow day chips and the summary">

<table>
<tr>
<td align="center"><img src="docs/img/phone_notification.png" width="230" alt="Lock screen with a pretend notification: archived, 92 warnings, highest level red"><br><sub>Pretend notification, built only from the warning data</sub></td>
<td align="center"><img src="docs/img/phone_map_gran.png" width="230" alt="Phone view: Gran flood warning with yellow, orange, yellow day chips under the map"><br><sub>Level per day and map (Gran, real, Oct 2025)</sub></td>
<td align="center"><img src="docs/img/phone_unable.png" width="230" alt="Grey dashed box: unable to determine, this is not an all-clear"><br><sub>A broken feed is "unable to determine", never "all clear"</sub></td>
</tr>
</table>

<sub>Screenshots from a local test build with archived and synthetic data.</sub>

## Commit ids and run links in this public repository

This is the public copy, made on 3 Dec 2026, of the authors' private working repository, which is kept as the original
record. Only the branch `main` is published.

**Files left out.** Five files of the working repository are in no commit here: three files of the authors' working
notes, which lay in `report/material/` from 23 Nov to 2 Dec 2026, and the answer key and the respondents' answers of the
preference test (`KEY.json` and `responses.csv` in `eval/preference/20261028_222423_claude_dev/`). Every commit has the
same author, dates, message and other files as in the working repository. The commit that adds this section was made
for the public copy.

**Commit ids.** A commit's id is computed from its content and from the commits before it. The 80 commits made before
the first of those files was added on 23 Nov 2026 therefore have the same id here, and the 50 commits from then on have
another one. The white paper ([`report/main.pdf`](report/main.pdf)), the logs, the documents and the stored results name
commits by their id in the working repository. An id that `git show` does not find here is in the tables below.

The white paper cites 21 commits. Twelve have the same id here: `60589be`, `44a6ec8`, `13607c5`, `983e5c1`, `671dbcc`, `8bca251`, `c1d0458`, `4853fb5`, `27c5c35`, `ba19928`, `60926db`, `6fa1489`. The other nine:

| Id in the paper, the logs and the stored results | Id in this repository | Date | First line of the commit message |
|---|---|---|---|
| `cc52778` | `7ab608e` | 24 Nov 2026 | Live log: first run of live.yml on main (started by hand, live NVE data, all clear … |
| `07da806` | `c37b647` | 24 Nov 2026 | Stand here at street level: 3D buildings, NVE's calculated flood area for a chosen … |
| `a1f0a0c` | `3a88561` | 24 Nov 2026 | Snow depth for a place: NVE's model for the square kilometre, today and the days ahead … |
| `bb367cb` | `a8d7c14` | 25 Nov 2026 | Smoother street view: no ground read-back for event positions nothing reads, smoothed … |
| `b615d6a` | `57c9938` | 2 Dec 2026 | Documents brought up to date before release: scheduled live runs, plan status, counts … |
| `b0b402b` | `3c819a2` | 2 Dec 2026 | Held-out set run once (template backend); meeting reports 02 to 06; runs from the … |
| `2e10a0b` | `a60e5a2` | 2 Dec 2026 | Held-out set with the AI backend; the model is named in the code (F36); meeting reports … |
| `69fc1aa` | `e53d713` | 2 Dec 2026 | Stored evaluation folders verify in a fresh clone (F37) |
| `8978238` | `b3c6af3` | 2 Dec 2026 | White paper for the exam, with its generators and appendices; documents corrected … |

<details>
<summary>All 50 commits that have another id here</summary>

| Id in the paper, the logs and the stored results | Id in this repository | Date | First line of the commit message |
|---|---|---|---|
| `216b354` | `22cd79b` | 23 Nov 2026 | Material for the white paper: tables, figures and numbers generated from the result … |
| `94e3692` | `f93cb4e` | 23 Nov 2026 | ST4: results of the advisory meaning judge, first version (151 of 160 injected faults … |
| `4f8c42f` | `0dcd82c` | 23 Nov 2026 | ST4: protocol amendment and second judge prompt (the pair's municipality and hazard are … |
| `bf54188` | `a0c7fdc` | 23 Nov 2026 | ST4: second judge prompt on the same sample (unchanged texts flagged 37 to 2 of 100 … |
| `74cc396` | `d149286` | 23 Nov 2026 | Test: say what differed when the real out/ check fails |
| `c3f6f89` | `e589b06` | 23 Nov 2026 | Research notes: related work for the checker benchmark and the judge, with what was … |
| `8b7bb40` | `e718cae` | 23 Nov 2026 | ST5: protocol and sample for a judge sweep over 500 unchanged real AI texts with 20 … |
| `e4f5678` | `4d7354b` | 23 Nov 2026 | ST5: judge sweep over 500 unchanged real AI texts (26 flagged, 20 of 20 spike-ins … |
| `19984d1` | `64d5002` | 23 Nov 2026 | Architecture page: five design rules, where each is enforced, how each broke, the … |
| `bdfbb4c` | `43305f8` | 23 Nov 2026 | Correct the spelling of the author's surname |
| `526a878` | `a9da30d` | 24 Nov 2026 | Check text files out with LF on every platform, so regenerated reports compare byte for … |
| `cc52778` | `7ab608e` | 24 Nov 2026 | Live log: first run of live.yml on main (started by hand, live NVE data, all clear … |
| `e9e1639` | `88b0797` | 24 Nov 2026 | Map data: NVE flood zones with climate surcharge (layers 20 to 22) for all … |
| `07da806` | `c37b647` | 24 Nov 2026 | Stand here at street level: 3D buildings, NVE's calculated flood area for a chosen … |
| `7672755` | `e0c4965` | 24 Nov 2026 | Stand here is the first screen: "Where are you?", a short answer for the place (warning … |
| `8457b2f` | `adb6e5b` | 24 Nov 2026 | Stand here: "What does this mean?" from NVE's own text for the day (level … |
| `e5c3a71` | `7b15cc4` | 24 Nov 2026 | Stand here: less work per click and per map move; the first screen says what the app is … |
| `d3bba22` | `95e60d3` | 24 Nov 2026 | Stand here: the flood verdict counts the smaller floods' areas too (F30); one water … |
| `e10886b` | `b6379f6` | 24 Nov 2026 | Stand here: flood sizes as graded zones (20-, 200-, 1000-year bands, buildings in the … |
| `c242cbf` | `2a2d011` | 24 Nov 2026 | Architecture page: the app in three layers (facts about a place, panel, map), what each … |
| `302d11b` | `3c19eb9` | 24 Nov 2026 | Screenshots of Stand here as it is now (zones, the short answer, phone); test counts in … |
| `e972e51` | `5f5ccd1` | 24 Nov 2026 | Close four gaps: a scripted browser check of the map (desktop and phone size, offline) … |
| `2fe8bb0` | `591faef` | 24 Nov 2026 | Map check: a smaller desktop window and more time, for software rendering on GitHub's … |
| `5e65bbe` | `a65c352` | 24 Nov 2026 | README as a front page (151 lines, was 360); results, the app and the changes since … |
| `fc2094b` | `c058b69` | 24 Nov 2026 | F32: the stand map reads its frame's size before every move; the cause written under … |
| `7b85afd` | `97242b2` | 24 Nov 2026 | My places: saved spots with NVE's level, what is new since last time, and the … |
| `a1f0a0c` | `3a88561` | 24 Nov 2026 | Snow depth for a place: NVE's model for the square kilometre, today and the days ahead … |
| `d525056` | `eedccd0` | 24 Nov 2026 | Today's warnings straight from NVE, the river now, an own snow limit, avalanche level … |
| `3f339db` | `27f9a8f` | 24 Nov 2026 | F33: the controls on the map keep to the column between the panels; fixes found by … |
| `d7800a4` | `e9a90ea` | 24 Nov 2026 | A clearer panel: one row per topic with a picture, a plain name, a short answer and a … |
| `beeec4f` | `691d6db` | 24 Nov 2026 | Folded details, a key for the purple layer, place names that give way on the map, and … |
| `6b0c9e6` | `2a7bbdd` | 24 Nov 2026 | New pictures for the documents; the general alert gets the same tag and layout as the … |
| `725a6f6` | `45f19f7` | 24 Nov 2026 | F34: news about saved places is told once and not lost, and answers from lookups are … |
| `dc8bd4b` | `b89de16` | 25 Nov 2026 | Top bar as three tabs, one situation button and settings; a place's answer in three … |
| `bb367cb` | `a8d7c14` | 25 Nov 2026 | Smoother street view: no ground read-back for event positions nothing reads, smoothed … |
| `b615d6a` | `57c9938` | 2 Dec 2026 | Documents brought up to date before release: scheduled live runs, plan status, counts … |
| `b0b402b` | `3c819a2` | 2 Dec 2026 | Held-out set run once (template backend); meeting reports 02 to 06; runs from the … |
| `2e10a0b` | `a60e5a2` | 2 Dec 2026 | Held-out set with the AI backend; the model is named in the code (F36); meeting reports … |
| `9a7fb18` | `9727f54` | 2 Dec 2026 | Test for the held-out table: resolve the temp folder first, its path can be in short … |
| `69fc1aa` | `e53d713` | 2 Dec 2026 | Stored evaluation folders verify in a fresh clone (F37) |
| `8e9b3a2` | `929471b` | 2 Dec 2026 | Evaluation evidence of 2 December: development and stress runs on the submitted code … |
| `3d22068` | `9c5e5ce` | 2 Dec 2026 | Licences of the data sources checked against the providers' pages; credits name the … |
| `8978238` | `b3c6af3` | 2 Dec 2026 | White paper for the exam, with its generators and appendices; documents corrected … |
| `77acdf2` | `4506e04` | 2 Dec 2026 | The new workflow step observed on GitHub (F39): record and evidence |
| `c520ebc` | `a6220a5` | 2 Dec 2026 | Paper: a command in Section 2 had lost its backslash; the build now reports such damage |
| `6a0f124` | `46ce1ef` | 2 Dec 2026 | Paper: Appendix H starts on its own page, so that the second table of Appendix G stands … |
| `d4d623a` | `e6ca3bc` | 2 Dec 2026 | Paper shortened from 45 to 29 pages: the appendix keeps the required logs and what the … |
| `367d331` | `4ea951e` | 2 Dec 2026 | White paper revised against the course brief; abandonment criterion applied (F40) |
| `80f7685` | `24d8288` | 2 Dec 2026 | Appendix F: the demonstration site approves template text in a temporary sandbox |
| `ecb7c8e` | `5d5cd88` | 3 Dec 2026 | Final paper: main text, figures and written appendices revised; prompt log rewritten … |

</details>

The six older commits that the code itself reads (`scripts/stress_replay.py` and `scripts/mutate_checker.py`) have the
same id here, so the replay of the stress cases on older versions and the mutation test run as they are.

**Workflow runs.** The run links in [`logs/live/README.md`](logs/live/README.md) and `logs/live/runs.json`
(`.../actions/runs/<number>`) and the run numbers named in `logs/failures.md`, `docs/CHANGES.md` and
`report/material/tables/` are runs of the private working repository. They do not open here. What those runs did is
stored in this repository: `logs/live/runs.json` (the record each live run wrote), `logs/live/F38_schedule/` (the eight
scheduled runs and the pushes to `main`) and `logs/ci/F39_run_46925869220.txt` (the test workflow on commit `8978238`).
Runs made by this public repository have numbers of their own.

**Preference test.** The authors keep the answer key and the answers.
[`respondent_counts.csv`](eval/preference/20261028_222423_claude_dev/respondent_counts.csv) gives, for each of the ten
respondents, how many times the AI's version, the template's version and "Like gode" were chosen. These counts are
already scored with the key: they give the reported totals again, but they cannot be checked against the answers here.
`python scripts/score_preference.py --counts eval/preference/20261028_222423_claude_dev/respondent_counts.csv` computes
the totals, the leaning and the sign test from them and compares them with the stored `results.json`
([more](eval/preference/20261028_222423_claude_dev/README.md)). The scoring code is tested with a made-up key and
made-up answers (`tests/test_preference.py`).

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
| Phone | Shows summaries only from approved runs; a waiting run shows "waiting for approval" and no text. It also shows today's warnings as code reads them from NVE, without a summary | `app/`, `src/hazard/app.py`, `src/hazard/live.py` |

### Who writes what
<img src="docs/img/contract.svg" alt="Facts line written by code with one level per day; summary written by the AI with no colours or dates; checker examples" width="100%">

Days and levels are rendered by code in a fixed facts line. The AI explains the situation and the official advice
and may not state any colour, date, weekday or level. Before this change the checker had to work out which colour a
free sentence gave to which day, and it could not do that reliably (finding F15).

## Results in short
| What was measured | Result |
|---|---|
| Outcome as expected (development set, template backend) | 38 of 38 |
| False all-clear | 0 of 36 |
| Incomplete or broken input reported as "unable to determine" | 7 of 7 |
| Wrong, missing or extra facts shown in a digest | 0 of 2,023 |
| Approved or published without a person | 0 of 38 |
| AI draft used, first complete AI run and second (after one repair) | 17 of 29, then 23 of 29 |
| Mechanical faults the checker accepted, before and after its repair | 31,931 of 96,602, then 0 of 96,602 |
| The same kinds of fault in forms nobody had tuned on | 51,156 of 82,361, then 34,902 of 82,361 |
| Meaning-level faults the checker catches | 0 of 22,532 |
| Stress cases (14, template backend, run on the submitted code on 2 Dec): outcome as expected; false all-clear | 14 of 14; 0 of 14 |
| Labels checked by a second person | 0 of 38 cases, 0 of 66 sentences |
| Held-out set, run on 2 Dec with the template and with the AI (Haiku): outcome as expected | 10 of 10, 10 of 10 |
| Held-out set: wrong, missing or extra facts shown in a digest | 0 of 333, 0 of 333 |
| Held-out set, AI backend: AI draft used; passed the checker at the first attempt | 7 of 7; 5 of 7 |
| Held-out checker sentences: bad ones accepted, good ones rejected | 2 of 4, 1 of 2 |
| Quick preference test, six examples, ten respondents: the AI's version chosen, the template's, "equally good" | 53, 7 and 0 of 60 choices; 8 of 10 respondents lean to the AI's version, 0 to the template's, 2 neither (sign test p = 0.0078) |
| AI text against the template: blind rating, reader test | not done yet |

Rules are a screen, not a judge: the last rows are the measured reason a person approves every digest. The tables behind
each number, the advisory AI judge and the two AI runs are in [docs/RESULTS.md](docs/RESULTS.md). Every failure, its cause
and its repair is in [`logs/failures.md`](logs/failures.md) (F12 to F41).

One regression case is reported on its own and is not part of any count above (F41, 3 Dec 2026): with the display name of
municipality 3446 changed from Gran to Hamar and the id kept, the code of commit `115e32d` printed Gran's three flood days
under the heading "Hamar", and the evaluation counted 4 of 4 facts as correct in both files. The input check now refuses a
name that does not belong to its id, the evaluation matches a heading to an id with the reference list (on the older
output it counts 1 of 4 correct and 7 errors per file), and approval and export refuse the older digest. The development
and stress evaluations, run again, gave the same counts: [`logs/stress/F41/`](logs/stress/F41/README.md).
A second test the same day, with all 46 municipalities green and one more entry under an id that the list does not
have, showed that the first version of the check (commit `1ba5b74`) let that entry pass when it had no name or null,
and reported an all-clear. An id outside the list is now refused with or without a name.

## The app in short
The first screen asks "Where are you?" and answers for that spot: the warning for the municipality (also one that starts on
a later day), whether the spot lies inside the area NVE has calculated for a flood of a chosen size, and landslides
registered nearby. Flood sizes are drawn as bands at street level in 3D. Nothing is simulated, a warning colour always
covers a whole municipality, and "outside" is never called safe. Every explanation of a warning is NVE's own text.

**My places:** a person saves spots under their own names (the cabin, their parents' home). Each shows NVE's level on a
four-step scale and what is new since last time. The Meteorological Institute's danger warnings (snow, wind, rain, ice)
are read live for the county and matched to the places on the device, with MET's own text. News is told once: in the app,
and as a notification where the browser allows it. The places never leave the browser.

<img src="docs/img/my_places.png" width="100%" alt="The first screen with three saved places during storm Hans (archived): each row shows the level as four steps, the name, the red warning with its first day and NVE's snow depth; the places are named dots on the map of the county">

**Snow depth:** if the person turns it on, each place shows NVE's modelled snow depth for the square kilometre it lies in:
today, and day by day about nine days ahead, as NVE's snow model (seNorge) gives it. Calculated by NVE, not measured at
the place and not estimated by the app. Turning it on means the square (not the name or the exact position) is sent to NVE.
The same switch shows NVE's avalanche danger level for the region, and a saved place can carry the person's own snow
limit ("tell me when NVE expects more than 40 cm").

**Today, straight from NVE:** when the app runs from its own server, the first situation is the warnings NVE has out
now: levels, days and NVE's own text, read by the same code as the pipeline's first two stages, with the same guard for
incomplete data. No summary is shown there, because nothing written by the summariser is shown before a person has
approved it. The archived and synthetic situations are still there to switch to.

**The river now:** the measured flow at the nearest NVE gauging station, set beside NVE's own flood sizes for that
station (mean flood, 5-year and 50-year flood). The station, its river and the distance are always named.

A place can be shared as a link, and the app can be installed on a phone's home screen.

<img src="docs/img/stand_hamar.png" width="100%" alt="Stand here at street level on the Hamar waterfront: NVE's calculated flood areas as blue bands between 3D buildings, the buildings in them marked, the short answer for the spot on the left and a compass of the warnings around on the right">

What it shows, the rules it keeps, how it was checked and its data sources: [docs/APP.md](docs/APP.md).
The demonstration site (`python scripts/kiosk.py`) and the running order for a demonstration: [docs/DEMO.md](docs/DEMO.md).

## Run it
Get the code and work from the repository root:
```
git clone https://github.com/Chrislysen/innlandet-hazard-digest-exam.git
cd innlandet-hazard-digest-exam
```
Python 3.11 or newer. The pipeline, the evaluation and most tests use the standard library only (the test workflow covers
Python 3.11 and 3.13). Tell Python where the code is, once per terminal:
```powershell
$env:PYTHONPATH = "src"        # PowerShell
```
```bash
export PYTHONPATH=src          # bash, zsh
```
A normal run, offline and free, then the evaluation run (the commands are the same in both shells):
```
python -m hazard run --source-dir data/fixtures/synthetic_orange   # normal run on a saved input; writes out/run_*/
python -m hazard approve out/run_YYYYMMDD_HHMMSS_xxxxxx            # human gate; use the folder that `run` printed
python -m hazard status                                            # kill switch and failure streak
python -m hazard demo --no-open                                    # every stage on one page (out/demo.html); without --no-open it also opens a browser
python -m hazard run                                               # normal run on live NVE data (needs a network)

python -m hazard eval                                              # evaluation run: development set, template backend, free
python -m hazard eval --split stress                               # the 14 stress cases, template backend, free
python -m hazard eval-verify eval/results/<folder>                 # check a stored result folder against its manifest.json
```
Each evaluation writes a new folder under `eval/results/` and prints its name after `WROTE`. The stored results, with the
folder of each number, are listed in [docs/RESULTS.md](docs/RESULTS.md). `eval` exits 0 whenever it completes, also when
an outcome is not as expected, so read the lines "Outcome as expected", "False all-clear" and the wrong-facts lines in `summary.md` (the test workflow does, F39).

Commands that call the AI backend cost money and need the [Claude Code CLI](https://claude.com/claude-code) on the path
(a Claude login, or `ANTHROPIC_API_KEY` in `.env`). They are kept for reproducing the evaluation and are no longer used
for new digests (abandonment criterion, below):
```
python -m hazard run --backend claude --source-dir data/fixtures/synthetic_injection
python -m hazard eval --backend claude --max-total-usd 2
```
The held-out set was run for the report on 2 Dec 2026, with the template backend and with the AI backend (results in
[docs/RESULTS.md](docs/RESULTS.md); F36 records that three cases were run twice with an AI backend). Its command is shown so
that a reader can reproduce that run: `python -m hazard eval --split heldout`. It is not a command for development. It
writes another result folder and, with `--backend claude`, costs money.

The tests:
```
python -m unittest discover -s tests -v         # 680 tests
node --test tests/js/*.test.mjs                 # 342 tests of the app's logic (geometry, saved places, weather, snow, river, avalanche, the install worker, panel, layers)
```
What is skipped depends on what is installed. Counts on 3 Dec 2026 with shapely, Pillow, PyMuPDF and Node.js installed: unittest reported 680 tests, the skipped ones included. In a clean clone without `.env`, 3 were skipped: the browser check (`test_map_check.BrowserTests`, needs `HAZARD_MAP_CHECK=1` and Chrome), the live lockdown test (`test_pipeline.AgentLockdownTests`, needs `RUN_LIVE_TESTS=1` and the `claude` CLI, costs a few cents) and `test_river_data.RiverStationsFileTests.test_the_key_is_not_in_the_file` (needs a `.env` with `NVE_HYDAPI_KEY`). On a machine that has that key, 2 are skipped. Without shapely the map-data and places-data tests are skipped as well (`tests/test_map_data.py`, `tests/test_places_data.py`), without Pillow `test_install` skips the maskable-icon test, without PyMuPDF `test_paper_material` skips `test_svg_figures_convert_to_vector_pdf`, and without Node.js the `test_compare` test that calls it. In a shallow clone `test_mutation` skips two tests that need an older commit, so clone with the full history.

Optional, each for one purpose only:
- Node.js 18 or newer: the JavaScript tests (`node --test`) and the Python tests that call Node.
- `python -m pip install -r requirements-build.txt` (shapely): the map-data tests (`tests/test_map_data.py`,
  `tests/test_places_data.py`) and the data scripts `scripts/fetch_*.py` and `scripts/check_standpoint.py`.
- Pillow: `scripts/make_icons.py` and one test. PyMuPDF: `scripts/figures_to_pdf.py` and one test.
- A LaTeX installation (`pdflatex`, `bibtex`): `python scripts/build_paper.py`, which builds the white paper.
- Chrome or Chromium: `python scripts/check_map.py` and the browser test (`HAZARD_MAP_CHECK=1`).
- A git-ignored `.env` (see `.env.example`): `ANTHROPIC_API_KEY` bills the AI backend to an API account instead of the
  Claude login; the AI backend uses Haiku 5.5 (`config.CLAUDE_MODEL`) unless `HAZARD_CLAUDE_MODEL` names another model;
  `NVE_HYDAPI_KEY` is only needed for NVE's water-level and river data (`scripts/fetch_map_data.py`,
  `scripts/fetch_river_stations.py` and the river lookup in `src/hazard/river.py`).

Each run writes `out/run_*/` with `items.json`, `draft.json`, `digest.md`, `digest.html` and `log.json` (attempts,
checker problems, measured and assumed cost, fallback). If the kill switch has stopped runs on your machine (see below),
delete the file `KILL` in the repository root and `out/.failure_streak`, then run again.

## Safe operation
- **No tools for the agent:** `--tools "" --strict-mcp-config --setting-sources ""`; only the harness reads files and
  the network. Warning text is passed as untrusted data, and official text containing a link to a site other than varsom.no or nve.no, or instruction-like text, is
  withheld (`approve --allow-flagged` is then required). The check that the agent really has no tools
  (`draft.verify_lockdown`) is an opt-in live test (`RUN_LIVE_TESTS=1`, needs the CLI, costs a few cents). It is not
  part of the test workflow, and the repository holds no stored output of it.
- **Cost:** one $0.60 cap per run (`config.MAX_BUDGET_USD`) shared by at most two attempts; a total cap per evaluation
  (`--max-total-usd`); a case starts only while a whole run cap still fits under the total.
  A failed call without a cost report counts as the whole remainder spent. Each call is granted what is left of the
  cap divided by the calls still to make, as the command-line tool's own estimate-based limit, not a billing guarantee, and one call has been seen above its grant:
  USD 0.18 reported against USD 0.12 granted (`eval/results/20261202_131801_claude_heldout`, case `real-2021-10-03`).
  The cost was counted and the case fell back to the template.
- **Human gate and hashes:** nothing is published or exported to the phone without `approve`, and nothing that changed
  after validation.
- **Kill switch:** a `KILL` file in the repository root stops the commands that start a pipeline run:
  `python -m hazard run`, `python -m hazard app run` and `scripts/live_run.py` (they exit with "HALTED"). It is set
  automatically after 3 failed runs in a row, and `python -m hazard status` shows it and the failure streak (kept in
  `out/.failure_streak`). Other commands do not read it: `approve`, `demo`, the paid `judge`, `app export` and `app serve`
  (including its "Today, straight from NVE" feed). An evaluation uses its own temporary file and streak. To reset it
  locally, delete `KILL` and `out/.failure_streak`.
- **Abandonment criterion (set 2 December 2026).** The students' wording:

  > We will stop using AI-written summaries for the remainder of this prototype if we confirm that one approved summary changes NVE's advice in a way that could alter what a reader does. Examples include reversing an instruction, leaving out a critical precaution, or telling readers the danger has passed when NVE still advises caution. We will withdraw the affected digest. For subsequent digests, a reviewer may approve NVE's original wording once the source data have been verified.
  >
  > A wrong date, wrong warning level or false all-clear in an approved digest will also trigger a pause in publication while we check the source data and the code that displays those facts. If we cannot verify coverage, the digest will show "unable to determine."

  - *How it is carried out as the code stands.* The template backend is the default of the commands that draft text (`run`, `demo`, `eval`, `app run`; `--backend template`
    in `src/hazard/__main__.py`), so stopping AI-written summaries means no longer passing `--backend claude`. A pause for
    runs is the `KILL` file. A pause for publication is the reviewer not approving, because `approve` does not read `KILL`
    (`src/hazard/pipeline.py`). No command withdraws a published digest; that is done by hand.
  - *Status.* The criterion was set after the evaluation, so it was not in force during it.
  - *Applied on 2 December 2026.* Both students decided that the criterion applies to both digests approved in the
    runs of 26 November ([`logs/demo/2026-11-26/`](logs/demo/2026-11-26/README.md); [F40](logs/failures.md)). Basis: in the run approved at 14:12:14 (`run_20261126_141150_610473`) the summary for Gran
    left out NVE's measure of securing and moving valuables; in the run approved at 14:50:19
    (`run_20261126_144918_414067`, the run in the video) the summary for Gran left out clearing culverts, and the summary
    for Sør-Aurdal (landslide) left out "stay updated" and told readers to keep away from steep slopes only, where NVE's
    advice also says to keep away from streams and river channels with high water flow. NVE's complete text stood below
    every summary. The checker accepted both drafts (it does not test whether advice is complete; stress test 3, family
    "advice sentence deleted") and a person approved both; the omissions were found afterwards, when each summary was
    compared with NVE's advice.
  - *What was done on 2 December 2026.* AI-written summaries are stopped for the rest of the prototype: we no longer pass
    `--backend claude`; the template backend is the default of the commands that draft text and the scheduled workflow
    already uses it. Both digests were withdrawn by hand at 18:26 local time: on the authors' machine the two files in
    `out/published/`, the two run folders and the phone view's export (`app/feed/`) were moved to
    `out/withdrawn_20261202/` (not in git), so no approved run is left in `out/`. The copies in `logs/demo/2026-11-26/`
    stay as the record of the demonstration, and the recording still shows the approved digest. Later digests use the
    template backend (a sentence written by code plus NVE's own wording) and still need `approve`. The second part of
    the criterion (a wrong date, level or false all-clear in an approved digest) was not triggered: none was found.
    The evaluation, preference and stress results are not changed by this.
  - *Not enforced by code.* The code is unchanged (the evaluated commit), so `--backend claude` still works: the stop is
    a rule we follow. No command withdraws a digest, and how often an approver notices an omission is unmeasured.
- **Automation:** `tests.yml` runs the tests, the free development and stress evaluations (template backend; each result
  folder's manifest is verified, and the step fails unless every case has the expected outcome and the counts of false
  all-clear, wrong facts shown and published runs are 0, because `eval` itself exits 0 either way, F39) and a scripted
  check of the map, on Linux and Windows for every push (the map check on Linux only).
  `live.yml` has two daily slots (05:17 and 14:23 UTC), both on `main` since 2 Dec 2026, and runs the pipeline against
  live NVE data with the template backend, up to the human gate; nothing is approved or published by it. So far it has
  made 8 scheduled runs, one a day from 24 Nov to 1 Dec, on the code of 24 Nov, started 9 to 19 hours after the slot
  (F38). It keeps the KILL file and the failure streak between days in the
  Actions cache, and uploads the run folder and a record (`scripts/live_run.py`) for 90 days. A person resets the kill
  switch by dispatching `live.yml` with `reset_kill`; evidence is collected with `scripts/collect_live_runs.py`
  into `logs/live/`.
- **Secrets:** none in the repository; `.env` is git-ignored.

## Limits and what is next
- Not yet measured: whether the AI text is more useful than the template. A blind rating protocol is proposed
  ([`eval/compare/PROTOCOL.md`](eval/compare/PROTOCOL.md)) but not yet agreed; no ratings yet. The reader test has no
  participants yet. A shorter preference test with six examples was answered on 2 Dec 2026 by ten fellow students and friends or family of the authors, outside the project team
  ([`eval/preference/PROTOCOL.md`](eval/preference/PROTOCOL.md), [results](eval/preference/20261028_222423_claude_dev/RESULTS.md)):
  they chose the AI's version in 53 of 60 choices. That is a preference, not a measure of correctness, and the sample is
  small.
- The held-out set (cases and sentences) was run on 2 Dec 2026 with the template backend
  ([summary](eval/results/20261202_123945_template_heldout/summary.md)) and with the AI backend, Haiku
  ([summary](eval/results/20261202_132618_claude_heldout/summary.md)). A first AI run that day was answered by a model
  nobody had chosen and stopped after 3 of 10 cases; those three cases were then run again with Haiku, so they have
  been run twice with an AI backend (F36; both folders are kept). It is a weaker unseen measure than planned, in four
  ways that were recorded before the run: development runs executed the six held-out sentences until 28 Oct, their text
  was seen during the F25 repair, two cases use a window that four stress cases were built on, and the two held-out
  fault cases put a new fault into inputs that development cases also use (`docs/RESULTS.md`).
- Expected outcomes and sentence labels were written by the team and still need a second review: 0 of 52 cases
  (38 development, 14 stress) and 0 of 66 sentences so far ([`eval/REVIEW.md`](eval/REVIEW.md), recorded with
  `scripts/record_review.py`).
- The checker is a lexical screen. It catches the injected faults it was repaired for, about 6 in 10 of new forms, and
  none of the meaning-level faults (F25); the human gate is the safeguard.
- Not tested on a real phone ([`docs/PHONE_CHECK.md`](docs/PHONE_CHECK.md) is the list for doing it). The map has a
  scripted check in headless Chrome (`python scripts/check_map.py`), which reads what the map holds and does not judge
  how it looks. The licence terms of the data sources were checked against the providers' own pages on 2 Dec 2026; what
  was found and what is still open is in [`docs/APP.md`](docs/APP.md#data-sources-and-credits).
- Alerts for saved places come while the app is open; a prototype without its own server cannot notify a closed phone,
  and some phone browsers refuse system notifications from a plain page (the news is then shown in the app only).
  Snow depth is NVE's model for a 1 km square, not a measurement at the place, and it needs the app's own server
  (`python -m hazard app serve` or the demonstration site): NVE's service cannot be read by a web page directly.
  NVE's answer does not mark where its forecast begins; the app treats the days after today as forecast.
- "Today, straight from NVE", the river, snow depth and the avalanche level need the app's own server; on plain file
  hosting the app shows the exported situations only. No avalanche danger had been assessed for any region when this was
  built (24 November), so an assessed warning has been seen in tests and in one historical answer only. Installed on a
  phone the app opens without a network, but it never shows a warning from a store: offline it says "unable".
- The schedule has started the live run by itself on 8 days (24 Nov to 1 Dec), once a day and late (F38). Every one of
  them was all clear, so a scheduled run on a day with a warning has not been seen
  ([`logs/live/`](logs/live/README.md)). Whether two runs a day now happen has not been observed, and no check notices a
  scheduled run that starts late or not at all.
- Meeting reports: 8 (`logs/meetings/`). White paper and tag `exam` by 3 Dec.

## Where to read more
| Page | What it holds |
|---|---|
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | the five rules with the code that enforces each, the stages, the app's three layers, how each part is tested, the repository map |
| [docs/RESULTS.md](docs/RESULTS.md) | every result table with the file it comes from |
| [docs/APP.md](docs/APP.md) | the phone and map view, "Stand here", the demonstration site, data sources and credits |
| [docs/CHANGES.md](docs/CHANGES.md) | what changed since Compulsory 2 |
| [docs/DEMO.md](docs/DEMO.md) | running order and links for a demonstration |
| [`logs/failures.md`](logs/failures.md) | every failure found, with cause, repair and evidence |
| [`logs/stress/`](logs/stress/) | the five stress tests |
| [`report/main.pdf`](report/main.pdf) | the white paper. Sources are in `report/`; build it with `python scripts/build_paper.py`. The appendices are generated from the logs by `python scripts/make_paper_appendix.py`, and the tables and figures by `python scripts/make_paper_material.py` |
| [`report/compulsory2/`](report/compulsory2/) | the Compulsory 2 report |
