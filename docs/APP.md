# The app and the demonstration site

What the phone and map view shows, the rules it keeps, how it was checked, and where its data come from. How the code is cut is in [ARCHITECTURE.md](ARCHITECTURE.md); the running order for a demonstration is in [DEMO.md](DEMO.md).

## Phone and map view
<table>
<tr>
<td align="center"><img src="img/phone_list.png" width="230" alt="List of 92 warnings during storm Hans with search and filters"><br><sub>Storm Hans, Aug 2023: 92 warnings</sub></td>
<td align="center"><img src="img/phone_map_hamar.png" width="230" alt="Hamar flood warning with the municipality map and NVE flood zones along Lake Mjøsa"><br><sub>Hamar: outline in the warning's colour, NVE flood zones in blue</sub></td>
<td align="center"><img src="img/gauge_hans.png" width="300" alt="Lake Mjøsa gauge for the Hamar warning of 10 August 2023: daily mean 124.63 m on the selected day, highest daily mean 125.35 m on 13 August, latest saved observation 123.15 m, with NVE's statistical flood levels"><br><sub>Mjøsa on the selected day (10 Aug 2023), the highest daily mean in 1 Aug–15 Sep 2023 and the latest saved value</sub></td>
</tr>
</table>

On a desktop the app is a briefing: warning list, large map and a details panel; on a phone the map shares the screen
with the summary. The map starts in 2D; 3D is optional, at a modest tilt and natural terrain height. If the map or its
tiles fail, the warning facts, summary and links stay usable. The lock-screen notification is a demo mode
(`#notify=1`). Not yet measured: performance on a real phone, 200 % text zoom and widths below 500 px.

### Stand here, and landslides
<img src="img/stand_hamar.png" width="100%" alt="Stand here at street level on the Hamar waterfront: buildings in 3D, NVE's calculated 200-year flood area as water, the buildings that touch it in dark blue, a bar to choose the flood size with the sentence 'Where you stand is inside the area NVE has calculated to be under water in a 200-year flood', the warning for the municipality on the left and a compass of the warnings around on the right">

**The top bar** has three tabs and two buttons. **Overview** is the list of the county's warnings beside the map.
**A place** answers for any spot. **My places** lists the saved places and opens on one of them. A press on a tab goes
to its start. The button with the situation's name ("Showing: ...") is the one control that changes which warnings are
shown: today's straight from NVE, a real archived situation, or synthetic test data. **Settings** hold the language, the
switch for snow depth and the avalanche warning, alerts on this device, the phone-alert demonstration and notes about the
app. The app opens on My places when something is saved, otherwise on A place.

**A place** asks "Where are you?" and answers one question for any place in Innlandet: what is known about this exact
spot? Search a place (1,306 place names, searched in the browser), tap the map, or use your position. A short answer
comes first, one row per topic, in three groups because each answers for a different time: **Warning** (the situation
chosen in the top bar, named on the group with a button to change it), **Maps** (NVE's flood zones and registered
landslides, the same whatever the situation) and **Right now** (the weather warning, the river, the snow and the
avalanche warning: always today, also when an archived situation is shown). Then:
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
| <img src="img/stand_otta.png" alt="Stand here in Otta: NVE's 200-year flood area with a climate surcharge covers most of the town centre; the sentence says the spot is outside it and that the nearest edge is 10 m to the west"> | <img src="img/phone_stand.png" width="230" alt="Stand here on a phone: two rows of buttons for flood size and view on the map, the pin, and in the sheet one row per topic with its picture, plain name and short answer"> | <img src="img/landslide_layers.jpg" alt="A landslide warning for Sør-Aurdal with NVE's landslide susceptibility map in brown and registered landslide events as purple dots"> |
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
- **Every situation but today's is an example.** The warning's group names it (real archived warnings, or synthetic
  test data) and "Change" switches it. In Settings, "Show the phone alert" shows the alert a phone would get for the place
  in view, marked as archived or synthetic, and "Show a synthetic test warning" does it in one press: it loads the
  synthetic situation (a warning that starts on the second day and rises on the third), puts the pin where it applies and
  shows the phone alert.
- **Privacy:** the position and the search stay in the browser. Places a person saves are kept in the browser's own
  store on that device and are sent nowhere. The map services (Kartverket, NVE, OpenFreeMap) see which part of the map is
  loaded, as with any web map; the Meteorological Institute sees a request for the county's warnings, which says nothing
  about the places. Snow depth is the one thing that says where a place is, to the nearest kilometre square, and only
  when the person has turned it on.

### How a place is read
<img src="img/place_topics.png" width="100%" alt="A saved place, 'Mum and dad' in Hamar, in an archived situation: rows for the flood and landslide warning (orange), the flood zone (inside the 20-year flood) and earlier landslides, each with a picture, a plain name and a short answer; the '?' on the flood zone is open and explains what a flood zone is">

Each topic the app knows about a place is one row: a small picture that takes the colour of the state, the topic's plain
name ("Flomsone", "Snø på bakken"), a short answer in bold ("Innenfor (20-årsflom)", "6 cm, opptil 12 cm tir. 1. des"),
the whole sentence under it, a "?" that says in two sentences what the topic is and where the numbers come from, and
"Se mer", which goes to the topic's details further down. The first screen has the same explanations under "Hva viser
appen?". The list of situations is in three groups with plain headings (now, real warnings from before, test data), and
the phone alert names the place, the level and the hazard in its title, with "test data" or "archived" as a separate tag.

The details of the four extra topics (weather, river, snow, avalanche) stay folded until "Se mer" is pressed, so a place
reads as a handful of short answers first; the warning's own details and the flood sizes are always open. Where NVE has
calculated nothing near the spot, its coarse nationwide map of where flooding can occur is drawn in purple by itself; a key
on the map (under the flood line on a phone) says what the purple is and that it is not a calculation for the place, and
lets it be taken away. On the map the names of saved places give way to each other: a name that would lie on another moves
to the other side of its dot, and failing that only the dot is left.

### Today, straight from NVE
When the app is served by its own server (`python -m hazard app serve`, or the demonstration site), the list of
situations starts with the warnings NVE has out now, and the app opens on it.

- **What is shown:** the municipalities, the level per day and NVE's own text. The server reads them with the pipeline's
  own fetch and normalise code and applies the pipeline's data-quality guard, so an incomplete answer from NVE gives the
  "unable to determine" screen, never an empty list. The warnings are built by the same function as the exported feed
  (`build_warnings` in `src/hazard/app.py`): for three real archived windows and three fixtures the facts equal those of
  an approved export, field by field (`tests/test_live.py`).
- **What is not shown:** any summary. The feed has status "live", not "approved"; where an approved digest has its
  summary the app says that none is shown because no person has read one, and where it would say "approved digest" it
  says "read straight from NVE". The banner gives the time the warnings were fetched and points to varsom.no.
- **What the lookup cannot do:** it never runs the pipeline, writes a file, changes the failure streak or the KILL file,
  calls a model or approves anything (each is checked by a test). An answer is kept ten minutes; while the situation is on
  the screen the page reads it again every ten minutes, so a new warning reaches the saved places as news.
- **Seen for real:** on 24 November 2026 NVE had no warning at yellow or above for Innlandet for 24 to 26 November, and
  the app showed that. A real warning has been seen through the archived windows only.

### The river now
For a pinned spot the app shows the nearest of NVE's gauging stations (up to three within 30 km to choose from), by name,
river and distance, and the latest measured flow there beside NVE's own flood sizes for that station.

- **The stations** are a bundled file (`app/data/river_stations.json`, written by `scripts/fetch_river_stations.py`): 82
  active stations in 39 of the 46 municipalities that have an open discharge series and NVE's three sizes. NVE describes
  the sizes as "the mean flooding" and floods "with a return period of 5 years" and "50 years", "based on the timestep
  for the observed values". NVE's field texts do not state their unit; cubic metres per second is assumed, as for the
  discharge itself.
- **The flow** is asked from the app's server by the station's number (`src/hazard/river.py`; the key for NVE's service
  stays on the server). It is drawn as one bar from zero to a little past the 50-year flood with the three sizes as
  marks, and the sentence under it names the largest size the flow has reached. A measurement older than six hours is
  shown as old, without the bar and without the comparison.
- **The person's own limit:** a saved place can ask to be told when the flow at the station reaches one of NVE's three
  sizes. The flow of those stations is asked for when the saved places are read, and reaching the size is told once. A
  measurement older than six hours decides nothing. The limit is always one of NVE's sizes, never a number of the app's.
- **What it does not say:** the nearest station may be on another river than the one nearest the spot, and a flow at a
  station says nothing about where the water stands elsewhere. Both are written under the numbers, and no state of the
  river is called safe.
- **Seen for real:** on 24 November 2026 Losna (Gudbrandsdalslågen) answered 112.7 m³/s against a mean flood of 1,361.

### Installed on a phone
The app has a web app manifest, icons and a service worker, so a phone can put it on the home screen and open it without
a network. The worker fetches the app's own files from the network first and uses a stored copy only when the network
fails. It never stores or answers anything under `feed/` or `api/`, or anything from another site: offline, the app has
no warnings to show and says "unable to determine". It has no push subscription (there is no server to push from);
notifications are shown through the worker while the app is open, which is what phone browsers require
(`tests/js/sw.test.mjs`, `tests/js/install.test.mjs`). Not yet tried on a real phone.

### My places
A person can save a spot under a name of their own (up to 12: the cabin, their parents' home) and follow it.

<img src="img/my_places.png" width="100%" alt="The first screen with three saved places during storm Hans (archived): each row has the level as four steps, the name, the municipality, a tag 'new' and 'archived', the red warning with its first day, and NVE's snow depth now and ahead; the places are named dots on the map of the county">

| | |
|---|---|
| <img src="img/phone_alert.png" width="300" alt="The alert as a locked phone shows it: a tag 'archived', the title 'Mum and dad: orange flood warning', and under it the municipality, the day it applies from and 'tap to see what it means where you are'"> | <img src="img/situations.png" alt="The list of situations: 'Today, straight from NVE' under the heading Now, four archived situations under 'Real warnings from before', and the test data under its own heading"> |
| The alert names the place, the level and the hazard. "Archived" or "test data" is a tag of its own. | One situation is shown at a time; the list says in plain words what each kind is. |

- **On the first screen** every saved place has one row: NVE's level on a four-step scale (yellow 2, orange 3, red 4; the
  lowest step when nothing at yellow or above applies; no step at all when the feed cannot say), the municipality, and one
  line about the warning. The places are also on the map as named dots. A press goes to the place.
- **What is new since last time** is told once per situation: a new warning, a raised level, or a warning that has
  ended. A lowered level or a moved first day is not told, because in the situation read from NVE the days roll forward
  every night and that alone would look like both (F34). A feed that cannot say is never news, and never makes a warning
  look as if it had ended: what was last known is kept until the feed says something again. News about a place stays
  until the person has been to the place and left it. While the app is open it looks again every ten minutes.
- **Alerts:** the news is always shown in the app, and as a system notification where the person has allowed it. That
  works while the app is open. A prototype without its own server cannot notify a closed phone, and some phone browsers
  refuse notifications from a plain page; the app then says that the news is shown in the app.
- **Weather danger warnings** (snow, drifting snow, wind, rain, ice) are the Meteorological Institute's own, read live
  for the whole county (`api.met.no`, MetAlerts 2.0, kept ten minutes) and matched to the places on the device. The
  name of the event, the level, the period and the text are MET's. MET's test alerts and cancellations are left out. If
  MET cannot be reached the app says "unable", never "none". These warnings apply now, whichever archived situation is
  on the screen; in the synthetic situation a labelled example file takes MET's place, and every sentence about it says so.
- **Kept on the device:** the places and what was last seen are in the browser's own store (`localStorage`), are never
  sent anywhere, and are removed with "Remove the place" (asked twice). A browser that refuses to store says so, and the
  places then last until the page is closed.
- **How it was checked:** 66 tests of the saved-places rules and 22 of the reader for MET's answer (with three real
  alerts for Innlandet from November 2026 as a fixture), 10 tests of the panel run under node, and the map check.
- **Snow depth, if the person turns it on:** NVE's snow model (seNorge) has a value for every square kilometre of the
  country, for past days and about nine days ahead. A place then shows the depth today and the highest depth ahead, and
  the pinned spot shows the days as columns on one scale (today's and the highest written out, the forecast in a lighter
  tone), the same numbers as a table, the height above sea level of the square, and the reminder that this is calculated
  for a 1 km square, not measured at the place. The numbers are NVE's; the app adds none and sets no limit for "a lot".
  - **Off by default,** because a lookup tells NVE which square a place lies in. The page sends only the centre of the
    square (never the name or the exact position), and says so before it is turned on. The choice is kept in the browser.
  - **Through the app's own server.** NVE's service (`gts.nve.no`) cannot be read by a web page, so the page asks
    `api/snow` on the server it came from (`src/hazard/snow.py`, served by `python -m hazard app serve` and by the
    demonstration site). The server accepts only the centre of a square inside a box around Innlandet, asks NVE for two
    series (depth and new snow), keeps an answer for an hour, fetches at most 30 squares a minute, and answers
    "unavailable" for anything from NVE that does not add up. It cannot be used to fetch anything else.
  - **What is not known:** NVE's documentation does not say which 24 hours a daily value covers, and its answer does not
    mark where the forecast begins. The app treats the days after today as forecast and says "NVE's forecast" for them.
  - **How it was checked:** the coordinate conversion agrees with NVE's own station positions within 0.92 m over 60
    points; 26 tests of the reader, 40 of the server (with a stand-in for NVE), 4 of the panel; and one run in a real
    browser against NVE on 24 November 2026 (four squares, each answered).
- **The person's own snow limit:** a saved place can carry a depth in centimetres (1 to 1000) chosen by the person. When
  NVE's model reaches it, today or on a day ahead, that is told once as news. The limit is the person's; the app has none.
- **Avalanche warning** (same switch as snow depth, since it also names the square): NVE's danger level for the region
  the square lies in, with NVE's name for the level and its main text per day, and a link to the whole warning at
  varsom.no (NVE asks that a warning is not shown in part without one). Level 0 means NVE has not assessed the region; the
  app then says "not assessed, which is not the same as no danger" and shows no level. Read through the server
  (`src/hazard/avalanche.py`, NVE's avalanche API version 6.3.2). On 24 November 2026 no region in the country had been
  assessed yet this season, so the assessed case rests on tests and on one historical answer (Jotunheimen, 10 March 2026).
- **Sharing a place:** "Share the place" makes a link that opens the app on the spot with its name. The position and the
  name are in the part of the address after `#`, which a browser does not send to a server; whoever gets the link sees
  both, and the app says so. A name that arrives in a link is shown as plain text and cut to 40 characters.
- **Not shown: measured snow depth.** NVE's measurement service has six active snow-depth stations in Innlandet, in four
  municipalities. Of the app's 1,306 named places, 75 lie within 30 km of one, and one station reported the same value
  (106.2 cm) on every day from 14 to 24 November 2026. A number for 6 % of the places is not an answer for the county,
  so the model for every square is used instead; "a lot of snow" as a warning is MET's snow warning.

How it was checked: municipality, inside or outside an area, and distance agree with an independent shapely
calculation for 85 points and 595 checks, covering both sets of zones
([`logs/standpoint_check.md`](../logs/standpoint_check.md)); the building test agrees with the plain point-in-polygon test
on NVE's stored zones (`tests/js/wet.test.mjs`); the panel itself is run without a browser against the bundled data, through
every feed state (`tests/js/standui.test.mjs`). Four faults found while making it general are in the failure log:
missing NVE layers at Otta (F27), landslides missing in the west (F28), a 3D view that broke on high ground (F29) and a
verdict that ignored the smaller floods' areas (F30). The panel's own work is timed with `scripts/time_panel.mjs`.
How smoothly the street view follows the mouse is measured with `node scripts/measure_map_motion.mjs` on the computer's
own graphics card, before and after the repair in F35 ([`logs/map_motion.md`](../logs/map_motion.md)).
The map side has a scripted check in a real browser, `python scripts/check_map.py`: headless Chrome at desktop and phone
size, with every outside service made unreachable, 34 and 39 checks (`logs/map_check.md`); it also runs on GitHub.
The ordinary map uses the same two sets of NVE zones as "Stand here" and opens on the one NVE has for the municipality.
Not yet done: a test on a real phone ([`docs/PHONE_CHECK.md`](PHONE_CHECK.md) is the list, with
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

<img src="img/stage.png" width="100%" alt="Stage: the phone app in a phone frame next to what each pipeline stage did with the data, with four scenario buttons">

| | |
|---|---|
| <img src="img/glass.png" alt="Behind the glass: the checker's verdict on a stored agent draft, one entry rejected with the recorded problem text"> | <img src="img/kiosk.png" alt="Break it: the same fault run through the last version that got it wrong and through today's code"> |
| **Behind the glass** (`/glass`): one real warning window through the pipeline, replayed from the stored AI run: draft, the checker's recorded verdict, the repair, the human gate. A second story shows a case where the checker was wrong (F22). | **Break it** (`/`): pick a fault; it runs through the last version that got it wrong and through today's code. |
| <img src="img/replay.png" alt="Storm Hans replay: 7 August 2023, warning counts, Mjøsa level and today's pipeline"> | <img src="img/phone_source.png" width="300" alt="Phone: NVE's official advice with the sentences closest to the tapped summary sentence highlighted"> |
| **Storm Hans replay** (`/replay`): the archived August 2023 windows through today's code, with the Mjøsa gauge. | **Show source** (app): tap a summary sentence and the closest NVE sentences are highlighted. It is a word-overlap match, labelled as such, not a check of meaning. |

The stage feed is template text approved inside a temporary sandbox and labelled as a demo; the real `out/` is never
touched. Details and take URLs for recording: [`docs/DEMO.md`](DEMO.md).


## Data sources and credits
Every source in `app/data/sources.json` has a row. "Credit shown" is the text the app or digest shows. "Licence" is what
the provider's own page or catalogue record states, checked on 2 December 2026 (see below).

| Data | Source | Credit shown | Licence |
|---|---|---|---|
| Warnings | NVE Varsom API | "Varsler fra Flomvarslingen i Norge og www.varsom.no" / "Varsler fra Jordskredvarslingen i Norge og www.varsom.no" | NLOD (NVE's flood and landslide warning documentation) |
| Flood zones, also with climate surcharge | NVE Flomsoner2 map service | Info panel: "Kilde: NVE. Norsk lisens for offentlige data (NLOD)"; map: "Flomsoner: Kilde: NVE" | NLOD 1.0 (Geonorge record "Flomsoner", which links this service) |
| Lake level | NVE HydAPI, station 2.101.0 | Info panel: "Kilde: NVE (HydAPI). NLOD" | NLOD (HydAPI page) |
| Landslide susceptibility (jord- og flomskred) | NVE JordFlomskredAktsomhet map service, shown as NVE's map image (online, not stored) | "Aktsomhetskart skred: Kilde: NVE" | NLOD 1.0 (Geonorge record "Aktsomhetskart for jord- og flomskred", which links this service) |
| Flood susceptibility | NVE Flomaktsomhet map service, shown as NVE's map image in "Stand here" (online, not stored) | "Aktsomhetskart flom: Kilde: NVE" | NLOD 1.0 (Geonorge record "Flom aktsomhetsområder", which links this service) |
| Registered landslide events | NVE Skredhendelser2 map service (`scripts/fetch_landslide_data.py`) | "Skredhendelser: Kilde: NVE" | NLOD 1.0 (Geonorge record "Skredhendelser", which links Skredhendelser1, not this service) |
| Flood levels for Mjøsa | NVE report 3/2025, Table 1-1 | NVE | not checked |
| Weather danger warnings | MET Norway, MetAlerts 2.0 (read live by the app, not stored) | "Kilde: Meteorologisk institutt (CC BY 4.0)" / "Source: MET Norway (CC BY 4.0)" | NLOD 2.0 and CC BY 4.0 (MET's licence page) |
| Snow depth, modelled | NVE seNorge, GridTimeSeries (asked by the app's server per square, kept one hour) | Kilde: NVE (seNorge) | NLOD (NVE's GTS documentation) |
| River flow and flood sizes | NVE HydAPI (stations bundled; latest flow asked by the app's server per station, kept 15 minutes) | Kilde: NVE (HydAPI) | NLOD (HydAPI page) |
| Avalanche warning | NVE avalanche warning API 6.3.2 (asked by the app's server per square, kept 30 minutes) | Varsler fra Snøskredvarslingen i Norge og www.varsom.no | NLOD (NVE's avalanche warning documentation) |
| Today's flood and landslide warnings | NVE Varsom API, the same as the pipeline (asked by the app's server, kept ten minutes) | as for Warnings | as for Warnings |
| Municipality outlines | Kartverket kommuneinfo API | "Kommunegrenser: © Kartverket" | CC BY 4.0 |
| Base map | Kartverket topo tiles (loaded online, not bundled) | Map: © Kartverket; info panel: "© Kartverket (CC BY 4.0), kartverket.no" | CC BY 4.0 |
| Place names | Kartverket stedsnavn API (`scripts/fetch_places.py`) | © Kartverket (in `sources.json` only, not in the map's credit control) | CC BY 4.0 |
| Terrain | Terrarium elevation tiles (AWS Open Data) | Map: "Terrain: Tilezen Joerd / AWS Open Data; Norway terrain data © Kartverket"; info panel adds "(CC BY 4.0)" | Norway part: CC BY 4.0 (Kartverket terrain model, as the Joerd list states); other parts not checked |
| Building outlines and heights, "Stand here" | OpenFreeMap vector tiles, OpenMapTiles schema, data from OpenStreetMap (online, not stored) | "OpenFreeMap © OpenMapTiles Data from OpenStreetMap", taken by the map from the tiles' TileJSON | ODbL for the OpenStreetMap data |
| Map library | MapLibre GL JS 4.7.1 (`app/vendor/`) | none | BSD-3-Clause (not part of the 2 December check) |

The complete official Norwegian text is shown unabridged (only whitespace is normalised); the English text is an unofficial summary and labelled so.
No NVE or Kartverket endorsement is implied.

### Licence check, 2 December 2026
Each line gives what the provider's own page says, paraphrased, and the page. Checked against the providers' pages and
records; this is not a legal assessment.

- NVE, open data: its data have an open licence; data on api.nve.no are under the Norwegian Licence for Open Government Data
  (NLOD), described as compatible with CC BY 3.0 Norway. Users are asked to link to the service where possible.
  https://www.nve.no/om-nve/aapne-data-og-api-fra-nve/ and https://api.nve.no/doc/
- NVE, flood warnings, landslide warnings and avalanche warnings: each documentation page carries the NLOD sentence and
  the credit line NVE asks for: "Varsler fra Flomvarslingen i Norge og www.varsom.no", "Varsler fra Jordskredvarslingen i
  Norge og www.varsom.no" and "Varsler fra Snøskredvarslingen i Norge og www.varsom.no". The strings in
  `config.ATTRIBUTION` (flood, landslide) and `avalanche.CREDIT` are the same, character for character. All three pages add that a warning is
  not complete unless all its data are shown. https://api.nve.no/doc/flomvarsling/
  https://api.nve.no/doc/jordskredvarsling/ https://api.nve.no/doc/snoeskredvarsel/
- NVE, GridTimeSeries (snow model): the documentation page carries the NLOD sentence.
  https://api.nve.no/doc/gridtimeseries-data-gts/
- NVE HydAPI: the section "License" says the data are under NLOD, compatible with CC BY 3.0 Norway; data are given "as
  is"; users are asked to name the service as origin where possible; an API key is required. https://hydapi.nve.no/
- NVE map services on kart.nve.no: the Geonorge catalogue records of NVE's datasets state open data, use constraint
  "Lisens", licence "Norsk lisens for offentlige data (NLOD)" with a link to version 1.0 of the licence. Records read on
  2 December: Flomsoner https://kartkatalog.geonorge.no/metadata/e95008fc-0945-4d66-8bc9-e50ab3f50401 ;
  Aktsomhetskart for jord- og flomskred https://kartkatalog.geonorge.no/metadata/30e1883e-70e9-4510-9e97-00edbdcddc02 ;
  Flom aktsomhetsområder https://kartkatalog.geonorge.no/metadata/60c5024f-bf93-4d7a-888a-5fe001427195 ;
  Skredhendelser https://kartkatalog.geonorge.no/metadata/de19fbbf-3734-47a0-89f5-6c5769071cdd . The first three
  records list the WMS of the same-named service (Flomsoner2, JordFlomskredAktsomhet, Flomaktsomhet) that the app reads
  over its REST interface. The Skredhendelser record lists Skredhendelser1, not Skredhendelser2, so for the events layer
  this is the record of NVE's dataset of that name. The JSON read for each record is
  https://kartkatalog.geonorge.no/api/getdata/ followed by the same identifier.
- NLOD 2.0: the licensee attributes the licensor as the licensor specifies and refers to the licence, with a link to the
  licence and to the source where practically possible. The guidance says the reference may stand on an "About" page.
  https://data.norge.no/nlod/en/2.0 . Versions named: NVE's api.nve.no and HydAPI pages say NLOD without a version number;
  the catalogue records link version 1.0; MET names 2.0. These are written as the providers give them.
- Kartverket: free products are under CC BY 4.0. The name is shown as ©Kartverket and linked to its websites where possible.
  For database-protected products such as the place-name register, systematic use of single parts needs a source line with
  a link to www.kartverket.no. https://www.kartverket.no/en/api-and-data/terms-of-use
- MET Norway, licence: NLOD 2.0 and CC BY 4.0 unless specified otherwise; credit "MET Norway" (the Norwegian
  Meteorological Institute); a link to the source is appreciated. https://api.met.no/doc/License
- MET Norway, terms of service: requests carry an identifying User-Agent where possible; where not (simple cross-origin
  requests in JavaScript) the site identifies itself by the Origin header. Browsers are advised to use a proxy; low-volume
  sites may call directly. CC BY asks for credit, a link to the licence and a note of changes.
  https://api.met.no/doc/TermsOfService
- OpenStreetMap: data under the Open Database Licence (ODbL); credit OpenStreetMap and make clear the data are under ODbL.
  https://www.openstreetmap.org/copyright
- OpenFreeMap: attribution is required; MapLibre adds it automatically; otherwise "OpenFreeMap © OpenMapTiles Data from
  OpenStreetMap". Its software is MIT; the map data are OpenStreetMap's. https://openfreemap.org/ The TileJSON at
  https://tiles.openfreemap.org/planet, read the same day, carries that text with links to openfreemap.org, openmaptiles.org
  and openstreetmap.org/copyright. The app takes the credit from there.
- Terrarium terrain tiles (Joerd): the required attribution list includes "Norway terrain data © Kartverket"; the
  Kartverket terrain model is listed as CC BY 4.0. The page leaves it to the user to check each provider's terms.
  https://raw.githubusercontent.com/tilezen/joerd/master/docs/attribution.md

### Open points
Settled since the first version of this check: the licence of the kart.nve.no map datasets (catalogue records above), the
credit wording for the three warning services (NVE's documentation pages) and the licence sentence for the warnings,
avalanche and snow APIs (their documentation pages). What is still open:
- The licence is named in the info panel's data line (`app/js/main.js`, `provenance`) for NVE's flood zones and lake level,
  and for the base map and terrain, through the credit strings in `sources.json`. It is not named or linked anywhere else
  a reader sees it: the digest footer (`FOOTER_NB`, `FOOTER_EN` in `src/hazard/pipeline.py`) and the attribution lines
  (`config.ATTRIBUTION`) give the source and the Varsom address as plain text, and the info panel's warning line is the same
  attribution. NLOD asks for a reference to the licence with a link where practically possible; nothing in the app or digest
  links to a licence text.
- MET's credit in the app names CC BY 4.0 but does not link the licence or MET's site.
- Kartverket asks for a link to its website where possible. The info panel's credit now names kartverket.no as text, but the
  app has no link to it, and the map's attribution control shows "© Kartverket" as plain text. The place-name credit is in
  `sources.json` only.
- The OpenStreetMap credit shown names OpenStreetMap and links to its copyright page, where ODbL is stated. The word
  "ODbL" is not in the shown credit.
- The Skredhendelser catalogue record lists Skredhendelser1; the app reads Skredhendelser2. The licence shown for it is that
  of the record of the dataset of that name.
- User-Agent. The app's server sends `KIUA2003-student-project (University of Inland Norway)` to NVE for warnings,
  avalanche, snow and river flow (`config.USER_AGENT`), with no contact address or link. `scripts/fetch_map_data.py` sends
  `hazard-digest-student-project/1.0`. MET Norway is not called from `src/hazard`: the browser calls
  `api.met.no/weatherapi/metalerts/2.0` directly (`MET_ALERTS` in `app/js/main.js`) with a plain request. A browser cannot set
  its own User-Agent, so the app identifies itself to MET only by the Origin header the browser sends, which is the address
  the app is served from. MET's terms accept this for low-volume sites. They also advise a proxy, which the app does not use.
- Not checked: the NVE report behind the Mjøsa flood levels, MapLibre's licence, and the AWS Open Data terms for the
  Terrarium tiles (only the Joerd list was read).
