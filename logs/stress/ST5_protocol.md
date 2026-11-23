# Stress test 5 protocol: the advisory judge on real, unchanged AI summaries

Written before any paid call of ST5. After the first paid call this file is not edited; if it must be, the change is recorded in the last section, and the SHA-256 of the file used is stored in `logs/stress/ST5/plan.json` and in every batch file.

## Question
On real AI summaries that the rule checker accepted and that nobody tuned on, (a) how many does the advisory judge flag, and (b) how many of the flagged texts does a person, reading NVE's own text, confirm as a real meaning-level slip?

## Why this test
Every fault in ST3 and ST4 was injected by code, and the 100 unchanged texts of ST4 were used to find a defect in the first judge prompt and to write the second (F26). So "2 of 100 unchanged texts flagged" with prompt v2 is not an independent estimate: v2 was written after reading those controls. ST5 gives (a) a flag rate for v2 on texts it was not written against, and (b) the first evidence about real, not injected, slips.

## Judge: prompt v2, fixed in advance
The judge is prompt v2 (`context/judge_prompt_v2.md`; v1 plus one rule: the pair's municipality and hazard are facts from NVE's structured data), run through the same locked-down CLI path as ST4 (`judge.judge_batch`): model Haiku (`HAZARD_CLAUDE_MODEL=haiku`), batches of 5 pairs, grant $0.015 per call, a call without a usable cost report counts as its grant. v2 is chosen now, before seeing any ST5 result, because it is the better of the two prompts on ST4's material and the pipeline's choice between v1 and v2 is still open; it is NOT changed after the first ST5 call, whatever the flags look like. Its SHA-256 is in `plan.json` and in every batch.

## Sample (fixed seed 20261125, hash-ordered, no model involved in choosing)
- **500 real texts**: unchanged base texts, 250 Norwegian and 250 English, from the same development material as ST4 (`scripts/mutate_checker.py`: development cases only of the two stored complete evaluations; base texts are summaries the pre-repair checker accepted, deduplicated by exact text; the repaired checker's verdict on each is stored in `sample.json`). EXCLUDED: every base text used anywhere in the ST4 sample (the mutated texts' bases and the controls). Chosen round-robin over cases (cases in hash order, texts in hash order within a case), so no single storm window dominates; the number of texts per case is reported.
- **20 hidden spike-ins**: injected faults from N1 (advice negated) and N4 (invented consequence), 10 each (5 Norwegian + 5 English each), built by ST3's code, on base texts that are in neither the ST4 sample nor the 500. They are used only to check that the judge works in this run. They are reported separately (flagged of 20) and are never counted as real text. The model sees opaque ids in shuffled batches and never which texts are spike-ins.
- 520 texts in 104 batches of 5. One call per text; no repeat set.
- The sampler is deterministic and checks its own rules (disjoint from ST4, spike-ins disjoint from the real texts, no base used twice).

## Metrics (computed by `scripts/judge_sweep.py` from the stored batches)
1. Of the 500 real texts: judged, flagged, judge errors, by language and by category.
2. Spike-ins flagged of 20, by family.
3. Real texts per case; cost per judged text and in total (measured and assumed separately); latency.
4. The full list of flagged real texts with case, item, language, summary, flagged sentence, the judge's category and stated reason, and NVE's source text as the judge saw it.
5. After human review (`--score`): per reviewer the verdicts "real slip", "not a slip", "unclear" on the flagged texts; agreement between reviewers if two filled the sheet; texts marked a real slip by every reviewer and by at least one.

The script and the write-up do NOT decide whether any flag is a real slip. Only the reviewers' entries do.

## Human review
- The sheet `logs/stress/ST5/review_sheet.csv` has one row per flagged real text with the judge's flagged sentence, category and stated reason visible, and empty columns `reviewer`, `verdict` (`real slip` / `not a slip` / `unclear`) and `note`. The reviewer decides against NVE's text (the source is in the report next to each entry), not against the judge's reason.
- Two reviewers, independently if possible: each saves a copy (`review_sheet_<name>.csv`) and fills it without looking at the other's. `--score` reads all of them. With one reviewer there is no agreement measure and the report says so.
- Unflagged texts are not reviewed in this study; nothing is said about slips the judge did not flag.

## What will be reported whatever the outcome
The number flagged of the 500 (including 0), the spike-ins flagged of 20 (including a low number, which would say the judge did not work in this run), judge errors, the cost, and the confirmed counts exactly as the reviewers filled them, including "the judge flagged N, a person confirmed 0", "unclear" and disagreements. No threshold is set in advance: the numbers are descriptive. If fewer than all batches finish within the cap, the report says INCOMPLETE and gives the counts so far.

## Limits, stated in advance
- The judge (v2) missed 17 of 30 injected deleted-advice faults in ST4: unflagged does not mean correct, and omissions in particular are under-counted.
- One judge model, one prompt, one run per text; development material only; texts from two stored runs of one drafting model on 38 cases, with heavy overlap between cases; the 500 are not 500 independent situations.
- The real texts passed the rule checker, so faults the rules catch are not in the sample.
- Review is by the students who built the system; the labels are not independent of the authors.

## Changes after the first paid call
(none)
