"""Listing detail (full page) + tab partials shared with the drawer."""
from __future__ import annotations

from flask import Blueprint, render_template, request, abort
from flask_login import login_required, current_user

import db_adapter as db
from ._helpers import saved_ids

bp = Blueprint("listings", __name__, url_prefix="/deals")


@bp.route("/<int:lid>")
@login_required
def detail(lid):
    rec = db.get_listing(lid, for_user=current_user.id)
    if not rec:
        abort(404)
    return render_template("listings/detail.html", l=rec,
                           events=db.listing_events(lid), tasks=db.listing_tasks(lid),
                           val=db.latest_valuation(lid), users=db.list_users(),
                           saved=saved_ids(), active_tab="overview")


@bp.route("/<int:lid>/tab/<tab>")
@login_required
def tab(lid, tab):
    rec = db.get_listing(lid, for_user=current_user.id)
    if not rec:
        abort(404)
    name = {"overview": "_tab_overview", "valuation": "_tab_valuation",
            "activity": "_tab_activity", "notes": "_tab_notes", "source": "_tab_source"}.get(tab)
    if not name:
        abort(404)
    return render_template(f"listings/{name}.html", l=rec,
                           events=db.listing_events(lid), tasks=db.listing_tasks(lid),
                           val=db.latest_valuation(lid), users=db.list_users())
