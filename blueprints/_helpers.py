"""Shared blueprint helpers: filter parsing, chip building, decorators."""
from __future__ import annotations

from functools import wraps

from flask import request, abort
from flask_login import current_user

import db_adapter as db

FILTER_KEYS = [
    "q", "city", "state", "min_price", "max_price", "min_spread", "min_score",
    "meets_70", "source_kind", "property_type", "stage", "tag", "assigned_to",
    "unreviewed", "status",
]

CHIP_LABELS = {
    "q": "Search", "city": "City", "state": "State", "min_price": "Min $",
    "max_price": "Max $", "min_spread": "Min spread", "min_score": "Min score",
    "meets_70": "70% rule", "source_kind": "Source", "property_type": "Type",
    "stage": "Stage", "tag": "Tag", "assigned_to": "Assigned", "unreviewed": "Unreviewed",
}


def parse_filters() -> dict:
    f = {}
    for k in FILTER_KEYS:
        v = request.args.get(k)
        if v not in (None, ""):
            if k in ("meets_70", "unreviewed"):
                f[k] = True
            else:
                f[k] = v
    return f


def filter_chips(f: dict) -> list[dict]:
    chips = []
    for k, v in f.items():
        if k == "status":
            continue
        label = CHIP_LABELS.get(k, k)
        if k == "assigned_to":
            u = db.get_user(int(v))
            val = u["full_name"] if u else v
        elif k in ("meets_70", "unreviewed"):
            val = "Yes"
        elif k == "stage":
            val = db.STAGE_LABELS.get(v, v)
        else:
            val = v
        chips.append({"key": k, "label": label, "value": val})
    return chips


def shell_ctx() -> dict:
    """Theme + rail state read from cookies (localStorage is sandboxed)."""
    theme = request.cookies.get("theme")
    if theme not in ("light", "dark"):
        theme = None
    return {
        "theme": theme,
        "rail_collapsed": request.cookies.get("rail") == "1",
    }


def saved_ids():
    if current_user.is_authenticated:
        return db.saved_listing_ids(current_user.id)
    return set()


def admin_required(fn):
    @wraps(fn)
    def wrapper(*a, **kw):
        if not current_user.is_authenticated or not current_user.is_admin:
            abort(403)
        return fn(*a, **kw)
    return wrapper
