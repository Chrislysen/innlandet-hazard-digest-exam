# Research notes for the white paper (23 Nov 2026)

Status 2 Dec 2026: the paper's reference list (`report/references.bib`, 12 entries) was checked on 2 Dec 2026 against the
publishers' own records (ACL Anthology, the DOI registrar, the arXiv API). Of the sources in these notes, 12 are cited in the
paper: Hackett et al. (2025), Kryscinski et al. (2020, FactCC), Laban et al. (2023, SummEdits), Ma et al. (2023, BUMP),
Maynez et al. (2020), Pagnoni et al. (2021, FRANK), Rajpurkar et al. (2018), Ribeiro et al. (2020, CheckList), Shen et al.
(2023), Taylor et al. (2024), van Miltenburg et al. (2021) and Zheng et al. (2023). The notes mark each of them as opened,
which in these notes means that the page was read, not that the whole paper was. Every source marked "not opened" or
"none read" below is not cited in the paper. Opened sources that are not cited (for example the Varsom pages, Ji et al.,
Wang et al., Liu et al., Tang et al., SummaC, FIB, Llama Guard, Ticona and Anastasopoulos) stay here as background. The
notes below are otherwise unchanged from 23 Nov 2026.

Working notes, not report text. "Opened" means the page was read; "not opened" means only a search result was seen
and the source must be read by us before it is cited.

## Varsom today
- varsom.no (English page) shows flood and landslide forecasts for three days with levels green, yellow, orange, red
  and "Not assessed". Opened: https://www.varsom.no/en/
- Free alerts by e-mail or SMS through abonner.varsom.no; the notice gives the level and links to the full warning.
  Opened: https://www.varsom.no/en/news/general/warnings-on-natural-hazards-right-on-your-mobile/
- Varsom app (App Store listing): avalanche, landslide, ice and flood warnings; English and seven more languages for
  the app. No mention of push notifications. Opened: https://apps.apple.com/no/app/varsom/id1450501601
- Do NOT claim per-day levels as something Varsom lacks: it has a three-day forecast.
- We found no evidence on Varsom of: links from a summary sentence to its source text, plain-language summaries, or an
  explicit "unable to determine" state ("Not assessed" is close but not the same).
- Not confirmed: whether the English warning text is a full translation; whether subscriptions are per municipality.

## Faithfulness of generated summaries (all opened)
- Maynez, Narayan, Bohnet, McDonald (ACL 2020): substantial hallucinated content in model summaries; entailment
  tracks faithfulness better than ROUGE. https://aclanthology.org/2020.acl-main.173/
- Kryscinski, McCann, Xiong, Socher (EMNLP 2020): FactCC, a checker for whether a summary sentence agrees with its
  source. https://aclanthology.org/2020.emnlp-main.750/
- Pagnoni, Balachandran, Tsvetkov (NAACL 2021): error typology and the FRANK benchmark for factuality metrics.
  https://aclanthology.org/2021.naacl-main.383/
- Ji et al., "Survey of Hallucination in Natural Language Generation" (arXiv 2202.03629; journal year to check).
  https://arxiv.org/abs/2202.03629
- Rajpurkar, Jia, Liang (ACL 2018): SQuAD 2.0, unanswerable questions; systems that must abstain do worse. Supports
  an explicit "unable to determine" outcome. https://aclanthology.org/P18-2124/

## Warning communication
- Taylor, Summers, Domingos, Garrett, Yeomans (2024), Risk Analysis 44(5):1237-1253: likelihood plus impact
  information changes public response to severe weather warnings. Opened: https://eprints.whiterose.ac.uk/203003/
- Not opened, read before citing: WMO-No. 1150 (impact-based forecast and warning services); DSB/IMDi report on
  preparedness for people with immigrant background
  (https://www.dsb.no/globalassets/dokumenter/rapporter/andre-rapporter/imdi_dsb_rapport_07.pdf); studies on
  misreading of yellow/amber levels; warning-fatigue studies.

## Storm Hans evaluations (none read; read before citing)
- DSB, "Evaluering av ekstremværet Hans" (2024):
  https://www.dsb.no/siteassets/rapporter-og-publikasjoner/rapporter/evalueringsrapport_hans.pdf
- NVE external report 6/2024: https://publikasjoner.nve.no/eksternrapport/2024/eksternrapport2024_06.pdf

## Related work for the checker benchmark (ST3) and the advisory judge (ST4) — checked 23 Nov 2026
"Opened" = the abstract page was read; "not opened" = seen in search results only and must be read before it is cited.
Details not on the abstract page (for example FactCC's individual transformation types, venues) still need checking in
the papers themselves.

How to word our contribution, given this: injecting faults into summaries to test consistency checkers is established
practice, so we do not claim the method. ST3 extends injected-fault meta-evaluation to a rule checker in a deployed
pipeline; ST4 reproduces known judge problems (over-flagging, instability, omissions) in a new domain. What we found
no example of (which is not the same as "nobody has done it"): such a benchmark for a checker of LLM rewrites of
official hazard warnings with per-family miss rates before and after repair; fault forms written after the repair and
never tuned on; obfuscation families in a summary fact-checker; an advisory judge tested against a bar fixed in
advance in this domain; a Norwegian faithfulness evaluation.

Injected or edited errors to test factuality metrics (all opened):
- Kryscinski, McCann, Xiong, Socher, "Evaluating the Factual Consistency of Abstractive Text Summarization" (FactCC),
  arXiv 1910.12840: training data from rule-based transformations of source sentences.
- Laban, Kryscinski, Agarwal, Fabbri, Xiong, Joty, Wu, "LLMs as Factual Reasoners: Insights from Existing Benchmarks and
  Beyond" (SummEdits), arXiv 2305.14540: a 10-domain inconsistency benchmark.
- Ma, Cao, Logan, Lu, Ran, Zhang, Tetreault, Jaimes, "BUMP: A Benchmark of Unfaithful Minimal Pairs for
  Meta-Evaluation of Faithfulness Metrics", arXiv 2212.09955 (ACL 2023): 889 minimal pairs, one introduced error each.
- Pagnoni, Balachandran, Tsvetkov, "Understanding Factuality in Abstractive Summarization with FRANK", arXiv 2104.13346.
- Laban, Schnabel, Bennett, Hearst, "SummaC: Re-Visiting NLI-based Models for Inconsistency Detection in
  Summarization", arXiv 2111.09525.
- Tam, Mascarenhas, Zhang, Kwan, Bansal, Raffel, "Evaluating the Factual Consistency of Large Language Models Through
  News Summarization" (FIB), arXiv 2211.08412.
- Tang, Goyal, Fabbri, Laban, Xu, Yavuz, Kryscinski, Rousseau, Durrett, "Understanding Factual Errors in Summarization:
  Errors, Summarizers, Datasets, Error Detectors", arXiv 2205.12854.

Testing guardrails and NLP systems:
- Opened: Hackett, Birch, Trawicki, Suri, Garraghan, "Bypassing LLM Guardrails: An Empirical Analysis of Evasion Attacks
  against Prompt Injection and Jailbreak Detection Systems", arXiv 2504.11168: character-injection evasion of guardrails.
- Opened: Ribeiro, Wu, Guestrin, Singh, "Beyond Accuracy: Behavioral Testing of NLP models with CheckList",
  arXiv 2005.04118 (ACL 2020).
- Opened: Inan et al., Llama Guard, arXiv 2312.06674 (the classifier itself, not a robustness study).
- Not opened: MILE (arXiv 2409.04831); Cho, Ruberto, Terragni, "Metamorphic Testing of Large Language Models for NLP".
- We found no published false-positive/false-negative rates under obfuscation for NeMo Guardrails or Guardrails AI.

LLM as judge:
- Opened: Zheng et al., "Judging LLM-as-a-Judge with MT-Bench and Chatbot Arena", arXiv 2306.05685 (position, verbosity
  and self-enhancement biases); Wang et al., "Large Language Models are not Fair Evaluators", arXiv 2305.17926 (position
  bias); Liu et al., "G-Eval", arXiv 2303.16634; Shen, Cheng, Nguyen, You, Bing, "Large Language Models are Not Yet
  Human-Level Evaluators for Abstractive Summarization", arXiv 2305.13091.
- Not opened: studies of judges on omission errors (arXiv 2604.06216; arXiv 2508.08285).

Fixing criteria in advance:
- Opened: van Miltenburg, van der Lee, Krahmer, "Preregistering NLP Research", arXiv 2103.06944 (NAACL 2021).
- Not opened: Søgaard, Hershcovich, de Lhoneux, "A Two-Sided Discussion of Preregistration of NLP Research" (EACL 2023).

Warnings and Norwegian:
- Opened: Ticona and Anastasopoulos, "LLM-Powered Automatic Translation and Urgency in Crisis Scenarios",
  arXiv 2602.13452.
- Not opened: NorEval (arXiv 2504.07749) and two Norwegian summarisation benchmarks (arXiv 2501.07718, 2507.01160).
  We found no Norwegian factual-consistency benchmark.
