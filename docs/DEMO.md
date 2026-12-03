# Live demonstration (5 minutes)

Running order for a five-minute live demonstration. The exam presentation itself was recorded as a video on 26 Nov 2026.

## Before the session
- `python scripts/check_map.py` (expect 34 of 34 and 39 of 39): the map side of "Stand here" in a headless browser.
- A phone on the same network: `python scripts/kiosk.py --lan` prints the address to open; `docs/PHONE_CHECK.md` is the list.
- `$env:PYTHONPATH = "src"`; `python -m unittest discover -s tests` (expect 649; 2 skipped on a machine with a `.env` key, 3 in a clean clone: see the README) and `node --test tests/js/*.test.mjs` (expect 342).
- `python -m hazard app run`, then read and `approve` each digest (the approval is real, not scripted), then
  `python -m hazard app export` and `python -m hazard app serve --lan`.
- Open the app on the phone and on the laptop. Check the base map loads on the venue network; if not, open
  `#nomap=1` and say so.
- The app now opens on "I dag, direkte fra NVE" when it runs from `python -m hazard app serve` or the demonstration site.
  If there is no warning today, switch to an archived situation (the situation button in the top bar, "Viser: ...") to show one; links with `#s=...` still
  open the situation they name.
- "My places": save two or three places beforehand in the browser that will be shown (they are remembered there), one of
  them in a municipality that has a warning in a situation you will switch to. Switching situation then shows the news
  for the place; "Turn on alerts on this device" gives the system notification on a laptop.
- Have `logs/failures.md`, the latest `eval/results/*/summary.md` and `out/demo.html` open in tabs.

## Running order
| Time | Show | Say |
|---|---|---|
| 0:00–0:30 | App on the phone, `#s=hans-2023-08-07&notify=1` | The question: can a staged AI workflow write understandable NO/EN hazard digests without changing the facts, and say "unable to determine" when the data is incomplete? This is archived storm Hans data, clearly labelled, not a live warning. |
| 0:30–1:30 | Tap the notification, then Gran (`#s=gran-2025-10-03`); tap the days | Days and levels come from NVE through code, never from the AI. The level changes yellow, orange, yellow, and the map follows the selected day. |
| 1:30–2:30 | `out/demo.html` | The stages: fetch, normalise with a data-quality guard, AI draft, code checker, a person approves. The agent has no tools and a hard budget; two failures fall back to the template. |
| 2:30–3:15 | Broken feed scenario (`#s=truncated`), then injection (`#s=injection`) | A cut-off download is "unable to determine", never "all clear". Official text that contains instructions is withheld. |
| 3:15–4:30 | `eval/results/*/summary.md`, `logs/failures.md` | Results with denominators: outcome as expected, wrong facts shown, checker misses and over-rejection, agent draft used vs. fallback, cost. One failure end to end (F22): found in a paid run, cause, repair, re-check. |
| 4:30–5:00 | — | Limits: the checker cannot judge meaning (one bad sentence accepted); the AI-vs-template comparison and the reader test have not been done; not an official warning service. |

## If something breaks
- Map tiles do not load: `#nomap=1`; the facts, summary and links still work.
- Phone cannot reach the laptop: show the desktop view and the phone screenshots in `docs/img/`.
- Do not run the AI backend live during the demo (cost and time); show stored runs instead.

## Exhibition kiosk
- `python scripts/kiosk.py` (the same Python as the tests), then open `http://127.0.0.1:8765` full screen.
- A visitor picks one of the 23 dev/stress faults (held-out cases are never offered). It runs live through the last
  version that got it wrong (unpacked with `git archive`) and through the working copy: template backend, no network,
  no cost.
- Today's code runs against a sandbox `out/` and `KILL` in a temporary folder, so three failed runs trip the kill switch
  at the stand without touching the real `out/` or `KILL`. "I'm the person: delete KILL" resets only the sandbox.
- "Prove the repair holds" runs every fault through `evaluate.run_case` and then the unit tests (about 10 s).

## Storm Hans replay (second screen)
- Same server: open `http://127.0.0.1:8765/replay` full screen. It loops in about 90 s; space pauses, arrow keys step,
  `?beat=2023-08-13&still=1` opens one day paused.
- Built when the server starts, in its own sandbox (the kiosk's failure streak is untouched): the two archived
  windows `data/cases/real/2023-08-07` and `2023-08-10` run through today's code with the template backend; Mjøsa daily
  means come from `app/data/mjosa.json`; outlines from `app/data/municipalities.geojson`.
- AI drafts are read from the stored runs `eval/results/20261028_211729_claude_dev` and `20261028_222423_claude_dev`,
  never re-run. The fault beat runs `stress-drop-last-day` through the last version that got it wrong and through
  today's code.
- 6 and 13 August have no archived warnings in our data and are shown grey with that label, never as "no danger".

## Behind the glass (`/glass`)
- `http://127.0.0.1:8765/glass`: one real warning window stepping through the pipeline, replayed from the stored
  evidence of `eval/results/20261028_211729_claude_dev` and `20261028_222423_claude_dev` (`cases.zip`). No model is
  called. Six beats: raw NVE data, the facts line written by code, the agent's first draft (sentence by sentence), the
  checker's verdict with the recorded problem text, the repair attempt and its outcome, the human gate.
- Default story: `real-2024-05-28` from the second run (17 flood entries; attempt 1 rejected `3440-flood` because the
  summary never says flood, which today's checker also rejects; attempt 2 passed). Second tab, "When the checker was
  wrong (F22)": `real-2025-10-03` from the first run, where correct text ("jord- og flomskred") was rejected, shown
  beside today's `validate.validate` run live on the same stored text. The case picker offers every development case
  that has an agent attempt; held-out cases are refused by the server (each case's `split` is checked).
- Controls: space plays or pauses, arrow keys step, `R` restarts. URL options for video takes: `?beat=4` (1 to 6, or
  a to f) opens that beat paused and fully drawn, `&play=1` plays on from there, `?story=f22`,
  `?run=<run>&case=<id>`, `?still=1` (no animation), `?loop=1`.
- Large windows show a subset (rejected entries first, then a few accepted); every panel says "N of M shown" and names
  its source file. The human gate shows the stored status: evaluation runs stay `pending_approval`, never approved.
- Cost and latency per call come from `call_log` in each `attempt_N.json`.

## Stage (`/stage`)
- `http://127.0.0.1:8765/stage`: one 16:9 screen for recording. Left: the phone app in a phone frame (`/app/`, the
  files of `app/`). Right: a scenario switcher (keys 1 to 5: Gran level change, storm Hans, broken feed, injection, Stand here: Hamar in 3D),
  one line on what each shows, a pipeline rail built from the scenario's own feed file, NO/EN (key `L`) and links to
  `/glass`, `/` and `/replay`. `?s=gran|hans|broken|injection|hamar&lang=nb|en` opens one scenario.
- The phone app reads a demo feed built when the server starts, in a temporary sandbox: the eight app scenarios run with
  the template backend and are approved there only. The real `out/`, `KILL` and `app/feed` are never written. The stage
  says so: "Demo feed: template text, approved in a sandbox for this demonstration".
- `python scripts/kiosk.py --port 8800` picks another port. `/theme.css` serves `kiosk/theme.css` (empty if missing).
- A fifth scenario, "Stand here: Hamar in 3D" (key 5), opens `hamar-2023` with `w=3403-flood&stand=hamar&flood=200`:
  street level with buildings in 3D, NVE's calculated 200-year flood area as water, the sentence about the spot, the
  warning for the municipality and the municipalities around with warnings.
- The pipeline rail is filled from each scenario's own feed file in both modes: the draft row shows the feed's `backend`
  ("AI agent (claude)" or "template"; the feed does not record a fallback, so none is claimed), human approval says
  APPROVED (with `approved_at`) only for status `approved`, WAITING FOR A PERSON for `pending` (the phone shows no
  text), and the unable wording for `unable`.

## Recording with the real approved feed
Default `/stage` shows the sandbox feed (template text). To record the real digests instead:
1. `python -m hazard app run --backend claude` (or `--backend template`). Paid for `claude`; it writes `out/run_...`.
   Since 2 Dec 2026 `--backend claude` is kept for reproducing the evaluation and is no longer used for new digests
   (abandonment criterion, F40): use `--backend template` for a feed that is shown.
2. Read each digest, then approve it yourself: `python -m hazard approve out/run_...`, once per run. Nothing reaches
   the phone app without this; a run left unapproved shows as "waiting for a person".
3. `python -m hazard app export` writes `app/feed/` (git-ignored).
4. `python scripts/kiosk.py --real-feed` (add `--port 8800` for another port). `/app/feed/` then serves `app/feed/`
   read-only; the server never approves, exports or writes to `out/` or `app/feed/`. If `app/feed/current.json` does not
   exist the server still starts and `/stage` shows these commands. Re-export and press a scenario key to reload.
   `GET /api/feed` says which feed is in use (`mode`, `generation`, `exported`).
5. The label under the phone reads "Feed exported from out/: only digests a person approved are shown" plus the export
   time. A scenario with no run in the export is shown as "not in this feed".

Take URLs (one scenario each, `lang=nb|en`):
- `http://127.0.0.1:8765/stage?s=gran&lang=en`, `?s=hans`, `?s=broken`, `?s=injection`, `?s=hamar`
- the phone app alone: `http://127.0.0.1:8765/app/#s=hamar-2023&w=3403-flood&stand=hamar&flood=200&lang=en&frame=1`
- `/glass`, `/replay` and `/` work as before.

## Take list for the recording
Start `python scripts/kiosk.py` (add `--real-feed` after approving and exporting, see above) and keep one browser
window at 16:9. Base `http://127.0.0.1:8765`; add `&lang=nb` for Norwegian.

| Take | URL | Note |
|---|---|---|
| Stage | `/stage?s=gran&lang=en` | Phone app and pipeline rail; keys 1 to 5 switch scenario |
| Behind the glass | `/glass` (also `/glass?beat=4`, `/glass?story=f22`) | Stored AI run replayed, no model call |
| Break it | `/` | Kiosk: pick a fault, run it through the old and the current code; kill switch |
| Replay | `/replay` (also `/replay?beat=2023-08-13&still=1`) | Storm Hans, about 90 s loop |
| Stand here | `/app/#s=hans-2023-08-10&stand=hamar&flood=200&lang=en` (also `/stage?s=hamar`) | Street level in 3D; press 20, 200, 1000: the water and the sentence change |
| Stand here, anywhere | the same page: type `otta` in the search field and press Enter | NVE's calculation with a climate surcharge is chosen by itself; most of the town centre is inside (finding F27) |
| Stand here, no zones | the same page: type `lom`, or tap the map in a valley | "NVE has no zone here", NVE's coarse nationwide map instead; never "safe" |
| Landslide warning | `/app/#s=gran-2025-10-03&w=3449-landslide&lang=en&frame=1` | NVE landslide layers and registered events |
| Broken feed | `/stage?s=broken&lang=en` (phone alone: `/app/#s=truncated&lang=en&frame=1`) | "Unable to determine", never "all clear" |

## Stand here in the recording (about 40 seconds)
1. Open `/app/#s=hans-2023-08-10&stand=hamar&flood=20&lang=en`. Say: nothing here is simulated; the blue is the area NVE
   has calculated for a flood of the chosen size, and the warning colour still covers the whole municipality.
2. Press **200 yr**, then **1000 yr**: lighter bands appear outside the darkest one, buildings take the shade of their
   band, and the sentence on the bar says whether the pin is inside. The colours on the buttons are the legend. Say: these
   are NVE's three flood sizes, so the lighter bands are where a bigger flood reaches next; they are blue, not yellow or
   red, because those colours mean the warning level.
3. Type `otta` in the search field, Enter. The app picks NVE's calculation with a climate surcharge because only that one
   covers the town. Say: until 24 November the app answered "3 km away" here, because it held three of NVE's ten layers (F27).
4. Press a municipality in "Around you" to move the pin there and read its warning.
5. On a warning card press **What does this mean?**: NVE's own words on what the level means, what can happen and what
   to do. Say: none of this is written by the model. Then **Show the area the warning covers**: the whole municipality,
   because that is what an NVE warning covers.
6. Open **Settings** (top right) and press **Show a synthetic test warning**: the banner turns to "SYNTHETIC TEST DATA", the pin goes to
   Hamar and the phone alert appears. Tap it. The answer reads "No warning on Wednesday ... Yellow flood warning on
   Thursday ... The highest level is orange, on Friday": a warning that is coming.
Link parameters: `stand=` a preset, `lat,lon` or `1`; `tab=place|mine`; `flood=20|200|1000`; `climate=1`; `day=`; `lang=`.

The app opens on My places when something is saved, and otherwise on the question "Where are you?" (`/app/` or
`/app/#s=<scenario>`): search or tap, then the short answer for the place in three groups: the warning in the situation
shown, NVE's maps, and what is always today. The tabs in the top bar lead between the overview, a place and My places;
the situation button ("Showing: ...") switches between today's, archived and synthetic situations; Settings show the
phone alert for the place in view. Links with `w=`, `frame=1` or `notify=1` open as before; add `&home=list` to any
other link to open on the list of warnings (for example `#s=truncated&home=list` for the broken-feed step).
