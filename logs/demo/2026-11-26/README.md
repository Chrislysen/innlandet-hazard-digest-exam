# Runs from the recording of the presentation (26 Nov 2026)

**Note, 2 Dec 2026:** both approved digests of these runs (`run_20261126_141150_610473` and `run_20261126_144918_414067`)
were withdrawn on 2 Dec 2026 under the students' abandonment criterion (`logs/failures.md`, F40): on the authors' machine
the digests and their run folders were moved out of `out/`. This folder stays as the record of the demonstration, and
nothing below it was changed.

The three run directories here were written by the pipeline while the demonstration was being recorded. They are
copied unchanged from `out/`, which is not in the repository. Each one is the same archived situation, NVE's warnings
for 3 to 5 October 2025 (`data/cases/real/2025-10-03`), run with the AI backend:

    python -m hazard run --backend claude --source-dir data/cases/real/2025-10-03

Two warnings pass the level filter: flood in Gran (yellow, orange, yellow over the three days) and landslide in
Sør-Aurdal (yellow on 4 October). The times below are the computer's local time.

| Run directory | First draft | Second draft | After the run | Cost (USD) |
|---|---|---|---|---|
| `run_20261126_141150_610473` | rejected by the checker, 3 problems | accepted | approved by a person 14:12:14 | 0.0029 |
| `run_20261126_141507_606517` | accepted | not needed | left pending, never approved | 0.0010 |
| `run_20261126_144918_414067` (the run in the video) | rejected by the checker, 2 problems | accepted | approved by a person 14:50:19 | 0.0030 |

## What the checker rejected
- The problem was of one kind each time: a summary did not name its hazard. First run: `3446-flood.text_nb: does not
  mention the hazard (flood)`, the same for `text_en`, and `3449-landslide.text_nb: does not mention the hazard
  (landslide)`. The run in the video: the two lines for Gran.
- The rejected text for Gran described rising water in the rivers and gave advice, without the word "flom" or "flood".
  The checker's lines were sent back to the model once (`feedback` in `attempt_2.json`). The second draft opened with
  the flood warning and was accepted.
- Same input, three runs: two first drafts rejected, one accepted.

## What the checker did not test
NVE's advice for Gran has four parts for residents: stay updated, move valuables away from exposed places, clear
culverts and other waterways, and keep away from rivers and streams with high water flow. In the run in the video the
rejected draft left out moving valuables, and the accepted draft left out clearing culverts. In the first approved run
(`run_20261126_141150_610473`) the accepted summary for Gran also left out moving valuables. The checker does not test
whether advice is complete (stress test 3, the family "advice sentence deleted").

NVE's advice for Sør-Aurdal (landslide) says to stay updated and follow the weather radar, to keep away from steep
slopes and from streams and river channels with high water flow, and to keep culverts and other waterways clear. In the
first approved run the accepted summary has this advice except following the weather radar. In the run in the video the
accepted summary leaves out "stay updated" and tells readers to keep away from steep slopes only; its description of the
danger does name streams and river channels with high water flow, and it has the advice on culverts. The checker does
not test this either. The person who approved each digest had NVE's full text under the summary.

## Where to look
- `log.json`: `attempts` (problems, cost, model), `status`, `approved_at`.
- `attempts/attempt_N.json`: `entries` (the drafted texts), `problems`, `feedback`, `call_log`.
- `digest.md` and `digest.html`: what the person read before approving.

`docs/DEMO.md` says not to run the AI backend live in a demonstration. In the recording it was run live, on this
archived case.
