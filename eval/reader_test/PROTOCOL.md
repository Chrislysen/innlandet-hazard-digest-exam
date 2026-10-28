# Reader test: protocol (not yet run)

**Status:** materials prepared 2026-10-28. No participant has taken part yet; no results exist. Results are entered in
`responses.csv` only after real sessions.

## Question
Does a reader get the facts of a warning (which municipality, which hazard, which days, which level on each day,
whether the level changes) more accurately and faster from our digest or phone view than from NVE's own text alone,
and does the AI summary help or hurt compared with the template?

## Design
- **Participants:** 8–12 adults who are not on the team, recruited informally (fellow students, family). No personal
  data: each person gets a code P01–P12. No name, age, e-mail or recording is stored. Participation is voluntary and
  can be stopped at any time; tell people this before starting.
- **Within-subjects, counterbalanced:** each participant does the four tasks in `QUESTIONS.md`, each in a different
  condition (`ASSIGNMENT.md`, Latin square), with the task order shuffled per person. With 4, 8 or 12 participants,
  every task appears equally often in every condition.
- **Conditions:** A NVE's official text only · B template digest · C AI digest · D phone view. If the paid AI run is
  not done, run A/B/D with a 3x3 Latin square instead and say so in the report.
- **Materials:** produced by the pipeline for each scenario (`python -m hazard app run`, then the approved digests and
  the app). Condition A shows only the official-text block of the same digest. Nothing is edited by hand.
- **Session (about 10 minutes):** short explanation; one practice task on the green scenario (not scored); four tasks;
  after the last task one open question: "What was confusing?"

## Measures (per task, from `responses.csv`)
| Measure | How |
|---|---|
| Municipality and hazard correct | Q1 against `answer_key.json` |
| Days correct | Q2: every warning day named, no extra day |
| Day–level pairs correct | Q3: share of the key's (day, level) pairs given correctly |
| Level change recognised | Q4 against `level_changes` |
| False reassurance | Q6 answered "yes" (the most serious error) |
| Advice understood | Q5 scored 0/1 by two team members separately; disagreements reported |
| Time | seconds from first look to last answer |
| Confidence | Q7, 1–5 |

## Analysis and honest limits
- Report counts per condition (e.g. "day–level pairs correct: B 34/36"), not only percentages. With 8–12 people this
  is descriptive; no significance test is claimed.
- Participants are not a random sample of Innlandet residents and are likely more used to digital text.
- T3 is synthetic and labelled so on screen; T1, T2 and T4 are real archived NVE warnings.
- The team wrote both the materials and the answer key; the key is generated from the raw data by
  `scripts/make_reader_test.py` (`evaluate.oracle`), not typed by hand.
