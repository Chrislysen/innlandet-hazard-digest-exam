# Scripted check of the map in "Stand here"

Written by `scripts/check_map.py` on 2026-11-24 19:22 UTC. Browser: Google Chrome 158.0.8127.37, headless, software rendering.
The page was served from this computer with a synthetic feed, and every address outside it was unreachable: no base map,
no terrain, no building tiles, nothing asked of NVE. The checks are in `app/js/selftest.js`. They read what the map holds
(layers, paint values, the camera, the pin, what is left after leaving); they do not judge how it looks.

## desktop (1258 x 646)

**34 of 34 checks passed.** Map problems the page reported, as expected with every outside address unreachable: basemapDown, terrainDown, buildingsDown, terrainGaps, flomaktDown.

| Check | Result | Read back |
|---|---|---|
| the map takes the new size of its frame at once when the mode opens | ok | map 1258x512, frame 1258x512 |
| standing mode is on | ok |  |
| the saved places are on the map as named dots | ok | Testhjem, Testhytta, Testnabo |
| its layers and sources are there | ok |  |
| water is drawn under the buildings and over the base map | ok | bg topo shade akt muni-fill z1000 z200 z20 sz1000 sl1000 sz200 sl200 sz20 sl20 muni-line muni-sel slides stand-warn-glow stand-warn stand-bld stand-wet |
| 200-year flood: the 20- and 200-year areas are drawn, the 1000-year area is not | ok | 0.74 0.74 0 |
| the view is sound (no number missing) | ok | zoom 16.3 pitch 56 |
| the pin is in the middle of the free part of the map | ok | 0 px off; pin at 639,276 in 1258x512, free part {"left":396,"right":376,"top":40,"bottom":0} |
| the controls on the map lie between the panel and the compass | ok | controls 402-876, panel ends 392, compass starts 886 |
| street level: zoom and tilt as asked | ok | zoom 16.30 pitch 56 |
| no municipality labels close to the ground | ok | 0 |
| exactly one pin | ok |  |
| 200-year flood: two of three buildings are marked, each in its own band | ok | {"tested":3,"waiting":0,"marked":2,"drawn":2,"bands":{"20":1,"200":1}} |
| 20-year flood: only the building in the 20-year band is marked | ok | {"tested":3,"waiting":0,"marked":1,"drawn":1,"bands":{"20":1}} |
| 20-year flood: only the 20-year area is drawn | ok | 0.74 0 0 |
| 1000-year flood: all three areas are drawn | ok | 0.74 0.74 0.74 |
| water off: nothing is drawn and no building is marked | ok | {"tested":0,"waiting":0,"marked":0,"drawn":0,"bands":{}} |
| zoomed out: the pin is still in the middle and the view is sound | ok | 0 px off, zoom 13.20, button pressed, panel says area |
| back at street level | ok | zoom 16.30, 0 px off |
| Otta: the pin is in the middle and the view is sound | ok | 0 px off, zoom 16.3 |
| Otta: NVE's calculation with a climate surcharge was chosen by itself | ok |  |
| show the area: the middle of the municipality is in view and the map is zoomed out to it | ok | zoom 9.50, middle at 639,276, corners -88,792 980,32 298,32 1366,792 |
| zoomed out to a municipality: its neighbours' labels are on the map | ok | 4 |
| on the first screen every saved place has its dot, and no name lies on another | ok | 3 dots, 2 names shown, 0 moved to the left, 1 dot only |
| the purple layer is drawn where nothing is calculated nearby, with its key under the flood line | ok | drawn true, keys {"panel":1,"map":1} |
| on a wide window the key is on the map as well | ok | {"panel":1,"map":1} |
| taking the purple layer away hides it and removes both keys | ok | shown false, keys {"panel":0,"map":0} |
| after leaving: no layer or source of the mode is left | ok |  |
| after leaving: the ordinary map's paint is back | ok |  |
| after leaving: no pin, label or saved-place dot is left, and the flag is off | ok |  |
| after leaving: the view is sound | ok |  |
| in and out twice more: nothing is left behind | ok |  |
| no error was thrown on the page | ok |  |
| the map did not give up | ok | basemapDown, terrainDown, buildingsDown, terrainGaps, flomaktDown |

## phone (512 x 690)

**39 of 39 checks passed.** Map problems the page reported, as expected with every outside address unreachable: basemapDown, terrainDown, buildingsDown, terrainGaps, flomaktDown.

| Check | Result | Read back |
|---|---|---|
| the map takes the new size of its frame at once when the mode opens | ok | map 512x590, frame 512x590 |
| standing mode is on | ok |  |
| the saved places are on the map as named dots | ok | Testhjem, Testhytta, Testnabo |
| its layers and sources are there | ok |  |
| water is drawn under the buildings and over the base map | ok | bg topo shade akt muni-fill z1000 z200 z20 sz1000 sl1000 sz200 sl200 sz20 sl20 muni-line muni-sel slides stand-warn-glow stand-warn stand-bld stand-wet |
| 200-year flood: the 20- and 200-year areas are drawn, the 1000-year area is not | ok | 0.74 0.74 0 |
| the view is sound (no number missing) | ok | zoom 16.3 pitch 56 |
| the pin is in the middle of the free part of the map | ok | 0 px off; pin at 256,218 in 512x590, free part {"left":0,"right":0,"top":118,"bottom":271} |
| the controls on the map lie between the panel and the compass | ok | controls 8-456, panel ends 504, compass starts 8 |
| street level: zoom and tilt as asked | ok | zoom 16.30 pitch 56 |
| no municipality labels close to the ground | ok | 0 |
| exactly one pin | ok |  |
| 200-year flood: two of three buildings are marked, each in its own band | ok | {"tested":3,"waiting":0,"marked":2,"drawn":2,"bands":{"20":1,"200":1}} |
| 20-year flood: only the building in the 20-year band is marked | ok | {"tested":3,"waiting":0,"marked":1,"drawn":1,"bands":{"20":1}} |
| 20-year flood: only the 20-year area is drawn | ok | 0.74 0 0 |
| 1000-year flood: all three areas are drawn | ok | 0.74 0.74 0.74 |
| water off: nothing is drawn and no building is marked | ok | {"tested":0,"waiting":0,"marked":0,"drawn":0,"bands":{}} |
| zoomed out: the pin is still in the middle and the view is sound | ok | 0 px off, zoom 13.20, button pressed, panel says area |
| back at street level | ok | zoom 16.30, 0 px off |
| Otta: the pin is in the middle and the view is sound | ok | 0 px off, zoom 16.3 |
| Otta: NVE's calculation with a climate surcharge was chosen by itself | ok |  |
| show the area: the middle of the municipality is in view and the map is zoomed out to it | ok | zoom 9.50, middle at 256,219, corners -421,699 610,-34 -98,-34 933,699 |
| zoomed out to a municipality: its neighbours' labels are on the map | ok | 4 |
| phone: every button on the map is inside the screen | ok | 7 buttons, widest right edge 440 of 512 |
| phone: no button covers the pin | ok | pin at 250,313 |
| phone: the sheet does not cover the pin | ok | sheet top 419, pin bottom 325 |
| phone: the page does not scroll sideways | ok | 512 of 512 |
| phone: the short answer is the first thing in the sheet | ok |  |
| on the first screen every saved place has its dot, and no name lies on another | ok | 3 dots, 2 names shown, 0 moved to the left, 1 dot only |
| the purple layer is drawn where nothing is calculated nearby, with its key under the flood line | ok | drawn true, keys {"panel":1,"map":0} |
| on a wide window the key is on the map as well | ok | {"panel":1,"map":0} |
| taking the purple layer away hides it and removes both keys | ok | shown false, keys {"panel":0,"map":0} |
| after leaving: no layer or source of the mode is left | ok |  |
| after leaving: the ordinary map's paint is back | ok |  |
| after leaving: no pin, label or saved-place dot is left, and the flag is off | ok |  |
| after leaving: the view is sound | ok |  |
| in and out twice more: nothing is left behind | ok |  |
| no error was thrown on the page | ok |  |
| the map did not give up | ok | basemapDown, terrainDown, buildingsDown, terrainGaps, flomaktDown |

