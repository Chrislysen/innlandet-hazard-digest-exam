"""Second-person review of the evaluation labels (eval/reviews.json, written by scripts/record_review.py).

A verdict is tied to the exact content it was given for (SHA-256 of the case without its review fields). If the
case is changed afterwards, the verdict becomes stale and no longer counts until it is given again.
"""
import hashlib
import json

from . import config

REVIEWS = config.ROOT / "eval" / "reviews.json"
_REVIEW_FIELDS = ("reviewed_by", "review_disputed_by", "review_stale_by")


def label_hash(case: dict) -> str:
    body = {k: v for k, v in case.items() if k not in _REVIEW_FIELDS}
    return hashlib.sha256(json.dumps(body, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def load() -> dict:
    return json.loads(REVIEWS.read_text(encoding="utf-8")) if REVIEWS.exists() else {}


def status(case: dict, reviews: dict | None = None) -> dict[str, list[str]]:
    """{"reviewed_by": agreed, "review_disputed_by": disagreed, "review_stale_by": given for older content}."""
    reviews = load() if reviews is None else reviews
    h = label_hash(case)
    out = {k: [] for k in _REVIEW_FIELDS}
    for name, v in sorted(reviews.get(case["id"], {}).items()):
        if not isinstance(v, dict) or v.get("content_sha256") != h:
            out["review_stale_by"].append(name)
        elif v.get("verdict") == "agree":
            out["reviewed_by"].append(name)
        else:
            out["review_disputed_by"].append(name)
    return out


def apply(cases: list[dict]):
    reviews = load()
    for c in cases:
        c.update(status(c, reviews))
