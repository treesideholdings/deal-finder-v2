"""Mobile field app at /m/ — swipe-to-triage card stack PWA."""
from __future__ import annotations

from flask import Blueprint, render_template, request, abort
from flask_login import login_required, current_user

import db_adapter as db

bp = Blueprint("mobile", __name__, url_prefix="/m")


@bp.route("/")
@login_required
def feed():
    # Fresh, unreviewed deals, highest score first — the hunting feed.
    rows = db.list_listings({"unreviewed": True, "status": "live"}, sort="score", limit=20,
                            for_user=current_user.id)
    return render_template("mobile/feed.html", rows=rows)


@bp.route("/pipeline")
@login_required
def pipeline():
    summary = db.pipeline_summary()
    cards = db.pipeline_cards()
    return render_template("mobile/pipeline.html", summary=summary, cards=cards)


@bp.route("/saved")
@login_required
def saved():
    ids = db.saved_listing_ids(current_user.id)
    rows = [r for r in (db.get_listing(i, for_user=current_user.id) for i in sorted(ids)) if r]
    rows.sort(key=lambda r: r.get("deal_score") or 0, reverse=True)
    return render_template("mobile/saved.html", rows=rows)


@bp.route("/me")
@login_required
def me():
    tasks = db.tasks_for_user(current_user.id, status="open")
    return render_template("mobile/me.html", u=db.get_user(current_user.id), tasks=tasks)


@bp.route("/deal/<int:lid>")
@login_required
def detail(lid):
    rec = db.get_listing(lid, for_user=current_user.id)
    if not rec:
        abort(404)
    return render_template("mobile/detail.html", l=rec, events=db.listing_events(lid, limit=10))


@bp.post("/triage/<int:lid>")
@login_required
def triage(lid):
    action = request.form.get("action")
    if action == "like":
        db.set_stage(lid, "lead", user_id=current_user.id)
        db.add_event(lid, "status", "Triaged \u2192 Lead (field)", user_id=current_user.id)
    elif action == "pass":
        db.set_stage(lid, "dead", user_id=current_user.id)
        db.update_listing(lid, status="archived")
        db.add_event(lid, "status", "Passed (field)", user_id=current_user.id)
    return ("", 204)
