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
