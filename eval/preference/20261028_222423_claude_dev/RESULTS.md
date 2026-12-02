# Quick preference test, results (20261028_222423_claude_dev)

Respondents: 10. Protocol: `eval/preference/PROTOCOL.md`.

| Example | Warning | AI's version | Template's version | Like gode | No answer |
|---|---|---|---|---|---|
| 1 | 3433-flood | 10 | 0 | 0 | 0 |
| 2 | 3447-landslide | 10 | 0 | 0 | 0 |
| 3 | 3454-landslide | 7 | 3 | 0 | 0 |
| 4 | 3435-landslide | 10 | 0 | 0 | 0 |
| 5 | 3449-landslide | 8 | 2 | 0 | 0 |
| 6 | 3454-landslide | 8 | 2 | 0 | 0 |
| Total | | 53 | 7 | 0 | 0 |

Respondents by what they chose (examples with the AI's version minus examples with the template's):

- Lean to the AI's version: 8
- Lean to the template's version: 0
- Neither (difference zero, left out of the test): 2

Exact two-sided sign test over the 8 respondents who lean one way or the other: p = 0.0078 (1/128).

**Verdict: AI version preferred.**

Protocol file: its SHA-256 equals the one in plan.json.

Respondents who wrote a free-text answer: 2 (not printed here).

Limits:

- Preference is not correctness. Respondents do not compare a summary with NVE's text; whether AI summaries change NVE's meaning is tested elsewhere (ST3, ST4, ST5).
- The template sentence is the same in every example, so it can be recognised after the first one.
- Six examples from one stored run, and respondents the authors know: a small convenience sample.
