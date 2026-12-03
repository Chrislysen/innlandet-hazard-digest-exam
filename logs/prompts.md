# Working with the coding assistants

These entries trace decisions that changed the project. Passages marked *excerpt* preserve the original wording. The rest are edited summaries of what we asked, how the assistants responded and what we checked. In this log, *I* refers to the student who sent the prompts.

## P1 — Choosing a data source

I asked the assistant to suggest a project for Innlandet by looking for “sources and APIs that we could work on” (student excerpt, `60589be`). It checked the websites of Hamar Municipality and Innlandet County, and tested APIs from NVE, MET Norway and Entur. We chose NVE's flood and landslide warnings because each record gave us a date, warning level and municipality that we could check against the digest. Hamar was the only municipal website we examined.

## P2 — What the drafting model may say

Our runtime prompt includes the instruction “If you cannot state something from the item, leave it out. Never guess.” The excerpt comes from `context/system_prompt.md`. The model explains the situation and official advice in Norwegian and English. Code supplies the dates, colours and levels. In a test, we embedded an instruction to change the level in the warning text. The model ignored it.

## P3 — Checking the assistant's claims against a run

The assistant said that passing `--tools ""` disabled tools. The startup log still listed MCP tools. We tightened the configuration and checked the startup log again (F1). We also corrected a test that expected 46 entries. The statistic counted both hazards for each municipality, giving 92.

One evaluation command supplied by the assistant omitted the model name. It estimated a cost of 10 to 30 cents. Opus answered and three cases cost USD 0.47. I chose to rerun all ten cases with Haiku and report both runs. The code now names the model explicitly (F36).

## P4 — Checking a second opinion

I asked ChatGPT to review the proposed workflow. We fetched the archived warning it cited from NVE and compared the two copies byte for byte. They matched. We kept the complete official text, labelled the English summary as unofficial and used the historical warning for replay. We declined the suggestion to narrow the project to one municipality because the county-wide pipeline already ran and had been tested.

## P5 — What the map shows at street level

On 24 November the assistant considered the map finished. When I opened the street view, I could hardly tell where I was or see the warning information. We rebuilt the view around recognisable buildings and NVE's calculated flood areas. We left out animated water because the available data could not tell us how water would flow down a street (`07da806`, `docs/APP.md`).

## P6 — Snow depth near a cabin

The assistant had left out snow depth because NVE had only six measurement stations in the county. I asked whether someone checking a cabin could use a modelled estimate. The assistant found NVE's snow model, which provides a value for each square kilometre. We made the layer optional and labelled the value as an estimate for the area (`a1f0a0c`).

## P7 — Reproducing a pause in the map

The assistant reported a performance improvement. I could still feel the map pause as I moved around. Drawing took 5 to 6 ms per frame, yet the page sometimes stalled for 50 to 240 ms. Reading terrain data during pointer movement and smoothing building edges both contributed. After the fix, the same scripted drags and zooms produced zero frames over 33 ms, down from 127. We measured this in a headless browser. Phone performance remains unmeasured (F35, `logs/map_motion.md`, `bb367cb`).

## P8 — Distinguishing a spending limit from a charge

The assistant counted ten failed calls at their full allowance and reported USD 2.50. Their actual cost was unknown. I asked how the calls were billed and chose an API key with a fixed balance. We recorded the billing route and model for each attempt and used a USD 2 total cap for the Haiku development comparison (F16, `4853fb5`).

## P9 — A counterexample changed who writes the facts

The assistant reported that the checker caught colours assigned to the wrong day. A ChatGPT review supplied two counterexamples. We reproduced both. A wrong colour passed when it appeared in a different sentence from the date. A correct colour failed when it followed the date. On the development examples, the checker accepted 2 of 12 incorrect sentences and rejected 3 of 11 correct ones. I chose to have code write one level per day and leave the model to explain the warning (F15, `c1d0458`).

When I later questioned the assistant's description of the model's role, it revised its assessment. “The AI's job is small on purpose” was its explanation (assistant reply excerpt, 2 December). Moving dates and levels into code was one of the decisions behind that narrower role.

## P10 — Revising the held-out evaluation claim

The assistant described nine of the original 45 cases as held out. A ChatGPT review found that development runs had already executed six held-out checker sentences. Four stress cases also used a held-out warning window. The coding assistant reproduced both findings. The harness now selects the split before running the checker sentences. We recorded the exposure in `eval/cases.json` and required separate reporting for the affected window (F20, `ba19928`).
