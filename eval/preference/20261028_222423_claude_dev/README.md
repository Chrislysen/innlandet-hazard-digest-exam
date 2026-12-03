# Preference test of 2 December 2026: what is in this folder

Protocol: [`../PROTOCOL.md`](../PROTOCOL.md). Result and limits: [`RESULTS.md`](RESULTS.md).

| File | What it is |
|---|---|
| `FORM.md`, `pages/`, `varsel_1.png` to `varsel_6.png` | the form text and the six pictures shown to the respondents |
| `plan.json` | what was sampled (run, seed, cases and warnings) and the hash of the protocol |
| `RESULTS.md`, `results.json` | the result as `scripts/score_preference.py` wrote it on 2 Dec 2026 |
| `respondent_counts.csv` | one line per respondent: in how many of the six examples that respondent chose the AI's version, the template's version or "Like gode", or gave no answer |

## What is not in the public repository

`KEY.json` (which of A and B is the AI's version in each example) and `responses.csv` (the answers, with the time of each
and the respondents' written comments). The authors keep both. They are in no commit of the public repository.

## The counts per respondent are already scored

`respondent_counts.csv` was written on 3 Dec 2026 by `scripts/score_preference.py` from the key and the answers. The
same run gave `RESULTS.md` and `results.json` again, byte for byte. The file has no times, no comments and no single
choice. Its lines are sorted by the counts, not in the order the answers arrived, and the labels R01 to R10 only number
the lines.

To compute the reported numbers again from it:

```
python scripts/score_preference.py --counts eval/preference/20261028_222423_claude_dev/respondent_counts.csv
```

This gives the totals (53, 7 and 0 of 60 choices), the number of respondents who lean to the AI's version, to the
template's version or to neither (8, 0 and 2), the exact two-sided sign test (p = 1/128) and the verdict, and it compares
them with `results.json`. It reads neither the key nor the answers.

What this cannot show is that the counts were scored correctly from the answers: that needs the key and the answers.
The scoring code itself is tested with a made-up key and made-up answers in `tests/test_preference.py`.
