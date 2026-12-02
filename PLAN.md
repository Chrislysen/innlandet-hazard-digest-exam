# Plan for Compulsory 2: Innlandet Hazard Digest (KIUA-2003)

Written for Compulsory 2 (28 Oct 2026) and kept as a record of that stage. The exam plan is [`EXAM_PLAN.md`](EXAM_PLAN.md).

**Problem:** Natural-hazard warnings (flood, landslide) for Innlandet are published as machine-readable
data by NVE/Varsom, written for specialists. NVE also publishes English texts, but they can differ from the Norwegian ones. Nothing
filters them to Innlandet in plain language per municipality.
**Workflow:** fetch official warnings -> normalise -> agent drafts plain-language NO+EN summary -> code checks the structured facts, numbers, dates and links
against the source (it cannot judge sentence meaning) -> human reads and approves -> publish.
**Constraints met:** public data only (no personal data); official open API (no scraping); Innlandet municipalities only.

## Pipeline (stages)
| # | Stage | Kind | Runs unattended |
|---|-------|------|-----------------|
| 1 | `fetch`     | code (tools: network, files) | yes |
| 2 | `normalize` | code (filter county 34, level>=2, aggregate) | yes |
| 3 | `draft`     | LLM agent (headless, no tools, budget-capped) or deterministic template | yes |
| 4 | `validate`  | code: schema, exact-match of facts, completeness, anti-hallucination, injection scan | yes |
| 5 | `gate`      | human approval before anything is published | NO (by design) |

If stage 2 finds nothing to warn about, stage 3 is skipped (deterministic all-clear): saves cost, removes a failure mode.

## Compulsory 2 checklist (PDF section 2)
### Report (3-4 pages, English, NeurIPS preprint template, `\usepackage[preprint]{neurips_2025}`, no checklist section)
- [x] Problem description (need, who, what the workflow produces)
- [x] Definition of success (checkable)
- [x] Architecture (context the agent gets, stages/subagents, which parts run unattended)
- [x] Schedule (milestones working backwards from the demo, weeks 46-47)
- [x] Risk assessment (what fails + what we do)
- [x] Repository link
- [x] Appendix: prompt logs (max 2 pages)
- [x] Appendix: meeting reports (Meeting 01 held 2026-10-28; see `logs/meetings/`)
### Walking skeleton
- [x] One path runs end to end: real input -> harness -> checkable output (live NVE run verified 2026-10-28)
- [x] README that lets anyone reproduce the run
- [x] Context files the harness uses are in the repo (`context/`)
- [x] Public repo: https://github.com/Chrislysen/innlandet-hazard-digest
### Technical minimum (all four)
- [x] Input -> output whose correctness can be checked (validate.py)
- [x] More than one stage
- [x] Uses tools (network, files, shell/CLI)
- [x] At least one part runs automatically

## Constraints checklist (PDF section 1)
- [x] No personal data (only public hazard warnings + municipality names)
- [x] Official API, no scraping; complete official warning text is reproduced unaltered with attribution, as NVE requests, and nothing beyond the warning fields is fetched
- [x] Fits Innlandet (Norwegian source language, Innlandet municipalities, NO+EN output)

## Built in from day 1 for the exam (PDF section 3)
- Safe operation: tool-less agent, budget cap, secrets only via env, kill switch (`KILL` file + failure streak), human gate.
- Stress tests (pick 2): **input perturbation** (prompt injection in warning text) + **dependency failure** (API outage / bad data).
- Failure log: `logs/failures.md` (F1-F10 on 28 Oct, all repaired) and `logs/successes.md`.
- Meeting reports: `logs/meetings/` — need >=8 by the exam. Prompt logs: `logs/prompts.md`.

## Schedule (working backwards)
- Compulsory 2 deadline: 30 Oct 2026 12:00
- Weeks 46-47 (9-22 Nov 2026): live demo — rehearse one week before
- 3 Dec 2026 11:59: white paper via Wiseflow, repo tagged `exam`
- After C2: eval harness + test set -> stress tests + repairs -> safe-operation evidence -> white paper

## Exam: map view (verified data sources, 2026-10-28)
- NVE flood zones: `https://kart.nve.no/enterprise/rest/services/Flomsoner2/MapServer` (no key, GeoJSON). Hamar mapped May 2025 (20/200/1000-year, with and without climate allowance; NVE report 2025/03). Also Stange, Ringsaker, Lillehammer, Gjøvik, Elverum, Kongsvinger. Not Otta (corrected on 24 Nov: NVE has calculated flood areas there in other layers, see F27 in `logs/failures.md`).
- Mjøsa water level: NVE HydAPI station 2.101.0 "Hamar (Mjøsa)", parameter 1000 (key in `.env`). 28 Oct 2026 16:00 UTC: 122.94 m; Aug 2023 daily peak 125.14 m (13 Aug). Height datum of HydAPI vs flood zones (NN2000) still to confirm.
- Terrain: Terrarium elevation tiles (no key). Base map: Kartverket topo WMTS cache (no key).
- Open: NVE's official mapping from warning level to return period is NOT yet confirmed; do not link warning colours to flood zones until it is.
