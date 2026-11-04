# Live demonstration (5 minutes)

Draft running order. Rehearse with a timer; cut step 5 first if time is short.

## Before the session
- `$env:PYTHONPATH = "src"`; `python -m unittest discover -s tests` (expect 133, 1 skipped).
- `python -m hazard app run`, then read and `approve` each digest (the approval is real, not scripted), then
  `python -m hazard app export` and `python -m hazard app serve --lan`.
- Open the app on the phone and on the laptop. Check the base map loads on the venue network; if not, open
  `#nomap=1` and say so.
- Have `logs/failures.md`, the latest `eval/results/*/summary.md` and `out/demo.html` open in tabs.

## Running order
| Time | Show | Say |
|---|---|---|
| 0:00–0:30 | App on the phone, `#s=hans-2023-08-07&notify=1` | The question: can a staged AI workflow write understandable NO/EN hazard digests without changing the facts, and say "unable to determine" when the data is incomplete? This is archived storm Hans data, clearly labelled, not a live warning. |
| 0:30–1:30 | Tap the notification, then Gran (`#s=gran-2025-10-03`); tap the days | Days and levels come from NVE through code, never from the AI. The level changes yellow, orange, yellow, and the map follows the selected day. |
| 1:30–2:30 | `out/demo.html` | The stages: fetch, normalise with a data-quality guard, AI draft, code checker, a person approves. The agent has no tools and a hard budget; two failures fall back to the template. |
| 2:30–3:15 | Broken feed scenario (`#s=truncated`), then injection (`#s=injection`) | A cut-off download is "unable to determine", never "all clear". Official text that contains instructions is withheld. |
| 3:15–4:30 | `eval/results/*/summary.md`, `logs/failures.md` | Results with denominators: outcome as expected, wrong facts shown, checker misses and over-rejection, agent draft used vs. fallback, cost. One failure end to end (F22): found in a paid run, cause, repair, re-check. |
| 4:30–5:00 | — | Limits: the checker cannot judge meaning (one bad sentence accepted); the AI-vs-template comparison and reader test are small; not an official warning service. |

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
