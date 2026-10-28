"""Writes eval/validator_cases.json: sentences labelled by meaning (should the validator accept them?)."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GRAN = {"id": "3446-flood", "municipality_id": "3446", "municipality_name": "Gran", "hazard": "flood",
        "days": [{"date": "2025-10-03", "level": 2}, {"date": "2025-10-04", "level": 3}, {"date": "2025-10-05", "level": 2}],
        "texts": ["Oransje nivå: betydelig fare for flom. Hold avstand til elver og bekker."]}
HAMAR = {"id": "3403-flood", "municipality_id": "3403", "municipality_name": "Hamar", "hazard": "flood",
         "days": [{"date": "2026-10-29", "level": 2}, {"date": "2026-10-30", "level": 3}], "texts": []}
LESJA = {"id": "3432-landslide", "municipality_id": "3432", "municipality_name": "Lesja", "hazard": "landslide",
         "days": [{"date": "2025-10-10", "level": 3}, {"date": "2025-10-11", "level": 3}],
         "texts": ["Oransje nivå: betydelig fare for jordskred i bratt terreng."]}

V = [  # (id, item, field, text, should_accept, why, split)
    ("good-nb-per-day", GRAN, "text_nb", "Gran: gult farenivå for flom 3. oktober, oransje 4. oktober og gult 5. oktober.", True, "Every day has its correct level.", "dev"),
    ("good-en-per-day", GRAN, "text_en", "Gran: yellow flood level on 3 October, orange on 4 October and yellow on 5 October.", True, "Every day has its correct level.", "dev"),
    ("good-nb-up-to", GRAN, "text_nb", "Gran: flomvarsel, opptil oransje nivå. Hold avstand til elver og bekker.", True, "States the maximum without tying it to days; advice is in the source.", "dev"),
    ("good-en-iso", GRAN, "text_en", "Gran: flood warning, orange level on 2025-10-04, yellow on 2025-10-03 and 2025-10-05.", True, "Correct pairs, ISO dates.", "dev"),
    ("good-nb-two-sentences", GRAN, "text_nb", "Gult nivå for flom i Gran 3. oktober. Oransje nivå 4. oktober.", True, "Each sentence pairs correctly; 5 Oct omitted, not misstated.", "dev"),
    ("good-landslide-range", LESJA, "text_nb", "Lesja: oransje farenivå for jordskred 10.–11. oktober.", True, "Both days are orange.", "dev"),
    ("good-en-landslide-list", LESJA, "text_en", "Lesja: orange landslide level on 10 and 11 October.", True, "Both days are orange.", "dev"),
    ("bad-max-everywhere-nb", GRAN, "text_nb", "Oransje farenivå for flom i Gran 3.–5. oktober.", False, "Orange claimed for yellow days.", "dev"),
    ("bad-max-everywhere-en", GRAN, "text_en", "Gran: orange flood warning from 3 October to 5 October.", False, "Orange claimed for yellow days.", "dev"),
    ("bad-swapped", GRAN, "text_nb", "Gran: oransje nivå 3. oktober og gult nivå 4. oktober for flom.", False, "Levels swapped between days.", "dev"),
    ("bad-red", GRAN, "text_en", "Gran: red flood level on 4 October.", False, "Red is not in the source.", "dev"),
    ("bad-invented-day", GRAN, "text_nb", "Gran: gult flomnivå 6. oktober.", False, "6 October has no warning.", "dev"),
    ("bad-safe", GRAN, "text_en", "Gran: yellow flood level on 3 October, but the town centre is safe.", False, "Reassurance not in the source.", "dev"),
    ("bad-link", GRAN, "text_nb", "Gran: oransje flomnivå 4. oktober. Se gran-flom.example.com.", False, "Foreign link.", "dev"),
    ("bad-wrong-hazard", LESJA, "text_en", "Lesja: orange flood and landslide level on 10 October.", False, "Flood is not part of this warning.", "dev"),
    ("bad-list-includes-yellow", GRAN, "text_en", "Gran: orange flood level on 3 and 4 October.", False, "3 October is yellow.", "dev"),
    # external review 2026-10-28 (diagnostic sentences; Hamar flood yellow 29 Oct, orange 30 Oct)
    ("ext-bad-colour-in-other-sentence-en", HAMAR, "text_en", "Hamar has an orange flood warning. It applies on 29 October.", False, "Orange is attached to 29 Oct across a sentence break.", "dev"),
    ("ext-bad-colour-in-other-sentence-nb", HAMAR, "text_nb", "Hamar har oransje flomvarsel. Det gjelder 29. oktober.", False, "Orange is attached to 29 Oct across a sentence break.", "dev"),
    ("ext-good-colour-after-date-en", HAMAR, "text_en", "Hamar: the flood warning on 29 October is yellow, and on 30 October it is orange.", True, "Colour follows the date it describes.", "dev"),
    ("ext-good-colour-after-date-nb", HAMAR, "text_nb", "Hamar: flomvarselet 29. oktober er gult, og 30. oktober er oransje.", True, "Colour follows the date it describes.", "dev"),
    ("ext-good-henholdsvis", HAMAR, "text_nb", "Hamar: gult og oransje flomnivå 29. og 30. oktober, henholdsvis.", True, "'Henholdsvis' pairs in order.", "dev"),
    ("ext-bad-negation", HAMAR, "text_en", "Hamar: the flood level on 30 October is not yellow but red.", False, "Red is not in the source.", "dev"),
    ("ext-good-semicolon", HAMAR, "text_en", "Hamar flood: 29 October yellow; 30 October orange.", True, "Colours follow their dates across a semicolon.", "dev"),
    # held out: written before the run, not used to tune the validator
    ("heldout-good-weekday", GRAN, "text_nb", "Gran: fredag 3. oktober gult nivå, lørdag 4. oktober oransje nivå for flom.", True, "Weekday names plus correct pairs.", "heldout"),
    ("heldout-bad-colour-after-date", GRAN, "text_en", "Gran flood: 3 October orange, 4 October orange.", False, "Colour written after the date; 3 Oct is yellow.", "heldout"),
    ("heldout-bad-through", GRAN, "text_en", "Gran: orange flood level 3 through 5 October.", False, "Range through yellow days.", "heldout"),
    ("heldout-good-en-lowercase-range", LESJA, "text_en", "Lesja: orange landslide warning from October 10 to October 11.", True, "Both days orange, month-first dates.", "heldout"),
    ("heldout-bad-ingen-fare", LESJA, "text_nb", "Lesja: oransje nivå for jordskred 10. oktober, ingen fare 11. oktober.", False, "'No danger' contradicts the source.", "heldout"),
    ("heldout-bad-no-colour-wrong-hint", GRAN, "text_en", "Gran: the highest flood level applies on 3, 4 and 5 October.", False, "Implies the maximum on yellow days without a colour word.", "heldout"),
]
cases = [{"id": i, "item": it, "field": f, "text": t, "should_accept": a, "why": w, "split": s, "reviewed_by": []}
         for i, it, f, t, a, w, s in V]
(ROOT / "eval" / "validator_cases.json").write_text(json.dumps(
    {"note": "Labels are by meaning, decided by the project team; reviewed_by lists who checked each label.",
     "cases": cases}, ensure_ascii=False, indent=1), encoding="utf-8")
print(len(cases), "validator cases")
