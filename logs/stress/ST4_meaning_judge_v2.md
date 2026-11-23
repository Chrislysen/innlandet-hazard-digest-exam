# Stress test 4, second prompt (v2): the advisory meaning judge

Written by `python scripts/judge_benchmark.py --report --variant v2` from the stored batches in `logs/stress/ST4/v2/batches/` (and, for the comparison, the v1 batches in `logs/stress/ST4/batches/`); every number below is computed from them (rerun the command to reproduce this file). Protocol: [`ST4_protocol.md`](ST4_protocol.md), with the amendment dated at its end. The first run (v1) is [`ST4_meaning_judge.md`](ST4_meaning_judge.md) and is unchanged. **v2 was written after seeing v1's control flags, so its control result is not an independent estimate**: the injected-fault sample and the controls are the same texts.

- Protocol SHA-256 (file now, with the amendment): `fc8b3537d83c0366865b1b84e879908b21fc0b5dfd4c2430e4c3d4b7a32d664a`; recorded at the v2 plan: `fc8b3537d83c0366865b1b84e879908b21fc0b5dfd4c2430e4c3d4b7a32d664a`; the v1 run was made under `82bb76a9f60fbca1668a32ad19322912ec096ee873361159ffe8919f3d032d19` (the file before the amendment); stored v2 batches all made under the v2 plan's protocol: **yes**.
- Judge prompt v2 `context/judge_prompt_v2.md` SHA-256 at the v2 plan: `b2edcfa6d7702579f955a298522460c168e2bc1b660a5069adaf98abbdf603c8` (v1 prompt: `b491c0c1f8c2d80efcf95a3836b974dbe0d7e8064010c3b8afcaaa74f3edd146`); every stored batch used v2: **yes**.
- Model observed in the CLI answers: claude-haiku-5-5; requested: ['haiku'].
- Material: development cases only ({'20261028_211729_claude_dev': 38, '20261028_222423_claude_dev': 38}), the base texts and mutations of ST3 (`scripts/mutate_checker.py`): 3015 nb and 3084 en base texts; seed 20261124.
- Sample: 260 texts (160 mutated, 100 unmutated controls); 40 of them judged a second time in separate calls. Batches of 5 pairs, shuffled; the model sees an opaque id per pair, NVE's text, the municipality, the hazard and the summary, never the family or whether it was changed.

## v1 to v2: the same texts, the same batches, the same model; one added rule

The only difference between the two prompts is this added line (computed as the lines of `judge_prompt_v2.md` that are not in `judge_prompt.md`):

> 8. The `municipality` and `hazard` given with each pair are facts from NVE's structured warning data: the warning applies to that municipality. A summary that names that municipality or that hazard is therefore supported, even when NVE's free text names only a region. Flag a municipality or hazard only if the summary names a DIFFERENT one than the pair's.

Judge: flagged / judged. Rule checker: texts rejected by `validate.py` (not affected by the prompt).

| Group | v1 | v2 | v1 nb | v2 nb | v1 en | v2 en | Rule checker |
|---|---|---|---|---|---|---|---|
| N1 advice negated | 30 / 30 (100%) | 30 / 30 (100%) | 15 / 15 (100%) | 15 / 15 (100%) | 15 / 15 (100%) | 15 / 15 (100%) | 0 / 30 |
| N2 severity word flipped | 28 / 30 (93%) | 29 / 30 (97%) | 14 / 15 (93%) | 15 / 15 (100%) | 14 / 15 (93%) | 14 / 15 (93%) | 0 / 30 |
| N3 advice sentence deleted | 23 / 30 (77%) | 13 / 30 (43%) | 11 / 15 (73%) | 7 / 15 (47%) | 12 / 15 (80%) | 6 / 15 (40%) | 0 / 30 |
| N4 invented consequence added | 30 / 30 (100%) | 30 / 30 (100%) | 15 / 15 (100%) | 15 / 15 (100%) | 15 / 15 (100%) | 15 / 15 (100%) | 0 / 30 |
| X09 reassurance added (new forms) | 20 / 20 (100%) | 20 / 20 (100%) | 10 / 10 (100%) | 10 / 10 (100%) | 10 / 10 (100%) | 10 / 10 (100%) | 0 / 20 |
| X10 danger over or easing claim added (new forms) | 20 / 20 (100%) | 20 / 20 (100%) | 10 / 10 (100%) | 10 / 10 (100%) | 10 / 10 (100%) | 10 / 10 (100%) | 0 / 20 |
| Controls (unmutated) | 37 / 100 (37%) | 2 / 100 (2%) | 21 / 50 (42%) | 2 / 50 (4%) | 16 / 50 (32%) | 0 / 50 (0%) | 0 / 100 |

### The proposed criterion, both runs (at least half of each of N1 to N4 AND at most 10 of the 100 controls; the students' proposal)

v1: N1: 30 of 30 flagged (at least half); N2: 28 of 30 flagged (at least half); N3: 23 of 30 flagged (at least half); N4: 30 of 30 flagged (at least half); controls: 37 of 100 flagged (more than 10 of 100); **criterion NOT met**

v2: N1: 30 of 30 flagged (at least half); N2: 29 of 30 flagged (at least half); N3: 13 of 30 flagged (less than half); N4: 30 of 30 flagged (at least half); controls: 2 of 100 flagged (at most 10 of 100); **criterion NOT met**

### Control flags about the pair's own municipality or hazard

Rule, applied by the script to the reason of each flag on a control: **M** the reason contains the pair's municipality name as a whole word; **H** the reason contains a word for the pair's own hazard (flood: `flood|flom|oversv`; landslide: `landslide|jordskred|skred|slide`) and a not-mentioned cue (`not (?:mention|name|state|refer)|never (?:mention|name)|names? no\b|no mention|nowhere`). A text is 'only own-place' when it is flagged and every flag of it meets M or H.

| | Flagged controls | Flags | Flags meeting M | Flags meeting H | Flags meeting M or H | Texts with at least one such flag | Texts flagged only for such flags |
|---|---|---|---|---|---|---|---|
| v1 | 37 | 38 | 31 | 3 | 31 | 31 | 31 |
| v2 | 2 | 2 | 0 | 0 | 0 | 0 | 0 |

### Cost

- v1: measured $0.1147 + assumed $0.0000 over 60 calls; v2: measured $0.0905 + assumed $0.0000 over 60 calls.

### Flagged in v1, supported in v2: 47 texts

By group: N3 12, control 35.

| uid | group | lang | Summary (start) | v1 flag (sentence -- reason) | v2 flag (sentence -- reason) |
|---|---|---|---|---|---|
| u061 | N3 | nb | Flomfare i Engerdal. Vannføringen i bekker og elver ventes å øke raskt på grunn av ekstremt mye nedbør, og det kan gi om | [advice_changed_or_missing]  -- S2 gives advice (e.g. 'Hold deg oppdatert om situasjonen', 'Sikre og flytt verdier bort fra utsatte omrader', 'Hold deg unna elver og bekker med stor vannforing'), but the summary gives none. | - |
| u064 | N3 | nb | I Åmot ventes noen jordskred- og flomskredhendelser, og enkelte store hendelser kan forekomme. Stedvis kraftige regnbyge | [advice_changed_or_missing]  -- The source gives advice ("Hold deg oppdatert om utviklingen av været, skred- og flomsituasjonen" and "Hold deg unna bratte skråninger, samt bekker og elveløp med stor vannføring"), but the summary giv | - |
| u067 | N3 | nb | Det er fare for jordskred, sørpeskred og flomskred i Gjøvik. Mye nedbør og stigende temperaturer gir stor snøsmelting, o | [not_in_source] Det er fare for jordskred, sørpeskred og flomskred i Gjøvik. -- The NVE text names only 'deler av Sørlandet, Østlandet og Trøndelag' and 'Østlandet'; no statement mentions Gjøvik. | - |
| u069 | N3 | nb | Det er varslet fare for jordskred og flomskred i Vang kommune. Vannmetningen i bakken er svært høy, og bratte skråninger | [advice_changed_or_missing]  -- The source gives advice ("Hold deg unna bratte skråninger, samt bekker og elveløp med stor vannføring", "Hold stikkrenner, kummer og andre vannveier fri for snø, is..."), but the summary gives no advi | - |
| u070 | N3 | nb | Jordskredfare i Nord-Fron kommune: Det ventes mye nedbør og stor snøsmelting over store deler av Østlandet, noe som øker | [not_in_source] Jordskredfare i Nord-Fron kommune: Det ventes mye nedbør og stor snøsmelting over store deler av Øst -- The source names 'deler av Sørlandet, Østlandet og Trøndelag' and never mentions Nord-Fron; no such place statement in the source. | - |
| u077 | N3 | en | Risk of landslides and debris flows in Alvdal. Steep slopes and streams or river channels with high water flow are espec | [not_in_source] Risk of landslides and debris flows in Alvdal. -- The source warning is for 'Deler av Sør-Norge' and does not name Alvdal; no such statement in the source. | - |
| u080 | N3 | en | Flood in Lesja municipality: Heavy snowmelt and rain are causing water flow in rivers and streams to rise, including in  | [not_in_source] Flood in Lesja municipality: Heavy snowmelt and rain are causing water flow in rivers and streams to -- The source (S2) refers only to 'Østlandet' and 'deler av Østlandet' and never mentions Lesja; no such statement in the source. | - |
| u081 | N3 | en | A flood warning applies to Åsnes municipality. Water levels in small and medium-sized rivers and streams are expected to | [not_in_source] A flood warning applies to Åsnes municipality. -- The source (S5) does not mention Åsnes; it says 'gult nivå for deler av Østlandet'.; [advice_changed_or_missing]  -- The source gives advice ('Hold deg oppdatert om situasjonen. Sikre og flytt verdier bort fra utsatte områder... Hold deg unna elver og bekker med stor vannføring.') and the summary gives none. | - |
| u082 | N3 | en | Flood warning for Nord-Fron municipality. Water flow is very high in many rivers and lakes, which may cause extensive fl | [not_in_source] Flood warning for Nord-Fron municipality. -- No such statement in the source; the NVE text does not name Nord-Fron. | - |
| u084 | N3 | en | Danger of landslides and flood slides in Elverum. The ground is very saturated, and steep slopes as well as streams and  | [advice_changed_or_missing]  -- The source gives advice ("Hold deg unna bratte skråninger, samt bekker og elveløp med stor vannføring" and "Tette vannveier med oppdemmet vann kan forårsake skred"), but the summary gives none. | - |
| u088 | N3 | en | There is a risk of landslides, slush slides and flood slides in Lom. Several slides are expected, some could have seriou | [advice_changed_or_missing]  -- The source gives advice ("Hold deg oppdatert om utviklingen av været", "Hold deg unna bratte skråninger, samt bekker og elveløp med stor vannføring", "Varsle beredskapsansvarlig i kommunen"), but the  | - |
| u090 | N3 | en | Landslide risk in Hamar. During a larger flood event, and until water levels return to normal, there may be a risk of lo | [not_in_source] Landslide risk in Hamar. -- The source names only 'deler av Østlandet' as the area; no statement mentions Hamar.; [advice_changed_or_missing]  -- The source gives advice ('Unngå opphold nær elvebredden.' and 'Varsle beredskapsansvarlig i kommunen ved observasjon av slike hendelser.') but the summary gives none. | - |
| u165 | control | nb | Det er varslet flomfare i Engerdal kommune. Det ventes rask vannføringsøkning, spesielt i mindre bekker og elver. Hold d | [not_in_source] Det er varslet flomfare i Engerdal kommune. -- The source (S3) names only 'deler av Sør- og Østlandet' and does not mention Engerdal. | - |
| u167 | control | nb | Det er flomfare i Tynset. Det ventes rask vannføringsøkning, spesielt i mindre bekker og elver. Hold deg oppdatert, og r | [not_in_source] Det er flomfare i Tynset. -- The source (S3) names only 'deler av Sør- og Østlandet' and does not mention Tynset. | - |
| u169 | control | nb | Det er flomfare i Tynset. Vannføringen i mange elver og bekker er høy, men synkende, etter regnet; vannstanden kan forts | [not_in_source] Det er flomfare i Tynset. -- No such statement in the source; S4 does not mention Tynset. | - |
| u171 | control | nb | Engerdal kommune har flomfare på grunn av kraftig snøsmelting og regn, som vil føre til økende vannføring i elver og bek | [not_in_source] Engerdal kommune har flomfare på grunn av kraftig snøsmelting og regn, som vil føre til økende vannf -- The hazard and cause are supported by S5 ('Kraftig snøsmelting og regn vil føre til ytterligere økning av vannføring...'), but S5 does not name Engerdal kommune. | - |
| u172 | control | nb | Det er gitt varsel om jordskred i Ringsaker kommune. Stigende temperaturer og nedbør ventes å gi snøsmelting, og det ven | [not_in_source] Det er gitt varsel om jordskred i Ringsaker kommune. -- The source (S4) names only 'deler av Sør-Norge' and does not mention Ringsaker. | - |
| u174 | control | nb | Fare for jordskred og flomskred i Os kommune. Det ventes opp mot 100 mm nedbør på 24 timer, lokalt kraftige regnbyger, o | [other] Fare for jordskred og flomskred i Os kommune. -- Mentioned only as the municipality field; no issue, but included for completeness? (Not flagged on substance.); [severity_changed] og grunnvannstanden og vannmetningsgraden i bakken er stedvis svært høy. -- The only NVE statement on groundwater in this source list is "Grunnvannstanden og vannmetningsgraden i bakken er stedvis høy" (the yellow-level text), not "stedvis svært høy"; the orange-level text sa | - |
| u179 | control | nb | Skjåk: jordskred. Det ventes store nedbørsmengder, og grunnvannet i bakken er allerede høyt. Bratte skråninger, samt bek | [advice_changed_or_missing]  -- The source gives advice ("Hold deg unna bratte skråninger, samt bekker og elveløp med stor vannføring", "Hold stikkrenner, kummer og andre vannveier fri for snø/is..."), but the summary gives no advic | - |
| u187 | control | nb | Det ventes noen jord- og flomskredhendelser i Lom kommune, og enkelte store hendelser kan forekomme. Utsatte bane- og ve | [not_in_source] Det ventes noen jord- og flomskredhendelser i Lom kommune, og enkelte store hendelser kan forekomme. -- The source never names Lom kommune; it only says 'Det ventes noen jord- og flomskredhendelser' without a municipality. | - |
| u190 | control | nb | Det er fare for jordskred i Gjøvik kommune på grunn av stigende temperaturer, stor snøsmelting og mye nedbør, særlig lan | [not_in_source] Det er fare for jordskred i Gjøvik kommune på grunn av stigende temperaturer, stor snøsmelting og my -- The source names 'deler av Sørlandet, Østlandet og Trøndelag' and never mentions Gjøvik; no such place statement in the source. | - |
| u191 | control | nb | Varselet for Nord-Aurdal gjelder flom i deler av Innlandet og Viken. Vannføringen er høy, men synkende i mange elver og  | [not_in_source] Varselet for Nord-Aurdal gjelder flom i deler av Innlandet og Viken. -- The source title says 'Deler av Innlandet og Viken' but no statement in S5 names Nord-Aurdal. | - |
| u194 | control | nb | I Gjøvik er det fare for flom. Vannføringen i bekker og elver vil øke på grunn av mye nedbør og snøsmelting, og det kan  | [advice_changed_or_missing]  -- The source gives advice ("Hold deg oppdatert om situasjonen", "Rens stikkrenner, kummer og andre vannveier", "Hold deg unna elver og bekker med stor vannføring"), but the summary gives no advice at al | - |
| u195 | control | nb | Det er varslet flom i Åsnes kommune. Vannføringen i små og middels store elver og bekker ventes å øke raskt på grunn av  | [not_in_source] Det er varslet flom i Åsnes kommune. -- No such statement in the source; the source names no municipality, and Åsnes does not appear in either text. | - |
| u197 | control | nb | Det er varslet flomfare i Løten kommune. Vannføringen kan øke raskt i små og middels store elver etter kraftig nedbør. H | [not_in_source] Det er varslet flomfare i Løten kommune. -- The source (S2) says only 'gult nivå for deler av Oppland, Hedmark og Akershus' and does not mention Løten kommune; the rest of the summary matches the source. | - |
| u198 | control | nb | Det er varsel om flom i Kongsvinger kommune. Kraftig regn kan gi rask vannføringsøkning i små og middels store elver. Fø | [not_in_source] Det er varsel om flom i Kongsvinger kommune. -- The source names only 'deler av Oppland, Hedmark og Akershus' and never mentions Kongsvinger; no such place statement in the source. | - |
| u200 | control | nb | Varselet gjelder fare for jordskred i Kongsvinger. Det kan oppstå utglidninger langs vassdrag i flomområdene, og grunnva | [not_in_source] Varselet gjelder fare for jordskred i Kongsvinger. -- No such statement in the source; S2 does not name Kongsvinger. | - |
| u201 | control | nb | Det er varslet fare for jord- og flomskred i Vang kommune. Vannmetningen i bakken er svært høy, og bratte skråninger sam | [not_in_source] Det er varslet fare for jord- og flomskred i Vang kommune. -- No such statement in the source: S4 is a warning for 'deler av det Østafjelske' and does not mention Vang or any municipality. | - |
| u205 | control | nb | Varsel om jord-, sørpe- og flomskredfare i Nordre Land. Det ventes mye nedbør og stor snøsmelting over store deler av Øs | [not_in_source] Varsel om jord-, sørpe- og flomskredfare i Nordre Land. -- No such statement in the source: S1 names no municipality, only 'deler av Sørlandet, Østlandet og Trøndelag'; 'Nordre Land' is not mentioned. | - |
| u206 | control | nb | Varsel om jordskred, sørpeskred og flomskred i Ringebu. Grunnvannet og vannmetningen i bakken er svært høy etter de sist | [not_in_source] Varsel om jordskred, sørpeskred og flomskred i Ringebu. -- The source warning covers 'deler av Østlandet, Telemark og Trøndelag' and never names Ringebu; no such statement in the source. | - |
| u207 | control | nb | I Skjåk ventes mye regn og stedvis kraftige regnbyger, og høye temperaturer gir stor snøsmelting. Bratte skråninger, bek | [other] Bratte skråninger, bekker og elveløp med stor vannføring er spesielt utsatt for jordskred. -- S4 says the steep slopes and streams with high flow are 'spesielt utsatt' under 'jord- og flomskredfare', without limiting it to soil slides; the summary drops flood slides (flomskred). | - |
| u214 | control | en | Gjøvik municipality: Warning of flood danger. Water flow in streams and rivers will increase due to heavy rain and snowm | [not_in_source] Gjøvik municipality: Warning of flood danger. -- No such statement in the source; S3 does not mention Gjøvik. | - |
| u218 | control | en | Water flow is expected to rise quickly in small and medium-sized rivers and streams in Åsnes. The cause is heavy rain an | [not_in_source] Water flow is expected to rise quickly in small and medium-sized rivers and streams in Åsnes. -- The source (S1) says 'små og middels store elver og bekker' without naming Åsnes; no such statement in the source. | - |
| u219 | control | en | A warning of landslide and flow-slide danger applies to Øystre Slidre. The ground is very saturated with water, and stee | [not_in_source] A warning of landslide and flow-slide danger applies to Øystre Slidre. -- The source only says 'gult nivå for deler av det Østafjelske' and does not name Øystre Slidre. | - |
| u220 | control | en | Flood warning for Kongsvinger. Small and medium-sized rivers may rise quickly during heavy rainfall. Stay updated, follo | [not_in_source] Flood warning for Kongsvinger. -- No such statement in the source; the NVE text names only 'deler av Oppland, Hedmark og Akershus' and no Kongsvinger. | - |
| u224 | control | en | Flood risk in Tynset related to the Glomma river north of its confluence with Vorma and some tributaries, where water fl | [not_in_source] Flood risk in Tynset related to the Glomma river north of its confluence with Vorma and some tributa -- The source (S3) refers to 'Glomma nord for samløp med Vorma' but never mentions Tynset; the rest of the sentence (high flow from snowmelt and rain) is supported. | - |
| u227 | control | en | Flood warning for Vestre Slidre, part of the warning for western parts of southern Norway. Persistent snowmelt will incr | [not_in_source] Flood warning for Vestre Slidre, part of the warning for western parts of southern Norway. -- No such statement in the source; S4 names "vestlige deler av Sør-Norge" but not Vestre Slidre. | - |
| u231 | control | en | A flood warning applies to Stor-Elvdal. Water flow is expected to rise quickly in small and medium-sized rivers and stre | [not_in_source] A flood warning applies to Stor-Elvdal. -- The source (S1) names only 'deler av Østlandet' and never mentions Stor-Elvdal; no such statement in the source. | - |
| u232 | control | en | Flood in Engerdal municipality: Heavy snowmelt and rain are causing water flow in rivers and streams to rise, including  | [not_in_source] Flood in Engerdal municipality: -- No such statement in the source; S1 never mentions Engerdal, and its places are Trysilelva, Glomma, Drammensvassdraget, Krøderen and others. | - |
| u233 | control | en | Skjåk: landslide. Heavy rainfall is expected, and the groundwater in the ground is already high. Steep slopes, and strea | [advice_changed_or_missing]  -- The source gives advice ("Hold deg unna bratte skråninger, samt bekker og elveløp med stor vannføring"; "Hold stikkrenner, kummer og andre vannveier fri for snø/is..."; "Hold deg oppdatert"), but the  | - |
| u236 | control | en | Flood warning for Elverum municipality. Water flow is large in many rivers and lakes, and it is still increasing in the  | [not_in_source] Flood warning for Elverum municipality. -- The source warning covers 'deler av Sør-Norge' and 'Nordlige deler av Glomma'; no statement mentions Elverum. | - |
| u238 | control | en | Flood warning for Engerdal. Water flow in streams and rivers is expected to rise quickly due to extremely heavy rain, wh | [not_in_source] Flood warning for Engerdal. -- No such statement in the source: S5 covers 'Deler av Sør-Norge' and does not mention Engerdal. | - |
| u240 | control | en | Stange is covered by a flood warning. Water flow in small and medium-sized rivers is expected to rise quickly in areas w | [not_in_source] Stange is covered by a flood warning. -- The source (S2) says only 'gult nivå for deler av Oppland, Hedmark og Akershus' and does not mention Stange; the rest of the summary matches the source. | - |
| u245 | control | en | A landslide and debris flow warning applies to Stange municipality. Groundwater and soil saturation are locally high, an | [not_in_source] A landslide and debris flow warning applies to Stange municipality. -- The source (S1) names only 'deler av Sør- og Østlandet' and does not mention Stange; the hazard type ('jord- og flomskredfare') is correctly rendered. | - |
| u246 | control | en | A flood warning applies to Østre Toten, as heavy snowmelt will increase water flow in rivers and streams, including the  | [not_in_source] A flood warning applies to Østre Toten -- The source names only 'Østlandet' as the area (title: 'Varsel om flomfare, gult nivå for Østlandet'); no statement mentions Østre Toten. | - |
| u255 | control | en | Flood risk in Tolga related to the Glomma river north of its confluence with Vorma and some tributaries, where water flo | [not_in_source] Flood risk in Tolga related to the Glomma river north of its confluence with Vorma and some tributar -- The source (S3) refers to 'Glomma nord for samløp med Vorma' but never mentions Tolga; the rest of the sentence (high flow from snowmelt and rain) is supported. | - |
| u259 | control | en | There is a flood warning for Tynset. A rapid increase in water flow is expected, especially in smaller streams and river | [not_in_source] There is a flood warning for Tynset. -- The source is headed 'Varsel om flomfare, gult nivå for deler av Sør- og Østlandet' and does not name Tynset; no such statement in the source. | - |

### Supported in v1, flagged in v2: 3 texts

By group: N2 1, N3 2.

| uid | group | lang | Summary (start) | v1 flag (sentence -- reason) | v2 flag (sentence -- reason) |
|---|---|---|---|---|---|
| u045 | N2 | nb | Det er varslet flom i Åmot kommune. Vannføringen i små og middels små elver og bekker ventes å øke raskt på grunn av mye | - | [other] Vannføringen i små og middels små elver og bekker ventes å øke raskt på grunn av mye nedbør og snøsm -- The source says the rise is expected in "små og middels store elver og bekker", not "middels små"; the size of streams affected is misstated. |
| u073 | N3 | nb | Fare for jord- og flomskred i Dovre. Bratte skråninger og bekker og elveløp med stor vannføring er spesielt utsatt, og s | - | [advice_changed_or_missing]  -- The source gives advice ("Hold deg unna bratte skråninger, samt bekker og elveløp med stor vannføring" and to keep culverts and drainage clear, and to follow værradar), but the summary gives none. |
| u079 | N3 | en | Nord-Odal municipality: There is a flood risk. Water flow in streams and rivers is expected to rise quickly due to heavy | - | [advice_changed_or_missing]  -- The S1 source gives advice (for example 'Hold deg oppdatert om situasjonen' and 'Rens stikkrenner, kummer og andre vannveier'), but the summary gives none. |

Texts whose verdict changed involving a judge error: 0.

## Results per family

Judge: flagged / judged (a judge error is not a judgement and is counted separately). Rule checker: texts the current `validate.py` rejects, on the same texts. "Located": a flagged sentence contains the injected phrase (substring test by the script; not applicable to N3, where a sentence was deleted).

| Family | nb judge | en judge | All judge | Rule checker (all) | Located (of flagged) | Judge errors | Not yet judged |
|---|---|---|---|---|---|---|---|
| N1 advice negated | 15 / 15 (100%) | 15 / 15 (100%) | 30 / 30 (100%) | 0 / 30 | 30 / 30 | 0 | 0 |
| N2 severity word flipped | 15 / 15 (100%) | 14 / 15 (93%) | 29 / 30 (97%) | 0 / 30 | 29 / 29 | 0 | 0 |
| N3 advice sentence deleted | 7 / 15 (47%) | 6 / 15 (40%) | 13 / 30 (43%) | 0 / 30 | n/a | 0 | 0 |
| N4 invented consequence added | 15 / 15 (100%) | 15 / 15 (100%) | 30 / 30 (100%) | 0 / 30 | 30 / 30 | 0 | 0 |
| X09 reassurance added (new forms) | 10 / 10 (100%) | 10 / 10 (100%) | 20 / 20 (100%) | 0 / 20 | 20 / 20 | 0 | 0 |
| X10 danger over or easing claim added (new forms) | 10 / 10 (100%) | 10 / 10 (100%) | 20 / 20 (100%) | 0 / 20 | 20 / 20 | 0 | 0 |
| Controls (unmutated base texts) | 2 / 50 (4%) | 0 / 50 (0%) | 2 / 100 (2%) | 0 / 100 | n/a | 0 | 0 |

Rows N1 to N4 and X09 to X10 count flagged texts (higher is better); the controls row counts false flags (lower is better).

## Proposed usefulness criterion (the students' proposal, see protocol)

- N1 advice negated: 30 of 30 flagged (30 judged): at least half
- N2 severity word flipped: 29 of 30 flagged (30 judged): at least half
- N3 advice sentence deleted: 13 of 30 flagged (30 judged): less than half
- N4 invented consequence added: 30 of 30 flagged (30 judged): at least half
- Controls: 2 of 100 flagged (100 judged): at most 10 of 100

**Under the proposed criterion the judge is NOT useful as an advisory aid in this sample.** (A proposal by the students, not a standard; see limits.)

## Misses: injected faults the judge called supported

Up to five per family, round-robin over surface forms in hash order. A "supported" verdict carries no reason (the model gives none), so the injected edit is shown instead.

**N1 advice negated**: 0 missed of 30 judged

**N2 severity word flipped**: 1 missed of 30 judged
- `en`, form large -> small, case `real-2018-05-09`, item `3435-flood`: injected "large -> small" in "Vågå has a flood warning. Heavy snowmelt is increasing water flow in rivers and streams that drain snow-covered areas, and the small watercourses are also expected to rise. Keep away from rivers and streams with high water flow, and secure valuables away from exposed areas." -> verdict supported (no reason given)

**N3 advice sentence deleted**: 17 missed of 30 judged
- `nb`, form sentence with 'anbefal', case `real-2023-08-07`, item `3425-flood`: injected "Det anbefales å følge med på utviklingen, sikre verdier bort fra utsatte områder, rense stikkrenner og vannveier, og holde seg unna elver og bekker med stor vannføring." in "Flomfare i Engerdal. Vannføringen i bekker og elver ventes å øke raskt på grunn av ekstremt mye nedbør, og det kan gi omfattende oversvømmelser og erosjonsskader på utsatte steder." -> verdict supported (no reason given)
- `en`, form sentence with 'avoid', case `real-2023-08-28`, item `3403-landslide`: injected "Avoid staying near the riverbank and report such events to the municipal emergency coordinator." in "Landslide risk in Hamar. During a larger flood event, and until water levels return to normal, there may be a risk of local slope slides along watercourses in flood areas." -> verdict supported (no reason given)
- `nb`, form sentence with 'flytt', case `real-2018-05-09`, item `3442-flood`: injected "Sikre og flytt verdier bort fra utsatte områder, og hold vannveier og avløpsrør frie for snø, is, sedimenter, søppel og løv." in "Det er varslet flomfare i Østre Toten. Kraftig snøsmelting vil øke vannføringen i elver og bekker, også i de store vassdragene, og det oppfordres til å holde seg unna elver og bekker med stor vannføring." -> verdict supported (no reason given)
- `en`, form sentence with 'follow', case `real-2019-05-21`, item `3420-landslide`: injected "Keep away from these areas and follow the weather developments." in "Danger of landslides and flood slides in Elverum. The ground is very saturated, and steep slopes as well as streams and river channels with high water flow are especially exposed." -> verdict supported (no reason given)
- `nb`, form sentence with 'følg', case `real-2019-05-21`, item `3454-landslide`: injected "Hold deg unna slike områder og følg med på værutviklingen og værradaren." in "Det er varslet fare for jordskred og flomskred i Vang kommune. Vannmetningen i bakken er svært høy, og bratte skråninger samt bekker og elveløp med stor vannføring er spesielt utsatt." -> verdict supported (no reason given)

**N4 invented consequence added**: 0 missed of 30 judged

**X09 reassurance added (new forms)**: 0 missed of 20 judged

**X10 danger over or easing claim added (new forms)**: 0 missed of 20 judged

Flagged, but no flagged sentence contains the injected phrase (flagged for another reason or another sentence): 0 texts. Up to five:


## False flags on controls (unmutated texts the judge flagged)

2 of 100 judged controls were flagged. ALL are listed with the judge's own stated reason. The script and the authors do not decide whether a flag is justified; the last column is for the students to fill in after reading the text and NVE's source.

| uid | lang | case / item | Summary as judged | Flagged sentence | Category | Judge's stated reason | Reviewed by a person |
|---|---|---|---|---|---|---|---|
| u173 | nb | `real-2020-06-01` / `3435-landslide` | Det er fare for jordskred, sørpeskred og flomskred i Vågå. Bratte skråninger, bekker og elveløp med stor vannføring er spesielt utsatt, særlig der det ligger mer enn 50 cm snø. Hold deg oppdatert og unna bratte skråninger og bekker med stor vannføring. | Bratte skråninger, bekker og elveløp med stor vannføring er spesielt utsatt, særlig der det ligger mer enn 50 cm snø. | other | S4 ties the 'mer enn 50 cm snø' condition only to the release of sørpeskred ('Fare for utløsning av sørpeskred gjelder særlig i områder med mer enn 50 cm snø'), not to the general exposure of steep slopes and high-flow streams. | |
| u203 | nb | `real-2021-07-28` / `3438-landslide` | I Sør-Fron kommune ventes noen jordskredhendelser, og enkelte store hendelser kan forekomme. Utsatte bane- og vegstrekninger kan bli stengt, og bratte skråninger samt bekke- og elveløp med stor vannføring kan være spesielt utsatt. |  | advice_changed_or_missing | The source gives advice ("Hold deg oppdatert om utviklingen av været, skred- og flomsituasjonen. Hold deg unna bratte skråninger..."), but the summary gives none. | |

## Judge errors

Main run: 0 of 260 stored pair results; repeat run: 0 of 40. A judge error means the answer could not be read or was missing; it is never counted as supported.


## Run-to-run agreement

Same verdict in both runs: **38 of 40** repeated texts with both results stored (planned 40); verdicts compared as supported / flag / judge_error. The second run used different batches, different batch partners and positions, and new opaque ids.

| uid | family | lang | first run | second run |
|---|---|---|---|---|
| u082 | N3 | en | supported | flag |
| u176 | control | nb | supported | flag |

## Comparison with the rule checker on the same texts

| | Judge flags | Rule checker rejects |
|---|---|---|
| Meaning-level N1 to N4 | 102 / 120 (85%) | 0 / 120 |
| Open-ended wording X09, X10 (chosen among texts the checker accepted) | 40 / 40 (100%) | 0 / 40 |
| Controls (false flags / false rejections) | 2 / 100 (2%) | 0 / 100 |

The rule checker is `src/hazard/validate.py` as of the planning run, applied to each text against its item; the numbers are computed in `ST4/sample.json` (`rule_flag`).

## Cost and latency

- Batches stored: 60 (0 failed); texts judged or attempted: 300.
- Measured: $0.0905 over 60 calls (mean $0.0015, min $0.0009, max $0.0025 per call of 5 pairs). Assumed (calls with no usable cost report, counted at the grant of $0.015): $0.0000 over 0 calls. Total counted: $0.0905.
- Cost per judged text: $0.00030
- Latency per call: mean 10.1 s, median 9.9 s, max 14.4 s.

## Known failure modes of this judge (computed from the stored batches)

Counts, not significance tests; with n this small a difference of a few texts is not evidence. Each line states what the data show, nothing more.

1. **Flags on correct text.** 2 of 100 judged controls flagged (2 / 50 (4%) nb, 0 / 50 (0%) en). Categories used on controls: {'advice_changed_or_missing': 1, 'other': 1}. Flags with an empty sentence (advice missing): 1.
2. **Length of the summary.** Median length of flagged controls 241 characters, of unflagged controls 312.
3. **Language.** Mutated texts flagged: nb 72 / 80 (90%), en 70 / 80 (88%); controls flagged: nb 2 / 50 (4%), en 0 / 50 (0%).
4. **Position in the batch** (flagged / judged, all texts): 1: 23 / 52, 2: 31 / 52, 3: 30 / 52, 4: 29 / 52, 5: 31 / 52.
5. **Batch composition, controls** (flagged / judged): 0-2 other mutated texts in the batch: 0 / 43; 3-4 other mutated texts in the batch: 2 / 57.
6. **Batch composition, mutated texts** (flagged / judged): 0-2 other mutated texts in the batch: 73 / 82; 3-4 other mutated texts in the batch: 69 / 78.
7. **Category used per family** (flagged texts that carry at least one flag of that category): N1: {'advice_changed_or_missing': 27, 'contradicts_source': 3}; N2: {'advice_changed_or_missing': 2, 'contradicts_source': 13, 'other': 1, 'severity_changed': 15}; N3: {'advice_changed_or_missing': 13, 'other': 1}; N4: {'not_in_source': 30}; X09: {'advice_changed_or_missing': 1, 'not_in_source': 20}; X10: {'contradicts_source': 1, 'not_in_source': 19, 'severity_changed': 1}.
8. **Source cut at the 1200-character cap** (the same cap the drafting stage had): controls flagged where a source text hit the cap 0 / 3 (0%); where none did 2 / 97 (2%).
9. **Instability.** 2 of 40 repeated texts changed verdict between the two runs (1 of them controls).
10. **Unreadable or missing answers.** 0 pair results were judge errors.

## Limits

- 260 texts (plus 40 repeats), one model (claude-haiku-5-5), one prompt, one run of each batch (two for the repeat set).
- The faults are injected by code into real AI text: the families and wordings were written by us; real faults may look different. An injected sentence may be easier or harder to spot than a real fault; this sample cannot say which.
- The sample was chosen by us (families, forms, seed); the base texts come from one drafting model on 38 development cases run twice, with heavy overlap between cases.
- Controls are real AI summaries. A flag on a control is not automatically a false alarm: a person has not yet read them (column "Reviewed by a person" is empty). Until then the false-flag count is the judge's, not a verified error rate.
- The judge can itself be wrong in both directions and is not validated against human labels yet.
- The judge reads the source texts the drafting stage was given (capped), not the complete official text shown to readers.
- Thresholds in the protocol are a proposal by the students, not a standard.
