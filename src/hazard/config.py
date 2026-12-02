"""Central settings. Everything safety-relevant lives here so it is easy to audit."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT / "data" / "raw"
OUT_DIR = ROOT / "out"
CONTEXT_DIR = ROOT / "context"
KILL_FILE = ROOT / "KILL"
FAILURE_STREAK_FILE = OUT_DIR / ".failure_streak"

REFERENCE_FILE = ROOT / "data" / "reference" / "innlandet_municipalities.json"
COUNTY_ID = "34"  # Innlandet
HAZARDS = ("flood", "landslide")
API_BASE = "https://api01.nve.no/hydrology/forecast/{hazard}/v1.0.10/api/CountySummary/1/{start}/{end}"
USER_AGENT = "KIUA2003-student-project (University of Inland Norway)"
FETCH_TIMEOUT_S = 30
FETCH_RETRIES = 3
DAYS_AHEAD = 2  # today + 2 days = 3-day outlook

MIN_LEVEL = 2  # 1 = green (no warning); 2 yellow, 3 orange, 4 red
LEVEL_COLORS = {2: ("gult", "yellow"), 3: ("oransje", "orange"), 4: ("rødt", "red")}
HAZARD_NAMES = {"flood": ("flom", "flood"), "landslide": ("jordskred", "landslide")}
SOURCE_URL = "https://www.varsom.no/flom-og-jordskred/"
URL_ALLOWLIST = ("varsom.no", "nve.no")
ATTRIBUTION = {
    "flood": "Varsler fra Flomvarslingen i Norge og www.varsom.no",
    "landslide": "Varsler fra Jordskredvarslingen i Norge og www.varsom.no",
}

# Safe operation
MAX_BUDGET_USD = 0.60          # cap for the WHOLE run (all attempts share it); 0.25 was too small, see F16
MIN_ATTEMPT_BUDGET_USD = 0.02  # do not start another attempt with less than this left
MAX_DRAFT_ATTEMPTS = 2         # first try + one repair attempt with validator feedback
MAX_ITEMS_PER_CALL = 15        # larger windows are drafted in several agent calls (F16)
CALL_TIMEOUT_S = 300           # one agent call
DRAFT_DEADLINE_S = 900         # all drafting attempts of one run together
MAX_CONSECUTIVE_FAILURES = 3   # kill switch: halt autonomous runs after this many failed runs
MAX_SOURCE_TEXT_CHARS = 1200   # cap on untrusted text passed to the agent per field
# The model the reported AI results were made with; named here so that the CLI's own default never decides (F36).
CLAUDE_MODEL = "claude-haiku-5-5"


def expected_municipalities() -> dict[str, str]:
    """The municipality ids the feed must contain for every hazard (id -> name)."""
    import json
    return json.loads(REFERENCE_FILE.read_text(encoding="utf-8"))


def env_value(name: str) -> str | None:
    """A setting from the environment or the git-ignored .env file. Secrets read here are never logged."""
    if os.environ.get(name):
        return os.environ[name]
    f = ROOT / ".env"
    if f.exists():
        for line in f.read_text(encoding="utf-8").splitlines():
            k, sep, v = line.strip().partition("=")
            if sep and k == name and not k.startswith("#"):
                return v.strip() or None
    return None
