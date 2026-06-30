"""Deal scoring — ported verbatim in spirit from v1 (deal_finder/score/scorer.py).

Composite 0-100 score, split across three weighted components:
  * economics    (60) — equity spread / margin vs. the classic 70% rule
  * completeness (25) — how much of the key data we actually have
  * recency      (15) — fresher posts score higher (deals go fast)

Tolerant of missing fields: a listing with no price/ARV simply scores 0 on
economics rather than blowing up. Matches v1 semantics so scores are stable
across the migration.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Mapping

W_ECONOMICS = 60.0
W_COMPLETENESS = 25.0
W_RECENCY = 15.0

SEVENTY_PERCENT_RULE = 0.70   # offer <= 70% ARV - repairs
TARGET_MARGIN = 0.30          # a 30%+ equity spread earns full economics score
RECENCY_HALFLIFE_DAYS = 14.0  # recency score halves every two weeks

KEY_FIELDS = (
    "price", "arv", "address_full", "city", "state",
    "beds", "baths", "sqft", "property_type", "contact_phone",
)


def _f(v: Any) -> float | None:
    try:
        return float(v) if v is not None else None
    except (TypeError, ValueError):
        return None


def _as_dt(v: Any) -> datetime | None:
    if v is None:
        return None
    if isinstance(v, datetime):
        return v if v.tzinfo else v.replace(tzinfo=timezone.utc)
    if isinstance(v, str):
        try:
            dt = datetime.fromisoformat(v.replace("Z", "+00:00"))
            return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        except ValueError:
            return None
    return None


def compute_mao(arv: Any, repair_cost: Any, rule: float = SEVENTY_PERCENT_RULE) -> float | None:
    """Maximum Allowable Offer = rule * ARV - repair cost."""
    arv = _f(arv)
    if arv is None:
        return None
    return rule * arv - (_f(repair_cost) or 0.0)


def _economics(price: Any, arv: Any, repair_cost: Any) -> tuple[float, dict]:
    price, arv = _f(price), _f(arv)
    repair = _f(repair_cost) or 0.0
    detail: dict[str, Any] = {
        "spread": None, "margin_pct": None, "mao": None, "meets_70_rule": None,
    }
    if price is None or arv is None or arv <= 0:
        return 0.0, detail
    spread = arv - price - repair
    margin = spread / arv
    mao = compute_mao(arv, repair)
    detail.update(
        spread=round(spread, 2),
        margin_pct=round(margin, 4),
        mao=round(mao, 2),
        meets_70_rule=price <= mao,
    )
    frac = max(0.0, min(margin / TARGET_MARGIN, 1.0))
    return frac * W_ECONOMICS, detail


def _completeness(listing: Mapping[str, Any]) -> tuple[float, dict]:
    present = [k for k in KEY_FIELDS if listing.get(k) not in (None, "")]
    frac = len(present) / len(KEY_FIELDS)
    return frac * W_COMPLETENESS, {
        "fields_present": len(present), "fields_total": len(KEY_FIELDS),
    }


def _recency(posted_at: Any, now: datetime | None) -> tuple[float, dict]:
    dt = _as_dt(posted_at)
    if dt is None:
        return 0.5 * W_RECENCY, {"age_days": None}
    now = now or datetime.now(timezone.utc)
    age_days = max(0.0, (now - dt).total_seconds() / 86400.0)
    decay = 0.5 ** (age_days / RECENCY_HALFLIFE_DAYS)
    return decay * W_RECENCY, {"age_days": round(age_days, 1)}


def score_listing(listing: Mapping[str, Any], now: datetime | None = None) -> tuple[float, dict]:
    """Return (score 0-100, breakdown dict) for a single listing record."""
    econ, econ_d = _economics(listing.get("price"), listing.get("arv"), listing.get("est_repair_cost"))
    comp, comp_d = _completeness(listing)
    rec, rec_d = _recency(listing.get("posted_at"), now)
    total = econ + comp + rec
    breakdown = {
        "economics": round(econ, 2),
        "completeness": round(comp, 2),
        "recency": round(rec, 2),
        "detail": {**econ_d, **comp_d, **rec_d},
    }
    return round(total, 2), breakdown


# --- score tier helpers (shared by templates & adapter) -------------------
def score_tier(score: Any) -> str:
    """Return tier key: 'fire' >=85, 'moss' >=70, 'amber' >=40, 'gray' <40."""
    s = _f(score) or 0.0
    if s >= 85:
        return "fire"
    if s >= 70:
        return "moss"
    if s >= 40:
        return "amber"
    return "gray"


TIER_EMOJI = {"fire": "\U0001F525", "moss": "\u2705", "amber": "\u25D0", "gray": "\u00B7"}
