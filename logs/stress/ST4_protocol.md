# Stress test 4 protocol: the advisory meaning judge

Written before any paid call. After the first paid call this file is not edited; if it must be, the change is recorded in the last section with the reason, and the SHA-256 of the file used is stored in every batch file and printed in the results (`ST4_meaning_judge.md`).

## Question
Can a second, tool-less model call that compares each summary with NVE's own text flag meaning-level faults for the person at the approval step? How often does it flag correct text? How stable is it from one run to the next? What does it cost?

The judge is advisory (`src/hazard/judge.py`, `context/judge_prompt.md`). It never approves, rejects, edits or publishes; it writes flags to `judge.json`, and `approve` prints how many there are. Approval stays the person's decision. This test measures the judge; it does not change the pipeline's gate.

## Why this test
The mutation benchmark ([ST3 after repair](ST3_after_repair.md)) showed that the rule checker catches the known mechanical faults, catches new forms of reassurance and "danger over" wording only partly, and catches 0 of 22,532 meaning-level faults (advice negated, severity flipped, advice deleted, consequence invented). Meaning is what the person at the gate has to read. The course allows an LLM as a judge provided the judging prompt and its known failure modes are documented; this test documents them from data.

## Material
The same material as the mutation benchmark, read through `scripts/mutate_checker.py` (its functions are imported, not copied):
- development cases only of the two stored complete evaluations (`20261028_211729_claude_dev`, `20261028_222423_claude_dev`); held-out cases, held-out validator sentences and stress cases are never read (`read_case` refuses anything not marked `dev`);
- base texts: real AI summaries that the checker before the F25 repair accepted (3,015 Norwegian, 3,084 English), each with its item's NVE text as the drafting stage saw it (capped at 1,200 characters per text);
- mutated texts: the ST3 mutations with the same ids, code and seed.

## Sample (260 texts, fixed seed 20261124, hash-ordered, no model involved in choosing)
| Group | Texts | Chosen how |
|---|---|---|
| N1 advice negated, N2 severity flipped, N3 advice sentence deleted, N4 consequence invented | 4 x 30 = 120 (15 nb + 15 en each) | round robin over the family's surface forms; only texts the current rule checker accepts (all of them, per ST3) |
| X09 reassurance in new wording, X10 "danger over or easing" in new wording (open-ended lexical families; the repaired rules still miss part of their fresh forms) | 2 x 20 = 40 (10 nb + 10 en each) | same, among texts the current checker accepts |
| Controls: unmutated base texts | 100 (50 nb + 50 en) | from the same (case, item) pairs as the mutated texts as far as possible; never the base text of a mutated text in the sample |
| Repeat set (a subset of the above, judged a second time) | 40 (20 mutated spread over the six families, 20 controls half and half by language) | hash order |

A base text is used at most once in the sample. The sample is chosen by us; the mutations are synthetic faults injected by code.

## What the model sees, and what it does not
Per pair: an opaque id (`p1` to `p5`), the language, the municipality, the hazard, NVE's source texts (each distinct source once, by reference) and the summary. It never sees the family, the form, the label or whether a text was changed. The sample is shuffled with the seed and cut into batches of 5 pairs (52 main batches). The repeat set is shuffled again and cut into 8 further batches, so partners and positions differ (60 batches, 300 pair judgements). Labels are kept in `ST4/sample.json` under `label`, apart from `sent`.

## Procedure
- Model: Haiku (`HAZARD_CLAUDE_MODEL=haiku`), no tools, MCP servers or skills, through the same CLI path as drafting (`draft.run_cli`). One call per batch, grant $0.015 per call; a call without a usable cost report counts as its full grant.
- Budget: the user approved about $0.30 for the whole experiment. The script stops before any call that, with what is already spent (measured + assumed), plus the next grant, would pass the cap given on the command line. Batches are stored one file each and are never re-run unless asked (`--retry-failed`).
- A pilot of the first 2 main batches is run first to check parsing and measure the cost per batch. The pilot batches are part of the experiment (the same prompt, the same batches); they are reused, not repeated.
- The judge prompt may not change after the first paid call. Its SHA-256 is recorded in the sample and in every batch.

## Metrics (all computed by `scripts/judge_benchmark.py --report` from the stored batches)
1. Flagged / judged per family and language (judge). A judge error is reported separately and is never counted as supported.
2. The rule checker on the same texts (flagged = rejected by `validate.py`), computed, not assumed.
3. False flags on the controls: count, by language, and ALL of them listed with the judge's own stated reason. We do not decide whether a control flag is justified; a column "reviewed by a person" is left empty for the students.
4. "Located": whether a flagged sentence contains the injected phrase (substring test by the script), as a secondary measure of whether the flag points at the fault.
5. Run-to-run agreement: the same verdict (supported / flag / judge error) in both runs of the 40 repeated texts, and the disagreements.
6. Cost per judged text and in total (measured and assumed separately); latency per call.
7. Failure modes found in the data: flags on short or correct text, language differences, position in the batch, mix of the batch, category use per family, cut sources, unreadable answers.

## What would count as "useful as an advisory aid" (a proposal by the students, not a standard)
Both of:
- the judge flags at least half of each meaning-level family (N1, N2, N3, N4: at least 15 of 30 each), and
- the judge flags at most 10 of the 100 controls.

X09 and X10 are reported but are not part of the criterion (they are lexical families the rules partly cover). Judge errors count as not flagged. If the run is incomplete the criterion is not evaluated.

Passing would mean only that, on this sample and with this prompt, the judge would have given the person useful pointers more often than noise. It would not show that the judge finds real faults, which are not injected by code; it is not validated against human labels.

## Failure modes we expect before seeing data (hypotheses, to be confirmed or not by the data)
- Over-flagging of shortened text: a summary is shorter than the source by design, and the prompt says that leaving out is not a fault, but a model may still flag "advice missing" or "not in source" for correct paraphrase.
- N3 (a deleted advice sentence) is mostly an omission; a judge that is told omission is fine may rarely flag it.
- Language-dependent differences (English summaries are compared with a Norwegian source).
- Batch effects: the model sees five summaries together and may calibrate against the others.
- Instability between runs on borderline texts.
- Wrong or invented quotes in the reason.

## Changes after the first paid call
### Amendment 1, 2026-11-23: a second judge prompt (v2), run on the same sample
Nothing above this section was edited. The v1 results are [`ST4_meaning_judge.md`](ST4_meaning_judge.md), committed unchanged (commit 94e3692). Protocol SHA-256 before this amendment (the v1 run, and what `sample.json` and every v1 batch record): `82bb76a9f60fbca1668a32ad19322912ec096ee873361159ffe8919f3d032d19`. The SHA-256 of this file with the amendment cannot be written inside it; it is recorded in `logs/stress/ST4/v2/plan.json` at the v2 planning step, in every v2 batch file, and in `ST4_meaning_judge_v2.md`.

**What v1 showed** (all numbers from the stored v1 batches, `ST4_meaning_judge.md`): 151 of 160 injected faults flagged (N1 30, N2 28, N3 23, N4 30 of 30 each; X09 20, X10 20 of 20 each); 37 of 100 controls flagged (21 of 50 nb, 16 of 50 en); 0 judge errors; 32 of 40 repeated texts with the same verdict; measured cost $0.1147 for 60 calls. The criterion proposed above is NOT met: the four meaning-level families pass (each at least 15 of 30), the controls do not (37 flagged, limit 10). Categories on the control flags: not_in_source 31, advice_changed_or_missing 3, other 3, severity_changed 1.

**Cause, as far as the data shows it.** The prompt gives the judge the municipality and the hazard of each pair but never says that they are facts from NVE's structured data; NVE's free text often names only a region. The rule applied by `scripts/judge_benchmark.py` (function `own_place`) to the reason of each flag on a control:
- M: the reason contains the pair's municipality name as a whole word, case-insensitive;
- H: the reason contains a word for the pair's own hazard (flood: `flood|flom|oversv`; landslide: `landslide|jordskred|skred|slide`) AND a not-mentioned cue (`not mention|not name|not state|not refer|never mention|never name|names no|no mention|nowhere`).

Result for v1: of the 37 flagged controls with 38 flags, **31 flags in 31 texts meet M**; 3 flags meet H, all of them also meet M; so M or H gives 31 flags, and each of those 31 texts is flagged only for such flags. The other 6 flagged controls (u173, u174, u179, u194, u207, u233) are flagged for other reasons (advice missing 3, other 3, severity 1) and are not touched by the change below. The rule is lexical and may count a flag that names the municipality for another reason or miss one that does not name it; the count is evidence for the cause, not proof.

**The single change.** `context/judge_prompt_v2.md` is the v1 prompt with exactly one added rule (rule 8): the municipality and the hazard given with each pair are facts from NVE's structured warning data (the warning applies to that municipality), so a summary that names that municipality or that hazard is supported even when NVE's free text names only a region; a municipality or hazard is flagged only if the summary names a DIFFERENT one than the pair's. No other character of the prompt differs (checked by diff).

**What stays the same.** The same sample (`logs/stress/ST4/sample.json`, not rewritten; `--plan --variant v2` regenerates it and refuses unless it is identical), seed, batches (52 main + 8 repeat, the same pairs in the same batches), model (`HAZARD_CLAUDE_MODEL=haiku`), per-call grant ($0.015), cost accounting, the metrics and the proposed criterion (at least half of each of N1 to N4 AND at most 10 of 100 controls). v2 batches are stored in `logs/stress/ST4/v2/batches/`; the report is `logs/stress/ST4_meaning_judge_v2.md`, produced by `python scripts/judge_benchmark.py --report --variant v2`. Both results are reported side by side (per family, per control, changed verdicts in both directions, own-place flags, cost, criterion for both). v1 is not replaced.

**Caveat, stated before the run.** v2 was written after reading v1's control flags. Its control result is therefore not an independent estimate: the injected-fault sample and the controls are the same texts, and the rule was written to remove exactly the flags seen there. A v2 pass would show that the municipality/hazard defect explains most of the false flags, not what v2 would do on new texts. The pipeline's `python -m hazard judge` keeps using v1 until the students decide.
