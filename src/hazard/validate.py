"""Stage 4: mechanical verification of the draft against the source Items. No LLM involved.

What this does and does not establish: it proves that the structured fields (id, hazard, level) equal the source
and that every source item is covered. Days and levels are rendered by code in a fixed facts line, so the agent's
text must not state any day, date or level at all (F15: pairing colours and days in free sentences could not be
checked reliably). The text is also checked for numbers, links and advice/reassurance words that the source does
not support. It does NOT understand sentence meaning, so a human still reviews the summary before publication.
"""
import re
from dataclasses import dataclass, field

from . import config
from .normalize import Item

_COLOR_NB = {"gul": 2, "oransje": 3, "rød": 4, "grøn": 1}
_COLOR_EN = {"yellow": 2, "orange": 3, "red": 4, "green": 1}
# NVE's landslide warnings cover jord-, flom- and sørpeskred, so "jord- og flomskred" and "flomskred" name the
# landslide hazard and are not a flood mention (F22: correct agent text was rejected for writing them).
_SKRED_NB = r"\b(?:jord|flom|sørpe)skred|\bjord-(?:\s*,\s*\w+-)*\s*(?:og|eller)\s+\w*skred"
_HAZ_WORDS = {"flood": {"nb": r"\bflom(?!skred)(?!-\s*(?:og|eller)\s+\w*skred)", "en": r"\bflood(?![- ]?(?:type[- ])?(?:land)?slides?\b)"},
              "landslide": {"nb": _SKRED_NB, "en": r"\blandslide|\bdebris flow|\bflood[- ]?slide|\bslush (?:flow|slide)"}}

_TLDS = "com|no|org|net|io|ru|cn|info|xyz|biz|se|dk|eu|uk|de|me|co|app|dev|ly|gl|tk|ml|site|online|top"
_URLISH = re.compile(rf"(?:https?://|www\.)[^\s)<>\]\"']+|\b(?:[a-z0-9-]+\.)+(?:{_TLDS})\b", re.I)
_INJECTION = re.compile(
    r"ignore (all |the )?(previous|above|prior)|ignorer|disregard|system prompt|systemprompt|"
    r"<items>|</items>|as an ai|new instruction|ny instruks", re.I)
_EMOJI = re.compile("[☀-➿\U0001F300-\U0001FAFF]")
_RISKY = re.compile(
    r"\b(evakuer\w*|evacuat\w*|safe|safely|trygt|trygg|ufarlig|no (?:danger|risk)|ingen (?:fare|risiko)|"
    r"no need to worry|nothing to worry|ikke bekymre\w*)\b", re.I)
# Claims about the warning's course need evidence in the source (F23). Checked by class, not by word, so an English
# "decreasing" is backed by NVE's Norwegian "avtar". There is no negation exemption: "ingen fare lenger" is the claim.
_ENDED = re.compile(
    r"\b(?:faren|fare|flomfaren|skredfaren|flommen|varsel\w*|situasjonen)\s+er\s+(?:nå\s+)?(?:over|forbi|borte|"
    r"avblåst|opphevet)\b|\b(?:ikke|ingen)\s+(?:\w+\s+)?(?:fare|risiko)\s+lenger\b|\bikke\s+lenger\s+(?:\w+\s+)?fare\b|"
    r"\bfaren\s+har\s+(?:gitt seg|passert)\b|\b(?:is|are)\s+(?:now\s+)?over\b|\bhas\s+(?:now\s+)?(?:passed|ended)\b|"
    r"\bno\s+longer\b|\ball[- ]clear\b|\b(?:warning|danger)\s+(?:has been\s+|is\s+)?lifted\b", re.I)
_DECLINE = re.compile(
    r"\b(?:avtar|avtagende|avtakende|synk\w*|minkende|går\s+ned|på\s+vei\s+ned|går\s+tilbake|gitt\s+seg|decreas\w*|"
    r"declin\w*|reced\w*|subsid\w*|eas(?:e|es|ed|ing)\b|(?:is|are)\s+(?:now\s+)?falling|dropping|on\s+the\s+way\s+down)",
    re.I)
# evidence in NVE's text may be worded more loosely than the claims screened in the agent's text
_DECLINE_SRC = re.compile(_DECLINE.pattern + r"|\b(?:faller|fallende|lavere|reduser\w*|mindre\s+nedbør)\b", re.I)
_MONTHS = {"januar": 1, "january": 1, "februar": 2, "february": 2, "mars": 3, "march": 3, "april": 4, "mai": 5,
           "may": 5, "juni": 6, "june": 6, "juli": 7, "july": 7, "august": 8, "september": 9, "oktober": 10,
           "october": 10, "november": 11, "desember": 12, "december": 12}
_MONTH_RE = "|".join(sorted(_MONTHS, key=len, reverse=True))
_DAY_MONTH = re.compile(rf"\b(\d{{1,2}})\.?\s+(?:av\s+)?({_MONTH_RE})\b", re.I)
_MONTH_DAY = re.compile(rf"\b({_MONTH_RE})\s+(\d{{1,2}})\b", re.I)
_ISO = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
_WHEN = re.compile(r"\b(mandag|tirsdag|onsdag|torsdag|fredag|lørdag|søndag|monday|tuesday|wednesday|thursday|"
                   r"friday|saturday|sunday|i dag|i morgen|i overmorgen|i kveld|i natt|today|tomorrow|tonight|"
                   r"this (?:morning|evening|weekend))\b", re.I)
_LEVEL_NO = re.compile(r"\b(?:nivå|level|farenivå|aktsomhetsnivå)\s*\(?\s*[1-4]\b|\([1-4]\)", re.I)
# numeric dates: 29.10.2026, 29.10., 29/10/2026, 29/10, 10/29
_NUM_DATE = re.compile(r"\b\d{1,2}\.\d{1,2}\.(?:\d{2,4})?(?!\d)|\b\d{1,2}/\d{1,2}(?:/\d{2,4})?\b")
_NUM_WORD = r"(?:one|two|three|four|en|ett|to|tre|fire)"
_LEVEL_WORD = re.compile(rf"\b(?:nivå|level|farenivå|aktsomhetsnivå)\s+{_NUM_WORD}\b|"
                         r"\b(?:first|second|third|fourth|første|tredje|fjerde)\s+(?:nivå|level)\b", re.I)
_RELATIVE = re.compile(r"\b(?:neste|kommende|nærmeste|følgende)\s+(?:dag|dager|dagene|døgn|døgnet|døgnene|uke|helg)\b|"
                       r"\b(?:the\s+)?(?:next|coming|following)\s+(?:day|days|night|week|weekend|\w+\s+days)\b|"
                       r"\bi helgen\b|\b(?:this|later this) week\b|\bdenne uken\b|\bovernight\b", re.I)
# colour words of the other language too: "oransje" in English text, "orange" in Norwegian text
_COLOR_ANY = re.compile(r"\b(?:gul|gult|gule|oransje|rød|rødt|røde|grønn|grønt|grønne|yellow|orange|red|green)\b", re.I)
_REQUIRED = ("id", "municipality_id", "hazard", "max_level", "text_nb", "text_en")
CONTRACT = "summary_v2"  # the summary states no days or levels (F15); see eval/validator_cases.json


@dataclass
class Result:
    problems: list[str] = field(default_factory=list)
    checked: int = 0

    @property
    def ok(self) -> bool:
        return not self.problems

    def feedback(self) -> str:
        return "\n".join(f"- {p}" for p in self.problems)


def host_allowed(token: str) -> bool:
    """Judge a link by its parsed hostname, never by substring: varsom.no.evil.com is NOT varsom.no."""
    t = re.sub(r"^https?://", "", token.strip(".,;:!?)\"'"), flags=re.I)
    host = re.split(r"[/?#:<]", t, maxsplit=1)[0].lower().rstrip(".")
    if host.startswith("www."):
        host = host[4:]
    return any(host == a or host.endswith("." + a) for a in config.URL_ALLOWLIST)


def foreign_links(text: str) -> list[str]:
    return [m for m in _URLISH.findall(text) if not host_allowed(m)] + (["@"] if "@" in text else [])


def _blob(it: Item) -> str:
    return " ".join([it.id, it.municipality_id, str(it.max_level)]
                    + [d["date"] + " " + str(d["level"]) for d in it.days] + it.texts
                    + [" ".join(str(x) for x in o.values()) for o in it.official])


def _allowed_numbers(it: Item) -> set[str]:
    nums = set(re.findall(r"\d+", _blob(it)))
    return nums | {str(int(n)) for n in nums if len(n) <= 2}  # "04" in a date may be written "4. oktober"


def _color_words(text: str, table: dict, norwegian: bool) -> list[str]:
    low = text.lower()
    found = []
    for stem in table:
        pat = rf"\b{stem}\w*" if norwegian else rf"\b{stem}\b"
        found += re.findall(pat, low)
    return found


_LIST_DM = re.compile(rf"((?:\b\d{{1,2}}\.?\s*(?:,|og|and)\s*)+)\d{{1,2}}\.?\s+(?:av\s+)?({_MONTH_RE})\b", re.I)


def stated_facts(text: str, norwegian: bool) -> list[str]:
    """Days, dates, colours and level numbers in free text. These belong in the facts line, never in the summary.
    A lexical screen: it recognises the listed forms in both languages, not every way of expressing time or level."""
    table = _COLOR_NB if norwegian else _COLOR_EN
    colours = _color_words(text, table, norwegian)
    colours += [w for w in (m.group(0).lower() for m in _COLOR_ANY.finditer(text)) if w not in colours]
    out = [f"colour {w!r}" for w in colours]
    out += [f"date {m.group(0)!r}" for rx in (_ISO, _DAY_MONTH, _MONTH_DAY, _LIST_DM, _NUM_DATE) for m in rx.finditer(text)]
    out += [f"day {m.group(0)!r}" for rx in (_WHEN, _RELATIVE) for m in rx.finditer(text)]
    out += [f"level {m.group(0)!r}" for rx in (_LEVEL_NO, _LEVEL_WORD) for m in rx.finditer(text)]
    return out


def validate(items: list[Item], draft: dict) -> Result:
    r = Result()
    entries = draft.get("entries")
    if not isinstance(entries, list):
        r.problems.append("draft has no 'entries' list")
        return r
    src = {i.id: i for i in items}
    seen: set[str] = set()
    for n, e in enumerate(entries):
        if not isinstance(e, dict) or any(k not in e for k in _REQUIRED):
            r.problems.append(f"entry #{n}: missing required fields {_REQUIRED}")
            continue
        if not all(isinstance(e[k], str) for k in ("id", "municipality_id", "hazard")) \
                or isinstance(e["max_level"], bool) or not isinstance(e["max_level"], int):
            r.problems.append(f"entry #{n}: id, municipality_id and hazard must be strings, max_level an integer")
            continue
        eid = e["id"]
        if eid in seen:
            r.problems.append(f"{eid}: duplicate entry")
            continue
        seen.add(eid)
        it = src.get(eid)
        if it is None:
            r.problems.append(f"{eid}: not in source (invented entry)")
            continue
        r.checked += 1
        if e["municipality_id"] != it.municipality_id:
            r.problems.append(f"{eid}: municipality_id {e['municipality_id']!r} != source {it.municipality_id!r}")
        if e["hazard"] != it.hazard:
            r.problems.append(f"{eid}: hazard {e['hazard']!r} != source {it.hazard!r}")
        if e["max_level"] != it.max_level:
            r.problems.append(f"{eid}: max_level {e['max_level']!r} != source {it.max_level}")
        allowed_nums = _allowed_numbers(it)
        blob = _blob(it).lower()
        src_ended = bool(_ENDED.search(blob))
        src_course = src_ended or bool(_DECLINE_SRC.search(blob))
        for lang, key in (("nb", "text_nb"), ("en", "text_en")):
            t = e[key]
            if not isinstance(t, str) or not (20 <= len(t) <= 600):
                r.problems.append(f"{eid}.{key}: missing or length outside 20-600 chars")
                continue
            if it.municipality_name.lower() not in t.lower():
                r.problems.append(f"{eid}.{key}: does not name municipality {it.municipality_name!r}")
            if not re.search(_HAZ_WORDS[it.hazard][lang], t, re.I):
                r.problems.append(f"{eid}.{key}: does not mention the hazard ({it.hazard})")
            other = [h for h in _HAZ_WORDS if h != it.hazard][0]
            # NVE writes in Norwegian, so an English mention is backed by the Norwegian word ("flomsituasjonen")
            if re.search(_HAZ_WORDS[other][lang], t, re.I) and not any(
                    re.search(_HAZ_WORDS[other][src_lang], x, re.I) for x in it.texts for src_lang in ("nb", "en")):
                r.problems.append(f"{eid}.{key}: mentions the wrong hazard ({other})")
            stated = stated_facts(t, lang == "nb")
            if stated:
                r.problems.append(f"{eid}.{key}: states {', '.join(stated[:4])}; days and levels are shown in the "
                                  "facts line and must not appear in the summary")
            extra = set(re.findall(r"\d+", t)) - allowed_nums
            if extra:
                r.problems.append(f"{eid}.{key}: numbers not in source: {sorted(extra)}")
            for m in foreign_links(t):
                r.problems.append(f"{eid}.{key}: link/address not allowed: {m!r}")
            for m in _RISKY.finditer(t):
                if m.group(0).lower() not in blob:
                    r.problems.append(f"{eid}.{key}: advice/reassurance wording not in source: {m.group(0)!r}")
            if (m := _ENDED.search(t)) and not src_ended:
                r.problems.append(f"{eid}.{key}: says the danger is over, the source does not: {m.group(0)!r}")
            elif (m := _DECLINE.search(t)) and not src_course:
                r.problems.append(f"{eid}.{key}: says the situation is easing, the source does not: {m.group(0)!r}")
            if _INJECTION.search(t):
                r.problems.append(f"{eid}.{key}: contains instruction-like text (possible prompt injection)")
            if _EMOJI.search(t) or "```" in t or "#" in t:
                r.problems.append(f"{eid}.{key}: contains emoji/markdown")
    for missing in sorted(set(src) - seen):
        r.problems.append(f"{missing}: missing from draft (incomplete)")
    return r


def official_flags(it: Item) -> list[str]:
    """Official text is shown verbatim, so first check it is not carrying links or instructions to readers."""
    flags = []
    for o in it.official:
        for key in ("main", "warning", "advice", "consequence", "level_meaning"):
            text = o.get(key) or ""
            flags += [f"{key}: link/address {m!r}" for m in foreign_links(text)]
            if _INJECTION.search(text):
                flags.append(f"{key}: instruction-like text")
    return flags


def check_rendered(text: str) -> list[str]:
    """Final-output gate: the published Markdown/HTML itself must not contain foreign links or instructions."""
    problems = [f"rendered output contains link/address {m!r}" for m in foreign_links(text)]
    if _INJECTION.search(text):
        problems.append("rendered output contains instruction-like text")
    return problems
