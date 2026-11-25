# Map motion: before and after

Written by `scripts/measure_map_motion.mjs` on 2026-11-25 15:05 UTC. Browser: Google Chrome 158.0.8127.37, headless, on
this computer's graphics card: ANGLE (Intel, Intel(R) Graphics (0x00007D67) Direct3D11 vs_5_0 ps_5_0, D3D11). Drawing buffer 2327 x 906 (a 2116 x 957 window at scale 1.1).

"before" is the app with smoothed edges on and MapLibre's own read-back of the ground for every mouse event (`#aa=1&lazy=0`;
smoothed: true). "after" is the app as it is (smoothed: false). 2 rounds, taken in turn, each in a fresh
browser with an empty cache. The street view of Hamar at zoom 16.3, tilted 56 degrees; each drag is 60 mouse moves over
about one second; each wheel zoom is 30 steps.

| What | Variant | Runs | Frames over 33 ms | Long tasks | Longest (ms) | Ground read-backs | Time in read-backs (ms) |
|---|---|---|---|---|---|---|---|
| drags where the tiles are loaded | before | 6 | 9 of 2135 | 0 | 0 | 24 | 439 |
| drags where the tiles are loaded | after | 6 | 0 of 3612 | 0 | 0 | 12 | 71 |
| drags into new ground | before | 12 | 35 of 4376 | 7 | 107 | 60 | 1980 |
| drags into new ground | after | 12 | 0 of 6603 | 0 | 0 | 12 | 82 |
| wheel zoom | before | 4 | 83 of 1382 | 11 | 58 | 96 | 3491 |
| wheel zoom | after | 4 | 0 of 1562 | 0 | 0 | 8 | 24 |

The frame counts are not a screen frame rate: a headless browser draws as fast as it can. A long task is 50 ms or more
in which the page could not answer. The read-backs left (one or two per drag or zoom) are MapLibre's own: it settles the
camera on the ground when a move ends, and a scroll finds its point once.
