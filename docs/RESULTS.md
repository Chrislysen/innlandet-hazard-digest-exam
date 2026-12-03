# Results

Every number here comes from a result file in the repository; the link beside it is the file. The short version is in the [README](../README.md). What failed on the way is in [`logs/failures.md`](../logs/failures.md).

## Results so far
Development set, template backend, run on 2 Dec 2026 on the submitted code: commit `69fc1aa`, no uncommitted changes
([`eval/results/20261202_154205_template_dev`](../eval/results/20261202_154205_template_dev/summary.md)):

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

The run of 23 Nov 2026 (commit `1fe4726`, [`eval/results/20261123_201420_template_dev`](../eval/results/20261123_201420_template_dev/summary.md))
is kept and gave the same counts.

The checker sentences are development sentences, and many were written after the failure they test (F22, F23, F25).
A perfect score on them says little, which the next test showed.

**Stress cases** (14 cases, template backend, run on 2 Dec 2026 on the submitted code: commit `69fc1aa`, no uncommitted
changes, [`eval/results/20261202_161733_template_stress`](../eval/results/20261202_161733_template_stress/summary.md);
the cases and what they test are in [`logs/stress/ST1_input_perturbation.md`](../logs/stress/ST1_input_perturbation.md) and
[`logs/stress/ST2_dependency_failure.md`](../logs/stress/ST2_dependency_failure.md)):

| Measure | Result |
|---|---|
| Outcome as expected | 14/14 |
| False all-clear (should be 0) | 0/14 |
| Incomplete or invalid input reported as "unable to determine" | 11/11 |
| Valid input wrongly rejected | 0/3 |
| Wrong, missing, extra, duplicate or mislabelled facts shown in digest.md and digest.html (should be 0) | 0/53 each |
| Official text withheld exactly when expected | 14/14 |
| Approved or published after the run (observed) | 0/14 |

The older stress evidence is the replay of the same fault inputs through six versions of the code, made on 28 Oct 2026
([`logs/stress/replay/`](../logs/stress/replay/matrix.md)): the first version handled 5 of 23 cases and the current one 23
of 23. Its "current" version is commit `27c5c35`, not the submitted code. A run of the 14 stress cases on 28 Oct 2026
(`eval/results/20261028_203608_template_stress`, commit `b5950d7`, with uncommitted changes) also had 14/14 outcomes as expected.
The 14 stress cases were written by the people who wrote the repairs, so they show that the repairs hold for these inputs
and not that other faults are handled.

**The checker attacked by code** ([before](../logs/stress/ST3_checker_mutation.md),
[after repair](../logs/stress/ST3_after_repair.md), `python scripts/mutate_checker.py`): 119,134 faults injected into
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

**An advisory AI judge for meaning** ([protocol](../logs/stress/ST4_protocol.md), [first prompt](../logs/stress/ST4_meaning_judge.md),
[second prompt](../logs/stress/ST4_meaning_judge_v2.md); Haiku, $0.21 in total): a second, tool-less model call compares each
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

**The judge on real, unchanged AI text** ([protocol](../logs/stress/ST5_protocol.md),
[results](../logs/stress/ST5_real_text_sweep.md), $0.15): 500 real summaries that the rule checker accepts and that were
in neither judge test, with 20 hidden injected faults as a check that the judge was working (20 of 20 flagged). The
judge flagged 26 of the 500 (17 Norwegian, 9 English), mostly as a changed degree of certainty or a condition attached
to the wrong thing ("will rise" written as "may rise"; a snow-depth condition NVE gives for slush flows applied to all
slopes). Whether these are real slips is for people to decide:
[`logs/stress/ST5/review_sheet.csv`](../logs/stress/ST5/review_sheet.csv) has every flagged text with NVE's source and
empty reviewer columns (**0 of 26 reviewed so far**; score with `python scripts/judge_sweep.py --score`). Unflagged
does not mean correct: this judge missed 17 of 30 deleted-advice faults in the test above.

**AI backend** (Haiku, all 38 development cases, full per-case evidence kept):

| Measure | First run, before F22 repair | Second run, after F22 repair |
|---|---|---|
| Result folder | [`20261028_211729_claude_dev`](../eval/results/20261028_211729_claude_dev/summary.md) | [`20261028_222423_claude_dev`](../eval/results/20261028_222423_claude_dev/summary.md) |
| Outcome as expected | 38/38 | 38/38 |
| Wrong facts shown (md and html) | 0/2023 | 0/2023 |
| Agent draft used (of digest cases) | 17/29 | 23/29 |
| Draft accepted on the first attempt | 7/29 | 16/29 |
| Fell back to the template | 12/29 | 6/29 |
| Cost (measured) | $0.51 | $0.50 |

Re-checking the drafts the agent already wrote against the current checker (free, `scripts/recheck_attempts.py`)
gives an acceptable agent draft in 27/28 and 26/29 cases. In the first run one of the 29 digest cases has no stored agent
draft (`real-2023-08-07`: the first call failed at chunk 2 of 7 with `error_max_structured_output_retries`, and the run fell
back to the template), which is why the first run's re-check counts 28; the second run's counts 29. That is a re-check of stored
text, not a new run. An earlier
Sonnet test on two large windows ($0.12) confirmed the budget cause of F16. The checker rows printed in the second
run's own summary are wrong because of F24; see [`logs/failures.md`](../logs/failures.md).

**Quick preference test** (2 Dec 2026; [protocol](../eval/preference/PROTOCOL.md), fixed and hashed before any answer in commit
`2e10a0b`; [results and limits](../eval/preference/20261028_222423_claude_dev/RESULTS.md)): six old warnings, each shown with the
AI's text and with the template's, and one question, which is better. Ten respondents answered on 2 Dec 2026 between 14:51 and
15:00. The AI's version was chosen in 53 of 60 choices (10, 10, 7, 10, 8 and 8 of 10 in the six examples), the template's in 7 of
60, "Like gode" (equally good) in 0. Of the ten respondents, 8 chose the AI's version more often, 0 the template's, and 2 neither
(both chose A in all six examples, which gives three and three). Exact two-sided sign test over the 8: p = 0.0078 (1/128). Under
the reading rule fixed in the protocol the verdict is "AI version preferred".

- This is a preference, not a measure of correctness: respondents did not compare a summary with NVE's text.
- The template sentence is the same in every example, so it can be recognised after the first one.
- Six examples from one stored run, and ten respondents who were fellow students and friends or family of the authors, all outside the project team and asked by the authors: a small convenience sample. The protocol fixed no
  number of respondents in advance, and all ten answered within nine minutes.
- Each picture shows both the Norwegian and the English text, so the test does not say which language was read.
- The answers file (`responses.csv`) was copied from the ten individual responses shown in the form, because the form's own CSV
  download did not complete; its times are to the minute.
- The answers file and the answer key (`KEY.json`) are kept by the authors and are not in the public repository. The result
  folder has `respondent_counts.csv` instead: for each respondent, how many times the AI's version, the template's version and
  "Like gode" were chosen, with no times and no comments. These counts are already scored with the key, so they cannot be
  checked against the answers there. `python scripts/score_preference.py --counts <that file>` computes the totals, the
  leaning and the sign test again from them and compares them with the stored `results.json`.

**Not done yet:** the blind rating of the two texts by people with a rating sheet (`scripts/make_comparison_sheet.py`, protocol
in [`eval/compare/PROTOCOL.md`](../eval/compare/PROTOCOL.md), proposed and not yet agreed; no ratings) and the small reader test
([`eval/reader_test/`](../eval/reader_test/PROTOCOL.md), no participants). Facts are equally correct with both texts. Whether the
AI's text is more useful to a reader is not measured.

## Held-out set (2 Dec 2026)
Template backend: commit `b615d6a`, no uncommitted changes
([`eval/results/20261202_123945_template_heldout`](../eval/results/20261202_123945_template_heldout/summary.md)).
AI backend: Haiku 5.5, commit `b0b402b`, which has the same pipeline code
([`eval/results/20261202_132618_claude_heldout`](../eval/results/20261202_132618_claude_heldout/summary.md)).

| Measure | Template | AI (Haiku 5.5) |
|---|---|---|
| Outcome as expected | 10/10 | 10/10 |
| False all-clear (should be 0) | 0/9 | 0/9 |
| Incomplete or invalid input reported as "unable to determine" | 2/2 | 2/2 |
| Valid input wrongly rejected | 0/8 | 0/8 |
| Wrong, missing, extra, duplicate or mislabelled facts shown in digest.md and digest.html (should be 0) | 0/333 each | 0/333 each |
| Official text withheld exactly when expected | 10/10 | 10/10 |
| AI draft passed the checker at the first attempt | n/a | 5/7 |
| AI draft used, after at most one repair attempt | n/a | 7/7 |
| Fell back to the template | n/a | 0/7 |
| Checker: bad sentence accepted | 2/4 | 2/4 |
| Checker: good sentence rejected | 1/2 | 1/2 |
| Cost (USD) | 0 | 0.11 |

- The facts held: seven real windows (2019 to 2025), two broken inputs and one injection case came out as expected.
- The checker judged three of the six held-out sentences wrongly. It accepted a sentence that plays down an orange
  warning and one with advice that is not in the source; both are meaning-level faults of the kind stress test 3 showed
  that rules do not catch. It rejected a correct paraphrase because the text did not contain the word for the hazard.
- It is a weaker unseen test than planned, in four ways that were recorded before the run (F20, F25, `eval/cases.json`):
  development runs executed the six held-out sentences internally until 28 Oct, although nobody looked at those results;
  their text was seen during the F25 repair; two of the ten cases (`real-2025-10-10`, `heldout-injection-advice`) use a
  window that four stress cases were built on; and the two held-out fault cases (`heldout-fractional-level`,
  `heldout-missing-file`) put a new fault into inputs that development cases also use (`window_also_used_by`).
- With the AI backend the facts held in the same way, and the AI's text was used in all seven cases that have a
  warning. Two first drafts were rejected by the checker and passed after the one repair attempt. In window 2024-09-03,
  9 of the Norwegian summaries did not name the hazard. In window 2024-09-09, 36 summaries did not name the hazard (24
  Norwegian, 12 English) and 8 named days ("the coming days"), which may only stand in the facts line. The counts are
  the checker's problem lines in `attempts/attempt_1.json` of the two cases, inside the folder's `cases.zip`.
- A first AI run the same day was answered by Opus 5.5 and not by Haiku, because the command did not name the model.
  It stopped at the total cap after 3 of 10 cases ($0.47): 3 of 3 outcomes as expected, 0 of 115 facts wrong, and 1 of
  3 fell back to the template when a call went over its share of the cap
  ([`eval/results/20261202_131801_claude_heldout`](../eval/results/20261202_131801_claude_heldout/summary.md)). Those
  three cases were then run again with Haiku, so they have been run twice with an AI backend. Both folders are kept;
  the cause and the repair are in F36.

## The run in the recorded presentation (26 Nov 2026)
The AI backend was run live on an archived situation (Gran, 3 to 5 October 2025). The checker rejected the first draft
because the text for Gran did not name the hazard, the one repair attempt passed, and a person approved the digest
(0.003 USD). The same case was run three times that day: two first drafts were rejected for this reason and one was
accepted. The run directories and what they show are in [`logs/demo/2026-11-26/`](../logs/demo/2026-11-26/README.md).

Both digests approved that day had summaries that left out parts of NVE's advice (the checker does not test whether
advice is complete). On 2 Dec 2026 this met the students' abandonment criterion (F40): AI-written summaries are stopped
for the rest of the prototype and both digests were withdrawn by hand. The folders in `logs/demo/2026-11-26/` stay as the
record. None of the results in this file is changed by this.

## Regression case, reported on its own: a name that does not belong to its id (3 Dec 2026)

This case is not part of any count above. The 62 evaluation cases, the 23 inputs of the replay and the stored evaluations
are unchanged. Records: [`logs/stress/F41/`](../logs/stress/F41/README.md); failure log F41.

The input is the case `data/cases/real/2025-10-03` with one value changed: the flood file names municipality 3446 "Hamar"
instead of "Gran". The id and the three flood warnings under it stay Gran's. With Sør-Aurdal's landslide day the input
holds four facts.

| | Code of commit `115e32d` | Repaired code |
|---|---|---|
| Outcome of the template run | digest, waiting for approval | "unable to determine", nothing drafted |
| What both rendered files show | Gran's three flood days under the heading "Hamar" | the notice and the reason: 3446 named 'Hamar', expected 'Gran' |
| Evaluation of the output of the older code, `digest.md` and `digest.html` each | 4 of 4 facts correct, 0 errors | 1 of 4 correct; 3 extra, 3 missing, 1 wrong heading maximum |
| Approval of the older run | approved (in a temporary folder, by the script) | halted, nothing published |
| App export of the older run | status `approved`, id 3446 with the name "Hamar" | status `failed`, no warning exported |

The counts of the stored evaluations compared days and levels per municipality id; they did not cover the name in the
heading. With the repaired evaluation, which matches a heading to an id with the reference list of municipalities, the
development and the stress evaluation were run again on 3 Dec with the template backend
([`logs/stress/F41/evaluations/`](../logs/stress/F41/evaluations/)): 38 of 38 and 14 of 14 outcomes as expected, and 0 wrong
of 2,023 and of 53 shown facts in each file. Case by case, the outcomes and the shown facts equal those of the stored
evaluations of 2 Dec (`tests/test_name_id.py`, `StoredRerunTests`). The input check and the evaluation read the same
reference list, so a wrong list escapes both.

Second part, the same day ([`logs/stress/F41/unknown_id/`](../logs/stress/F41/unknown_id/)): the real all-green window
`data/cases/real/2025-06-10` (all 46 municipalities green) with one more entry under the id 3499, which no municipality
has. Not part of any count above either.

| Extra entry | Code of commit `1ba5b74` | Repaired code |
|---|---|---|
| none (the window as stored) | all-clear, waiting for approval | all-clear, waiting for approval |
| green, with a name | "unable to determine" | "unable to determine" |
| green, key "Name" missing | all-clear, waiting for approval | "unable to determine", nothing drafted |
| green, name null | all-clear, waiting for approval | "unable to determine", nothing drafted |
| one yellow day, with a name | "unable to determine" | "unable to determine" |
| one yellow day, key "Name" missing | "unable to determine" | "unable to determine" |
| one yellow day, name null | `failed` after one draft call, no digest, no notice | "unable to determine", nothing drafted |

After this change the development and the stress evaluation were run again in a fresh clone, as the test workflow runs
them: 38 of 38 and 14 of 14 outcomes as expected, and 0 wrong of 2,023 and of 53 shown facts in each file. These two
runs were not stored.
