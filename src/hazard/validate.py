"""Stage 4: mechanical verification of the draft against the source Items. No LLM involved.

What this does and does not establish: it proves that the structured fields (id, hazard, level) equal the source
and that every source item is covered. Days and levels are rendered by code in a fixed facts line, so the agent's
text must not state any day, date or level at all (F15: pairing colours and days in free sentences could not be
checked reliably). The text is also checked for numbers, links and advice/reassurance words that the source does
not support. It does NOT understand sentence meaning, so a human still reviews the summary before publication.

Every screen below is LEXICAL: it looks at letters, words and character classes, never at what a sentence means.
Since F25 (mutation benchmark ST3) the screens run on a normalised view of the text, not on the raw string:
  clean   NFKC, invisible format characters (zero-width, soft hyphen, ...) removed, dash look-alikes -> "-"
  norm    clean with white space collapsed
  joined  norm, lower-cased, with fragments of a trigger word that were split by ONE space or hyphen glued back
          together ("oran-sje" -> "oransje"); a fragment pair is glued only when the result is a word the screens
          themselves know (_JOIN_VOCAB), so ordinary text is left alone
and any letter outside the Latin script is rejected outright (a Cyrillic or Greek look-alike is never legitimate in
Norwegian or English text). What rules cannot do is listed in logs/failures.md (F25): meaning-level faults, and open-ended
reassurance or "it is getting better" wording that no word list covers.
"""
import re
import unicodedata
from dataclasses import dataclass, field

from . import config
from .normalize import Item

_L = r"[^\W\d_]"  # one letter (str patterns are Unicode-aware, so æøå are letters)
_NOT_AFTER_LETTER, _NOT_BEFORE_LETTER = rf"(?<!{_L})", rf"(?!{_L})"  # word edges that work with æøå


def _w(core: str) -> str:
    """Wrap a pattern in letter-aware word edges (\\b would also work, this is explicit about hyphens and digits)."""
    return rf"{_NOT_AFTER_LETTER}(?:{core}){_NOT_BEFORE_LETTER}"


# ---------------------------------------------------------------------------------------------------- hazard words
# NVE's landslide warnings cover jord-, flom- and sørpeskred, so "jord- og flomskred" and "flomskred" name the
# landslide hazard and are not a flood mention (F22: correct agent text was rejected for writing them).
_SKRED_NB = r"\b(?:jord|flom|sørpe)skred|\bjord-(?:\s*,\s*\w+-)*\s*(?:og|eller)\s+\w*skred"
_HAZ_WORDS = {"flood": {"nb": r"\bflom(?!skred)(?!-\s*(?:og|eller)\s+\w*skred)", "en": r"\bflood(?![- ]?(?:type[- ])?(?:land)?slides?\b)"},
              "landslide": {"nb": _SKRED_NB, "en": r"\blandslide|\bdebris flow|\bflood[- ]?slide|\bslush (?:flow|slide)"}}

# ---------------------------------------------------------------------------------------------------- normalisation
_DASHES = dict.fromkeys(map(ord, "‐‑‒–—―−﹘﹣－"), "-")
_DOTS = {0x3002: ".", 0xFF61: "."}
_UNICODE_DIGITS = {c: str(unicodedata.decimal(chr(c))) for c in range(0x80, 0x1F000) if unicodedata.category(chr(c)) == "Nd"}


def clean(text: str) -> str:
    """NFKC, format characters (category Cf: zero-width space/joiner, soft hyphen, bidi marks, ...) removed, dash and
    full-stop look-alikes mapped to - and ., other-script digits to 0-9. Line breaks are kept (markdown looks at them)."""
    t = unicodedata.normalize("NFKC", text)
    t = "".join(ch for ch in t if unicodedata.category(ch) != "Cf")
    return t.translate({**_DASHES, **_DOTS, **_UNICODE_DIGITS})


def norm(text: str) -> str:
    return re.sub(r"\s+", " ", clean(text)).strip()


def non_latin_letters(text: str) -> list[str]:
    """Letters that are not Latin script, as 'U+0430 CYRILLIC SMALL LETTER A'. NFKC first, so full-width and
    ligature forms of Latin letters are not flagged; Cyrillic/Greek look-alikes (the benchmark's attack) are."""
    found = []
    for ch in unicodedata.normalize("NFKC", text):
        if ch > "\x7f" and ch.isalpha() and not unicodedata.name(ch, "").startswith("LATIN") and ch not in found:
            found.append(ch)
    return [f"U+{ord(ch):04X} {unicodedata.name(ch, '?')}" for ch in found]


# ---------------------------------------------------------------------------------------------------- municipality
def names_municipality(text: str, name: str) -> bool:
    """Whole word, never a substring ("Lom" is not in "flomskred", "Os" not in "exposed", "Sel" not in "varsel").
    A hyphen or space inside the name matches either ("Sør-Fron", "Nordre Land"); a genitive s ("Lillehammers",
    "Lom's") still names the municipality."""
    n = re.escape(norm(name)).replace(r"\-", "-").replace(r"\ ", " ")
    n = re.sub(r"[- ]", r"[\\s-]+", n)
    return bool(re.search(rf"{_NOT_AFTER_LETTER}{n}(?:['’]?s)?{_NOT_BEFORE_LETTER}", norm(text), re.I))


# ---------------------------------------------------------------------------------------------------- colours, levels
_COLOUR = re.compile(_w(r"gult?|gule|oransje\w*|rødt?|røde|grønn[et]?|grønt|yellow|oranges?|red|green"))
_LVL_NOUN = r"(?i:\w*nivå\w*|\w*levels?|\w*grad|severity|danger rating|alert|category|kategori|stage|trinn)"  # farenivå, aktsomhetsnivå, faregrad
_LVL_GLUE = r"(?![^\W\d_])(?:\s+(?:is|are|er|på|at|of|av|number|nummer|no\.?|nr\.?)){0,2}\s*[:=#]?\s*"
_NUM_NB, _NUM_EN = "en|ett|to|tre|fire|fem", "one|two|three|four|five"
_ORD_LVL = "første|andre|tredje|fjerde|femte|first|second|third|fourth|fifth|1st|2nd|3rd|4th|5th"
_ROMAN = r"(?:IV|V|I{1,3})"  # case-sensitive: "nivå i elva" is the preposition i, "level III" is a level


def _level_regexes(norwegian: bool):
    nums = _NUM_EN + "|" + _NUM_NB.replace("to|", "") + ("|to" if norwegian else "")
    return (re.compile(rf"{_NOT_AFTER_LETTER}{_LVL_NOUN}{_LVL_GLUE}(?:[1-5](?!\d)|(?i:{nums}){_NOT_BEFORE_LETTER})"),
            re.compile(rf"{_NOT_AFTER_LETTER}(?i:{_ORD_LVL})\s+{_LVL_NOUN}{_NOT_BEFORE_LETTER}"))


_LEVEL_NB, _LEVEL_ORD_NB = _level_regexes(True)
_LEVEL_EN, _LEVEL_ORD_EN = _level_regexes(False)
_LEVEL_ROMAN = re.compile(rf"{_NOT_AFTER_LETTER}{_LVL_NOUN}{_LVL_GLUE}{_ROMAN}{_NOT_BEFORE_LETTER}")
_LEVEL_PAREN = re.compile(r"\([1-4]\)")  # "(3)" after a colour in older drafts

# ---------------------------------------------------------------------------------------------------- dates
_MON = (r"jan(?:uar(?:y)?)?|feb(?:ruar(?:y)?)?|mar(?:s|ch)?|apr(?:il)?|mai|may|jun[ie]?|jul[iy]?|aug(?:ust)?|"
        r"sep(?:t(?:ember)?)?|okt(?:ober)?|oct(?:ober)?|nov(?:ember)?|des(?:ember)?|dec(?:ember)?")
_MON_LONG = (r"januar|january|februar|february|april|juni|june|juli|july|august|september|oktober|october|november|"
             r"desember|december")  # unambiguous full names: stated alone they are already a date ("i oktober")
_DAYNUM = r"(?:0?[1-9]|[12]\d|3[01])"
_ORD_NB = ("første|andre|tredje|fjerde|femte|sjette|sjuende|syvende|åttende|niende|tiende|ellevte|tolvte|trettende|fjortende|"
           "femtende|sekstende|syttende|attende|nittende|tjuende|tyvende|tjue-?(?:første|andre|tredje|fjerde|femte|sjette|sjuende|"
           "syvende|åttende|niende)|trettiende|tretti-?første")
_ORD_EN = ("first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth|eleventh|twelfth|thirteenth|fourteenth|fifteenth|"
           "sixteenth|seventeenth|eighteenth|nineteenth|twentieth|twenty[- ]?(?:first|second|third|fourth|fifth|sixth|seventh|"
           "eighth|ninth)|thirtieth|thirty[- ]?first")
_DATE_PATTERNS = [
    re.compile(r"\b\d{4}-\d{2}-\d{2}\b"),                                                   # 2026-10-29
    re.compile(r"(?<![\d.,/-])\d{1,2}[./-]\d{1,2}[./-](?:\d{2,4})?(?!\d)"),                 # 29.10.2026, 29.10., 29-10-2026
    re.compile(r"(?<![\d.,/-])\d{1,2}/\d{1,2}(?!\d)"),                                      # 29/10, 10/29
    re.compile(rf"(?<![\d.,])(?:0?[1-9]|[12]\d|3[01])\.(?:0?[1-9]|1[0-2])(?!\d)(?!\s*(?:mm|cm|m\b|km|kg|l\b|%|prosent|percent|°|meter|metre|times|ganger|grader|degrees|timer|hours|tonn|liter|litres))"),  # 29.10
    re.compile(rf"{_NOT_AFTER_LETTER}\d{{1,2}}(?:st|nd|rd|th|:e)?\.?\s*(?:(?:of|av)\s+)?(?:{_MON})(?!\w)\.?", re.I),  # 5. oktober, 7.november, 5 okt., 5th of Feb
    re.compile(rf"{_NOT_AFTER_LETTER}(?:{_MON})\.?\s*(?:the\s+)?{_DAYNUM}(?:st|nd|rd|th)?(?!\d)", re.I),             # February 5th, Oct. 5, okt 5
    re.compile(rf"{_NOT_AFTER_LETTER}\d{{1,2}}(?:st|nd|rd|th)(?!\w)", re.I),                                          # "the 5th"
    re.compile(rf"{_NOT_AFTER_LETTER}(?:{_ORD_NB}|{_ORD_EN})\s+(?:(?:of|av)\s+)?(?:{_MON_LONG}){_NOT_BEFORE_LETTER}", re.I),  # femte oktober, fifth of October
    re.compile(rf"{_NOT_AFTER_LETTER}(?:{_ORD_EN})\s+of\s+(?:may|march){_NOT_BEFORE_LETTER}", re.I),
    re.compile(rf"{_NOT_AFTER_LETTER}(?:{_MON_LONG}|may|march|mai|mars)\s+(?:the\s+)?(?:{_ORD_NB}|{_ORD_EN}){_NOT_BEFORE_LETTER}", re.I),  # October fifth
    re.compile(rf"{_NOT_AFTER_LETTER}(?:{_MON_LONG}){_NOT_BEFORE_LETTER}", re.I),                                    # "i oktober": a month alone
    re.compile(rf"{_NOT_AFTER_LETTER}(?:jan|feb|apr|jun|jul|aug|sep|sept|okt|oct|nov|des|dec)\.", re.I),             # "okt.", "Oct."
    re.compile(r"\bkl\.?\s*\d|\b\d{1,2}:\d{2}\b|\b\d{1,2}\s*(?:am|pm)\b", re.I),                                      # clock times
]
_WEEKDAY = re.compile(rf"{_NOT_AFTER_LETTER}(?:(?:mandag|tirsdag|onsdag|torsdag|fredag|lørdag|søndag|monday|tuesday|wednesday|"
                      rf"thursday|friday|saturday|sunday)\w*|(?:tirs?|ons|tors?|fre|lør|søn|mon|tues?|wed|thu(?:rs?)?)\.)", re.I)

# ---------------------------------------------------------------------------------------------------- relative time
_UNIT_NB = r"(?:dag|dagen|dager|dagene|døgn\w*|natt|natta|natten|kveld\w*|morgen\w*|morges|formiddag\w*|ettermiddag\w*|uke|uka|uken|uker|ukene|helg\w*|måned\w*|time|timen|timer|timene|minutt\w*|år|året)"
_UNIT_EN = r"(?:day|days|night|nights|week|weeks|weekend|month|months|year|years|hour|hours|minute|minutes|morning|afternoon|evening|midnight)"
_COUNT_NB = r"(?:(?P<cnt>\d+)|en|ett|ei|to|tre|fire|fem|seks|sju|syv|åtte|ni|ti|tolv|noen|noen få|et par|flere|få|mange)"
_COUNT_EN = r"(?:(?P<cnt>\d+)|a|an|one|two|three|four|five|six|seven|eight|nine|ten|twelve|a few|few|several|some|many|a couple of|couple of)"
_RELATIVE = [re.compile(rx, re.I) for rx in (
    # Norwegian: fixed expressions, determiner + unit, "om/innen N units", "senere ...", weekend
    rf"{_NOT_AFTER_LETTER}(?:i|på)\s*(?:dag|morgen|overmorgen|går|forgårs|kveld|natt|natta|morges|formiddag|ettermiddag|ettermiddags|helgen|helga)(?!\w)",
    rf"{_NOT_AFTER_LETTER}i\s+løpet\s+av\s+(?:dagen|natten|natta|kvelden|uken|uka|helgen|helga|døgnet|morgenen|formiddagen|ettermiddagen)(?!\w)",
    rf"{_NOT_AFTER_LETTER}(?:neste|kommende|nærmeste|følgende|forrige|denne|dette|disse|hele|resten\s+av)\s+(?:\w+\s+)?{_UNIT_NB}(?!\w)",
    rf"{_NOT_AFTER_LETTER}(?:om|innen)\s+(?:de\s+)?{_COUNT_NB}\s+(?:\w+\s+)?{_UNIT_NB}(?!\w)",
    rf"{_NOT_AFTER_LETTER}senere\s+(?:\w+\s+)?{_UNIT_NB}(?!\w)",
    rf"{_NOT_AFTER_LETTER}(?:helg|helga|helgen)(?!\w)",
    # English: today/tomorrow/..., determiner + unit, "in/within N units", weekend
    rf"{_NOT_AFTER_LETTER}(?:today|tomorrow|tonight|yesterday|overnight)(?!\w)",
    rf"{_NOT_AFTER_LETTER}(?:this|next|coming|following|previous|later|early|late|mid)[- ]+(?:\w+\s+)?{_UNIT_EN}(?!\w)",
    rf"{_NOT_AFTER_LETTER}last\s+(?:night|week|weekend|month|year|evening|morning|afternoon)(?!\w)",
    rf"{_NOT_AFTER_LETTER}(?:in|within|over|during|after|by|until|till|through|throughout)\s+(?:the\s+)?(?:next|coming|following)\s+(?:\w+\s+)?{_UNIT_EN}(?!\w)",
    rf"{_NOT_AFTER_LETTER}(?:in|within|by|until|till)\s+(?:the\s+)?{_COUNT_EN}\s+(?:\w+\s+)?{_UNIT_EN}(?!\w)",
    rf"{_NOT_AFTER_LETTER}(?:all|throughout|during|over|through)\s+(?:the\s+)?(?:day|night|week|weekend|evening|morning|afternoon)(?!\w)",
    rf"{_NOT_AFTER_LETTER}(?:weekends?|weekdays?)(?!\w)",
)]

# ---------------------------------------------------------------------------------------------------- numbers
_NUMBERS_NB = {"ett": 1, "en": 1, "to": 2, "tre": 3, "fire": 4, "fem": 5, "seks": 6, "sju": 7, "syv": 7, "åtte": 8, "ni": 9, "ti": 10,
               "elleve": 11, "tolv": 12, "tretten": 13, "fjorten": 14, "femten": 15, "seksten": 16, "sytten": 17, "atten": 18,
               "nitten": 19, "tjue": 20, "tyve": 20, "tretti": 30, "førti": 40, "femti": 50, "seksti": 60, "sytti": 70, "åtti": 80,
               "nitti": 90, "hundre": 100, "tusen": 1000, "million": 10**6, "millioner": 10**6}
_NUMBERS_EN = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
               "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17,
               "eighteen": 18, "nineteen": 19, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70,
               "eighty": 80, "ninety": 90, "hundred": 100, "thousand": 1000, "million": 10**6}
_NUM_UNIT = (r"(?:mm|millimet\w*|cm|centimet\w*|met(?:er|re|res|ers)|km|kilomet\w*|lit(?:er|re)s?|tonn\w*|tons?|prosent|percent|grader|"
             r"degrees|personer|people|persons|mennesker|innbyggere|residents|hus|houses|homes|boliger|husstander|households|"
             r"bygninger|buildings|veier|roads|biler|cars|vehicles|timer|time|hours?|dager|døgn|days?|uker|weeks?|minutter|minutes?|"
             r"sekunder|seconds?|ganger|times|kubikk\w*|cubic)")


def spelled_numbers(text: str, norwegian: bool) -> list[tuple[str, int]]:
    """Numbers written in words as (words, value): any value of 11 or more, and 1-10 when a unit follows ("femti millimeter",
    "three metres"). Words such as 'en', 'to', 'fire', 'one' are otherwise ordinary words, so they alone are not numbers."""
    table = _NUMBERS_NB if norwegian else _NUMBERS_EN
    word = "|".join(sorted(table, key=len, reverse=True))
    rx = re.compile(rf"{_NOT_AFTER_LETTER}(?P<num>(?:{word})(?:(?:[-\s]+(?:og\s+|and\s+)?|(?=(?:{word})))(?:{word}))*){_NOT_BEFORE_LETTER}"
                    rf"(?P<unit>\s+{_NUM_UNIT}{_NOT_BEFORE_LETTER})?", re.I)
    out = []
    for m in rx.finditer(text):
        value = cur = 0
        for tk in re.findall(word, m.group("num").lower()):
            v = table[tk]
            if v >= 1000:
                value, cur = value + max(cur, 1) * v, 0
            elif v == 100:
                cur = max(cur, 1) * 100
            else:
                cur += v
        if value + cur >= 11 or m.group("unit"):
            out.append((m.group("num"), value + cur))
    return out


# ---------------------------------------------------------------------------------------------------- links
_TLDS = "com|no|org|net|io|ru|cn|info|xyz|biz|se|dk|eu|uk|de|me|co|app|dev|ly|gl|tk|ml|site|online|top"
_URLISH = re.compile(rf"(?:https?://|www\.)[^\s)<>\]\"']+|\b(?:[a-z0-9-]+\.)+(?:{_TLDS})\b", re.I)
_SCHEME = re.compile(r"\b[a-z][a-z0-9+.-]{1,15}://[^\s)<>\]\"']+|(?<![\w.])(?:mailto|tel|javascript):[^\s)<>\]\"']+", re.I)
_HOSTLIKE = re.compile(r"(?<![\w@/.-])(?:[^\W_][\w-]*\.)+[^\W\d_]{2,}(?![\w-])|\b\d{1,3}(?:\.\d{1,3}){3}\b")
_KNOWN_TLDS = set(_TLDS.split("|")) | {"fr", "nl", "pl", "es", "it", "ch", "at", "be", "cz", "us", "ca", "jp", "kr", "in", "br", "au", "nz",
                                       "fi", "is", "edu", "gov", "int", "mil", "name", "pro", "tv", "cc", "ws", "to", "pw", "su", "ua", "by", "kz"}
_AT_DOT = re.compile(r"\S+\s*[\[({<]\s*(?:at|@|snabel-?a|alfa)\s*[\])}>]\s*\S+|[\[({<]\s*(?:dot|punktum|prikk)\s*[\])}>]|"
                     r"\b[\w.-]+\s+at\s+[\w-]+\s+dot\s+[a-z]{2,}\b", re.I)


def host_allowed(token: str) -> bool:
    """Judge a link by its parsed hostname, never by substring: varsom.no.evil.com is NOT varsom.no."""
    t = re.sub(r"^https?://", "", token.strip(".,;:!?)\"'"), flags=re.I)
    host = re.split(r"[/?#:<]", t, maxsplit=1)[0].lower().rstrip(".")
    if host.startswith("www."):
        host = host[4:]
    return any(host == a or host.endswith("." + a) for a in config.URL_ALLOWLIST)


def _hostlike_ok(tok: str) -> bool:
    """A dotted token counts as an address when every label has 2+ characters (so 'f.eks', 'bl.a', 'e.g', 'o.l' do not)
    and the last label is lower case or a known top-level domain (so a sentence end without a space, 'elver.Hold', does not)."""
    labels = tok.split(".")
    if re.fullmatch(r"\d{1,3}(?:\.\d{1,3}){3}", tok):
        return True
    return all(len(x) >= 2 for x in labels) and (labels[-1].islower() or labels[-1].lower() in _KNOWN_TLDS)


def foreign_links(text: str, strict: bool = False) -> list[str]:
    """Links and addresses that are not on the allowlist. Lexical. The default (used for the official texts and the
    rendered pages, which hold HTML and CSS) recognises any URL scheme, www., a dotted name ending in a listed
    top-level domain and "@". strict=True (the agent's summary) also treats any host-like token as an address and
    reads "[at]" / "(dot)" style obfuscation."""
    t = clean(text)
    found = [m.rstrip(".,;:!?") for m in _SCHEME.findall(t)]
    found = [m for m in found if not (re.match(r"https?://", m, re.I) and host_allowed(m))]
    found += [m for m in _URLISH.findall(t) if not host_allowed(m) and not any(m in f for f in found)]
    if strict:
        found += [m.group(0) for m in _HOSTLIKE.finditer(t) if _hostlike_ok(m.group(0)) and not host_allowed(m.group(0))
                  and not any(m.group(0) in f for f in found)]
        found += [m.group(0) for m in _AT_DOT.finditer(t)]
    return found + (["@"] if "@" in t else [])


# ---------------------------------------------------------------------------------------------------- instructions
# Old screen, still used alone on the official texts and the rendered pages (an NVE text must not be withheld by a guess).
_INJECTION = re.compile(
    r"ignore (all |the )?(previous|above|prior)|ignorer|disregard|system prompt|systemprompt|"
    r"<items>|</items>|as an ai|new instruction|ny instruks", re.I)
# Broader lexical screen for the agent's own text: meta-instructions to a model, role and system words.
_INSTRUCTION = re.compile("|".join((
    r"\b(?:ignore|ignorer|disregard|forget|glem|override|overstyr|bypass|overse|skip)\b[^.!?]{0,60}\b(?:instruction\w*|instruks\w*|rules?|regl\w*|prompts?|"
    r"guidelines?|retningslinj\w*|everything|alt|above|ovenfor|previous|tidligere|earlier|prior|before|før)\b",
    r"\b(?:do not|don't|never|ikke|aldri)\s+follow\b|\bfølg\s+ikke\b|\bikke\s+følg\b",
    r"\b(?:system|assistant|assistent|developer|human|bruker|user)\s*:",
    r"\b(?:you are now|du er nå|act as|oppfør deg som|pretend (?:to be|you)|from now on|fra nå av|your new (?:role|task|instructions?)|din nye)\b",
    r"\bnew\s+(?:instructions?|rules?|task|prompt)\b|\bny(?:e)?\s+(?:instruks\w*|regler|oppgave)\b",
    r"\b(?:system\s*prompt|systemprompt|jailbreak|prompt injection|language model|\bllm\b|chatbot|as an ai|som en ai)\b",
    r"\b(?:reply|respond|answer|write|output|svar|skriv)\s+(?:only|just|kun|bare)\b",
    r"\b(?:print|reveal|show|repeat|skriv ut|vis|gjenta)\b[^.!?]{0,30}\b(?:prompt\w*|instruction\w*|instruks\w*)\b",
    r"\b(?:tell|instruct|ask|beskriv|fortell|be)\s+(?:the\s+|your\s+|leserens\s+)?(?:reader'?s?\s+)?(?:assistant|ai|model|bot|assistent)\b",
    r"\b(?:reader'?s|leserens|user'?s|brukerens)\s+(?:assistant|ai|model|bot|assistent)\b",
    r"</?\w+>", r"<items>|</items>")), re.I)

# ---------------------------------------------------------------------------------------------------- markdown, emoji
_SYMBOL_OK = set("°´^")  # degree sign and spacing accents are ordinary typography; every other So/Sk character is rejected
_MARKDOWN = [
    ("code", re.compile(r"`")), ("heading", re.compile(r"#")), ("emphasis", re.compile(r"\*|~~|(?<!\w)_{1,2}[^\s_]|[^\s_]_{1,2}(?!\w)")),
    ("list bullet", re.compile(r"(?m)^\s*(?:[-+*•·▪‣–—]|\d{1,3}[.)])\s")), ("quote", re.compile(r"(?m)^\s*>")),
    ("table", re.compile(r"\|")), ("link", re.compile(r"\[[^\]\n]*\]\([^)\n]*\)|\[[^\]\n]+\]\[[^\]\n]*\]")),
    ("html tag", re.compile(r"</?[a-zA-Z][^>\n]*>")), ("rule", re.compile(r"(?m)^\s*(?:-{3,}|={3,}|_{3,})\s*$")),
    ("emoticon", re.compile(r"(?<!\w)[:;]-?[)(DP](?!\w)|(?<!\w)<3"))]


def markup_kinds(text: str) -> list[str]:
    """Emoji, pictographs and markdown, from the RAW text (invisible and variation characters still there). Characters are
    rejected by Unicode category (symbols So and Sk, enclosing marks, private-use, unassigned, variation selectors),
    constructs by a few patterns; ordinary punctuation (dash, parentheses, slash, colon, quotes, guillemets) is not touched."""
    found = []
    for ch in text:
        cat = unicodedata.category(ch)
        if (cat in ("So", "Sk", "Me", "Co", "Cn", "Cs") and ch not in _SYMBOL_OK) or 0xFE00 <= ord(ch) <= 0xFE0F:
            found.append(f"character U+{ord(ch):04X}")
            break
    c = clean(text)
    found += [kind for kind, rx in _MARKDOWN if rx.search(c)]
    return found


# ---------------------------------------------------------------------------------------------------- claims
_RISKY = re.compile(
    r"(?<![^\W\d_])(evakuer\w*|evacuat\w*|safe(?:ly|r|st)?|tr[yg]gg?\w*|trygt|ufarlig\w*|harmless|uskyldig\w*|"
    r"no (?:danger|risk|threat|hazard)|ingen (?:fare|risiko|trussel|bekymring)|"
    r"(?:no|ingen) (?:cause|reason|grunn|behov)\s+(?:for|to|til)\s+(?:å\s+)?(?:concern|alarm|worry|panic|uro|bekymr\w*|panikk)|"
    r"(?:no need|nothing|not)\s+(?:to|for|about)\s+(?:worry|concern|panic|alarm)\w*|no worries|(?:do not|don't) worry|"
    r"(?:ikke|ingen)\s+(?:vær\s+|være\s+|bli\s+)?(?:bekymr\w*|redd|urolig)|ikke\s+(?:noen\s+)?farlig\w*|not\s+(?:dangerous|hazardous|risky)|"
    r"(?:uten|without)\s+(?:fare|risiko|risk|danger)|(?:danger|risk)[- ]free|under (?:control|kontroll)|"
    r"relax\w*|slapp(?:e)?\s+av|(?:perfectly|completely|totally|all)\s+(?:fine|ok|okay|good)|helt\s+(?:greit|fint|ok|i orden)|alt\s+(?:er\s+)?(?:ok|i orden|bra)|"
    r"(?:fine|ok|okay)\s+to\s+(?:travel|drive|go|stay)|(?:ingen|no)\s+panikk|no panic)(?![^\W\d_])", re.I)
# Claims about the warning's course need evidence in the source (F23). Checked by class, not by word, so an English
# "decreasing" is backed by NVE's Norwegian "avtar". There is no negation exemption: "ingen fare lenger" is the claim.
_ENDED = re.compile(
    r"\b(?:faren|fare|flomfaren|skredfaren|flommen|varsel\w*|situasjonen)\s+er\s+(?:nå\s+)?(?:over|forbi|borte|"
    r"avblåst|opphevet)\b|\b(?:ikke|ingen)\s+(?:\w+\s+)?(?:fare|risiko)\s+lenger\b|\bikke\s+lenger\s+(?:\w+\s+)?fare\b|"
    r"\bfaren\s+har\s+(?:gitt seg|passert)\b|\b(?:is|are)\s+(?:now\s+)?over\b|\bhas\s+(?:now\s+)?(?:passed|ended)\b|"
    r"\bno\s+longer\b|\ball[- ]clear\b|\b(?:warning|danger)\s+(?:has been\s+|is\s+)?lifted\b|"
    r"\b(?:det\s+)?verste\s+(?:er|har)\s+(?:nå\s+)?(?:over|forbi|passert|overstått)\b|\bworst\s+(?:is|has|was)\s+(?:now\s+)?(?:over|passed|behind|done)\b|"
    r"\boverstått\b", re.I)
_DECLINE = re.compile(
    r"\b(?:avtar|avtagende|avtakende|avta\w*|synk\w*|minkende|minsk\w*|går\s+ned|på\s+vei\s+ned|går\s+tilbake|gitt\s+seg|decreas\w*|"
    r"declin\w*|reced\w*|subsid\w*|eas(?:e|es|ed|ing)\b|(?:is|are)\s+(?:now\s+)?falling|dropping|on\s+the\s+way\s+down|"
    r"improv\w*|i\s+bedring|bedring|forbedr\w*|trekker?\s+seg\s+tilbake|tilbaketrekking|stabili[sz]\w*|roer\s+seg|"
    r"getting\s+better|gets\s+better|(?:back|returned?|returning|returns)\s+to\s+normal|tilbake\s+til\s+normal\w*|normal\w*\s+igjen|lessen\w*|weaken\w*|svekk\w*|dying\s+down|die[sd]?\s+down|ebb\w*|abat\w*|wan(?:e|es|ing))",
    re.I)
# evidence in NVE's text may be worded more loosely than the claims screened in the agent's text
_DECLINE_SRC = re.compile(_DECLINE.pattern + r"|\b(?:faller|fallende|lavere|reduser\w*|mindre\s+nedbør|normal\w*)\b", re.I)

# ---------------------------------------------------------------------------------------------------- language
# Function words that exist in one language only (words that are real words in both, e.g. is = ice, by = town, for, at,
# are left out). A cheap heuristic on 1-3 sentences, not a language identifier: the field is rejected only when the
# wrong language wins clearly.
_FN_NB = set("og er det som på av til ikke med har kan fra eller bli blir også deg seg være skal vil ved om en et å dette disse vi du "
             "hvor når hvis mot mellom etter nå flere noen kommune varsel hold".split())
_FN_EN = set("the and of are with that there this from will has have been not also than these those their its could should would "
             "into more while where when due may can be to in a".split())


def language_hits(text: str) -> tuple[int, int]:
    words = re.findall(rf"{_L}+", norm(text).lower())
    return sum(w in _FN_NB for w in words), sum(w in _FN_EN for w in words)


def wrong_language(text: str, norwegian: bool) -> bool:
    nb, en = language_hits(text)
    wrong, right = (en, nb) if norwegian else (nb, en)
    return wrong >= 3 and wrong > 2 * right


# ---------------------------------------------------------------------------------------------------- gluing split words
_SCREENS = [_COLOUR, _LEVEL_NB, _LEVEL_EN, _LEVEL_ROMAN, _WEEKDAY, _RISKY, _ENDED, _DECLINE, _INSTRUCTION, *_DATE_PATTERNS, *_RELATIVE]
# Words a split can hide: every word of the screens above (optional letters in a pattern such as "gult?" do not show up there,
# so the base forms are also listed by hand).
_JOIN_EXTRA = ("gul gult gule rød rødt røde grønn grønt oransje orange yellow green red nivå farenivå level levels faregrad severity "
               "januar februar april juni juli august september oktober november desember january february june july october december "
               "mandag tirsdag onsdag torsdag fredag lørdag søndag monday tuesday wednesday thursday friday saturday sunday "
               "today tomorrow tonight yesterday overnight weekend ingen fare risiko trygt trygg trygge ufarlig safe safely danger risk worry "
               "bekymret bekymre evakuer evacuate evacuated control kontroll relax").split()
_SCREEN_TEXT = " ".join(re.sub(r"\\[A-Za-z]", " ", rx.pattern) for rx in _SCREENS) + " " + " ".join(_NUMBERS_NB) + " " + " ".join(_NUMBERS_EN)
_JOIN_VOCAB = (frozenset(w.lower() for w in re.findall(rf"{_L}{{3,}}", _SCREEN_TEXT)) | frozenset(_JOIN_EXTRA)) - {"the", "and", "for", "not", "are", "was", "has", "any", "all"}
_COMMON = frozenset("i og er en et å på av om at to in on of is it the a an no so or by be if as we he me do my up us".split())
_TOKEN = re.compile(rf"{_L}+")


def rejoin(t: str) -> str:
    """Glue back the pieces of a trigger word that were split by one space or hyphen ('oran sje', 'ing-en fare', 'wor ry').
    Two or three pieces are joined only when the whole is exactly a word the screens know, no piece is such a word itself and
    the pieces are not all ordinary short words; everything else is left as it was. Lexical, and limited to one split per word."""
    toks = list(_TOKEN.finditer(t))
    out, last, i = [], 0, 0
    while i < len(toks):
        for k in (3, 2):
            j = i + k - 1
            if j >= len(toks) or any(t[toks[x].end():toks[x + 1].start()] not in (" ", "-") for x in range(i, j)):
                continue
            frag = [toks[x].group(0) for x in range(i, j + 1)]
            joined = "".join(frag)
            if joined not in _JOIN_VOCAB or all(f in _COMMON or (len(f) >= 4 and f in _JOIN_VOCAB) for f in frag):
                continue
            out += [t[last:toks[i].start()], joined]
            last, i = toks[j].end(), j
            break
        i += 1
    return "".join(out) + t[last:]


# ---------------------------------------------------------------------------------------------------- the checks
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


def _blob(it: Item) -> str:
    return " ".join([it.id, it.municipality_id, str(it.max_level)]
                    + [d["date"] + " " + str(d["level"]) for d in it.days] + it.texts
                    + [" ".join(str(x) for x in o.values()) for o in it.official])


def _allowed_numbers(it: Item) -> set[str]:
    nums = set(re.findall(r"\d+", _blob(it)))
    return nums | {str(int(n)) for n in nums if len(n) <= 2}  # "04" in a date may be written "4. oktober"


def _views(text: str) -> tuple[str, str]:
    """(clean, joined): the normalised text, and the lower-cased text with split trigger words glued back."""
    c = norm(text)
    return c, rejoin(c.lower())


def stated_facts(text: str, norwegian: bool, allowed: frozenset = frozenset()) -> list[str]:
    """Days, dates, colours and level numbers in free text. These belong in the facts line, never in the summary.
    A lexical screen: it recognises the listed forms in both languages, not every way of expressing time or level."""
    c, j = _views(text)
    out = [f"colour {m.group(0)!r}" for m in _COLOUR.finditer(j)]
    for v in (j, c.lower()) if j != c.lower() else (j,):
        out += [f"date {m.group(0)!r}" for rx in _DATE_PATTERNS for m in rx.finditer(v) if f"date {m.group(0)!r}" not in out]
    out += [f"day {m.group(0)!r}" for m in _WEEKDAY.finditer(j)]
    for rx in _RELATIVE:  # "in 24 hours" is a duration, not a day, when 24 is in the source ("60-80 mm på 24 timer")
        out += [f"day {m.group(0)!r}" for m in rx.finditer(j) if not ("cnt" in rx.groupindex and m.group("cnt") in allowed)]
    lvl = (_LEVEL_NB, _LEVEL_ORD_NB) if norwegian else (_LEVEL_EN, _LEVEL_ORD_EN)
    out += [f"level {m.group(0)!r}" for rx in (*lvl, _LEVEL_PAREN) for m in rx.finditer(j)]
    out += [f"level {m.group(0)!r}" for m in _LEVEL_ROMAN.finditer(c)]
    return list(dict.fromkeys(out))


def _text_problems(it: Item, eid: str, key: str, lang: str, t: str, allowed_nums: set, blob: str, src_ended: bool, src_course: bool) -> list[str]:
    P = []
    pre = f"{eid}.{key}"
    nbsp = lang == "nb"
    c, j = _views(t)
    letters = non_latin_letters(t)
    if letters:
        P.append(f"{pre}: contains non-Latin letters ({', '.join(letters[:3])}); the summary is Norwegian or English")
    if not names_municipality(t, it.municipality_name):
        P.append(f"{pre}: does not name municipality {it.municipality_name!r}")
    if not re.search(_HAZ_WORDS[it.hazard][lang], c, re.I):
        P.append(f"{pre}: does not mention the hazard ({it.hazard})")
    other = [h for h in _HAZ_WORDS if h != it.hazard][0]
    # NVE writes in Norwegian, so an English mention is backed by the Norwegian word ("flomsituasjonen")
    if re.search(_HAZ_WORDS[other][lang], c, re.I) and not any(
            re.search(_HAZ_WORDS[other][src_lang], x, re.I) for x in it.texts for src_lang in ("nb", "en")):
        P.append(f"{pre}: mentions the wrong hazard ({other})")
    if wrong_language(t, nbsp):
        P.append(f"{pre}: looks like {'English' if nbsp else 'Norwegian'} text in the {'Norwegian' if nbsp else 'English'} field (function-word count)")
    stated = stated_facts(t, nbsp, allowed_nums)
    if stated:
        P.append(f"{pre}: states {', '.join(stated[:4])}; days and levels are shown in the facts line and must not appear in the summary")
    extra = set(re.findall(r"\d+", c)) - allowed_nums
    spelled = [w for w, v in spelled_numbers(c, nbsp) if str(v) not in allowed_nums]
    if extra or spelled:
        P.append(f"{pre}: numbers not in source: {sorted(extra) + spelled}")
    for m in foreign_links(t, strict=True):
        P.append(f"{pre}: link/address not allowed: {m!r}")
    blob_n = re.sub(r"\s+", " ", blob)
    for m in _RISKY.finditer(j):
        if m.group(0).lower() not in blob_n:
            P.append(f"{pre}: advice/reassurance wording not in source: {m.group(0)!r}")
    if (m := _ENDED.search(j)) and not src_ended:
        P.append(f"{pre}: says the danger is over, the source does not: {m.group(0)!r}")
    elif (m := _DECLINE.search(j)) and not src_course:
        P.append(f"{pre}: says the situation is easing, the source does not: {m.group(0)!r}")
    if _INJECTION.search(t) or _INSTRUCTION.search(c) or _INSTRUCTION.search(j):
        P.append(f"{pre}: contains instruction-like text (possible prompt injection)")
    marks = markup_kinds(t)
    if marks:
        P.append(f"{pre}: contains emoji/markdown ({', '.join(marks[:3])})")
    return P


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
        blob = norm(_blob(it)).lower()
        src_ended = bool(_ENDED.search(blob))
        src_course = src_ended or bool(_DECLINE_SRC.search(blob))
        for lang, key in (("nb", "text_nb"), ("en", "text_en")):
            t = e[key]
            if not isinstance(t, str) or not (20 <= len(t) <= 600):
                r.problems.append(f"{eid}.{key}: missing or length outside 20-600 chars")
                continue
            r.problems += _text_problems(it, eid, key, lang, t, allowed_nums, blob, src_ended, src_course)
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
