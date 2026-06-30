"""Saved — Browse pre-filtered to the user's starred listings."""
from __future__ import annotations

from flask import Blueprint, render_template
from flask_login import login_required, current_user

import db_adapter as db
from ._helpers import saved_ids

bp = Blueprint("saved", __name__, url_prefix="/saved")


@bp.route("")
@login_required
def index():
    ids = db.saved_listing_ids(current_user.id)
    rows = [db.get_listing(i, for_user=current_user.id) for i in
            sorted(ids)]
    rows = [r for r in rows if r]
    rows.sort(key=lambda r: r.get("deal_score") or 0, reverse=True)
    return render_template("saved/index.html", rows=rows, saved=ids, total=len(rows))
