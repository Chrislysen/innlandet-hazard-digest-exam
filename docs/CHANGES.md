# What changed since Compulsory 2

The exam asks where the system departs from the Compulsory 2 plan. This page lists it.

## Findings and additions
Compulsory 2 is frozen in the public repo at tag
[`compulsory-2`](https://github.com/Chrislysen/innlandet-hazard-digest/tree/compulsory-2). Since then:

- **Evaluation harness** (`python -m hazard eval`): 62 cases: 38 for development (real archived NVE windows
  2018–2025, real windows with a fault added on purpose, fixtures), 14 stress cases written after the repairs
  ([stress tests](../logs/stress/ST1_input_perturbation.md)) and 10 kept back as a held-out set (one held-out window was
  later used by stress cases; this is recorded in the case file). An **independent oracle** reads the raw NVE data
  without the pipeline's own code. A separate set of labelled sentences tests the checker. Every evaluation keeps the
  complete run of every case (`cases.zip`) with SHA-256 hashes (`python -m hazard eval-verify <dir>`).
- **Unable to determine:** missing days, municipalities or files and truncated or malformed payloads give a visibly
  different notice instead of a digest or an all-clear.
- **Findings and repairs** (details in [`logs/failures.md`](../logs/failures.md)):

| | Finding | Status |
|---|---|---|
| F12 | One level stated for days that had different levels | repaired |
| F13 | In replay, a missing middle day silently dropped an orange day | repaired |
| F14 | The checker rejected a correct single-digit day ("4. oktober") as an invented number | repaired |
| F15 | The checker could not reliably tell which colour a free sentence gave to which day | repaired by the contract above |
| F16 | The AI agent ran out of budget on most real windows | repaired (chunked calls, compact input, cap per run); cause confirmed by a paid test |
| F17 | Contradictory official text ("no danger" on an orange day) is shown unaltered | open; the person at approval |
| F18 | The summary check missed numeric dates, level words and cross-language colours | repaired |
| F20 | Evaluation process: held-out sentences executed in dev runs, truncated counts, outputs not kept | repaired; recorded |
| F21 | The app export could serve a mix of two exports | repaired |
| F22 | The checker rejected correct agent text ("jord- og flomskred", a faithful translation of NVE's advice) | repaired; re-checked on the stored agent drafts |
| F23 | The checker accepted text saying the danger is over | repaired: such claims need evidence in NVE's own text |
| F24 | An evaluation read its checker sentences at the end, not the start, of a long run | repaired; the affected summary row is corrected in the log |
| F25 | The checker's word screens were easy to slip past: 31,931 of 96,602 injected mechanical faults accepted | repaired for the known forms; new forms and meaning-level faults still pass (measured) |
| F26 | The advisory AI judge flagged 37 of 100 correct texts, mostly for naming their own municipality | prompt repaired (2 of 100); it now misses more deleted advice; stays advisory |
| F36 | The held-out AI run was answered by a model nobody had chosen (the command did not name one) and stopped after 3 of 10 cases | repaired: the model is named in the code and every evaluation records which model answered; all ten cases then run with Haiku |
| F37 | In a fresh clone the stored evaluation folders did not verify: two text files in each have other line ends than the ones that were hashed | repaired: the check does not compare line ends for those files, a run writes LF, and a test verifies every stored folder in the clones on GitHub |

- **Phone and map view** (`app/`): described in [APP.md](APP.md). Its findings, F27 to F35, are in the failure log.
