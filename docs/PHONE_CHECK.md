# Check on a real phone

The app has been checked at phone size in a desktop browser and by `scripts/check_map.py` (a phone-sized headless window).
Neither is a phone: touch, a small real screen, mobile graphics and a mobile browser's own bars are not covered. This
page is the list for doing it by hand. It takes about ten minutes. Fill in the table and commit it; an empty row is
"not checked", never "fine".

## Open the app on the phone
1. Phone and computer on the same network (the same Wi-Fi).
2. On the computer, in the repository folder: `python scripts/kiosk.py --lan`
   (Windows may ask whether Python may be reached on the network: allow it for private networks.)
3. The command prints an address like `http://192.168.x.x:8765/app/`. Open it in the phone's browser.

From the phone the site is read-only. "Use my position" is not offered there, because browsers only give a position to
pages served over https; search and tapping the map work.

## What to try
| # | Do this | Expected | Result (ok / what happened) |
|---|---|---|---|
| 1 | Open the address | "Hvor er du?" with a search field; the county map with coloured municipalities behind it | |
| 1a | Read the top bar | Three tabs (Oversikt, Et sted, Mine steder) on a row of their own; above them the situation's name and the settings button; nothing cut off | |
| 2 | Type `otta`, tap the hit | The map flies to Otta at street level; the pin is visible between the buttons and the sheet | |
| 3 | Read the top of the sheet | The groups Varsel (with the situation's name), Kart and Akkurat nå. The flood zone line says "med klimapåslag" | |
| 4 | Tap 20 år, 200 år, 1000 år | Bands of blue appear and grow; buildings in them turn dark; the flood line changes | |
| 5 | Drag with one finger; pinch; turn with two fingers | The map follows without long stops; note anything that stutters | |
| 6 | Tap somewhere else on the map | The pin moves there and the three lines change | |
| 7 | Pull the sheet up (the grip) and scroll it | The whole panel can be read; nothing is cut off at the sides | |
| 7a | Tap "Lagre stedet", type a name, tap "Lagre" | The card says "Lagret som" with the name; the keyboard does not hide the field | |
| 7b | Close the app and open it again | It opens on "Mine steder (1)" with the place, its level steps and one line; a line about Meteorologisk institutt under it | |
| 7c | Tap "Slå på varsler på denne enheten" if it is offered | Either the browser asks for permission, or the app says that the news is shown in the app | |
| 7d | Tap "Vis snødybde og snøskredvarsel (NVE)" | A snow line under each place; on a place: the days as columns, and a line about avalanche | |
| 7e | On a place, scroll to "Elva nå" | A station with its river and distance, a flow and a bar with three marks | |
| 7f | Tap "Del stedet" | The phone's share sheet, or a message that the link is copied | |
| 7g | In the browser menu choose "Add to Home Screen", then open the app from the icon | The app opens in its own window with the teal icon | |
| 8 | Tap "Hva betyr dette?" on a warning | NVE's text under four headings, readable without zooming | |
| 9 | Open Innstillinger (top right), tap "Vis et syntetisk testvarsel" | The phone-alert picture, marked SYNTETISK TESTDATA; tap it to return | |
| 10 | Tap "Oversikt", then a warning in the list | The ordinary map and the warning's details; back with the arrow | |
| 11 | Turn the phone sideways and back | Nothing is lost; the pin is still visible | |

## Record
| Phone and browser | Date | Checked by | Rows that failed |
|---|---|---|---|
| | | | |

Anything that failed goes into `logs/failures.md` with what was done and what was seen.
