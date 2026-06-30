"""JSON endpoints + HTMX partial fragments (optimistic UI)."""
from __future__ import annotations

import json

from flask import Blueprint, render_template, request, jsonify, make_response
from flask_login import login_required, current_user

import db_adapter as db
from ._helpers import saved_ids

bp = Blueprint("api", __name__, url_prefix="/api")


def _toast(resp, msg):
    resp.headers["HX-Trigger"] = json.dumps({"toast": msg})
    return resp


@bp.post("/listing/<int:lid>/save")
@login_required
def save(lid):
    now_saved = db.toggle_saved(current_user.id, lid)
    html = render_template("deals/_star.html", listing_id=lid, is_saved=now_saved)
    resp = make_response(html)
    return _toast(resp, "Saved" if now_saved else "Removed from saved")


@bp.post("/listing/<int:lid>/stage")
@login_required
def stage(lid):
    new = request.form.get("stage") or None
    if new and new not in db.STAGES:
        return "invalid stage", 400
    db.set_stage(lid, new, user_id=current_user.id)
    rec = db.get_listing(lid, for_user=current_user.id)
    html = render_template("deals/_stage_host.html", l=rec)
    resp = make_response(html)
    label = db.STAGE_LABELS.get(new, "Unreviewed") if new else "Unreviewed"
    return _toast(resp, f"Moved to {label}")


@bp.post("/listing/<int:lid>/tag")
@login_required
def add_tag(lid):
    tag = (request.form.get("tag") or "").strip().lower().replace(" ", "-")
    rec = db.get_listing(lid)
    tags = rec.get("tags") or []
    if tag and tag not in tags:
        tags.append(tag)
        db.set_tags(lid, tags, user_id=current_user.id)
    html = render_template("deals/_tags_host.html", listing_id=lid, tags=tags)
    resp = make_response(html)
    return _toast(resp, "Tag added")


@bp.post("/listing/<int:lid>/untag")
@login_required
def remove_tag(lid):
    tag = (request.form.get("tag") or "").strip()
    rec = db.get_listing(lid)
    tags = [t for t in (rec.get("tags") or []) if t != tag]
    db.set_tags(lid, tags, user_id=current_user.id)
    return render_template("deals/_tags_host.html", listing_id=lid, tags=tags)


@bp.post("/listing/<int:lid>/field")
@login_required
def edit_field(lid):
    """Inline per-field edit (Overview tab). Only whitelisted fields."""
    allowed = {"price", "arv", "est_repair_cost", "beds", "baths", "sqft",
               "year_built", "property_type", "address_full", "city", "state",
               "zip", "contact_phone", "notes", "description"}
    field = request.form.get("field")
    value = request.form.get("value", "").strip()
    if field not in allowed:
        return "invalid field", 400
    numeric = {"price", "arv", "est_repair_cost", "beds", "baths", "sqft", "year_built"}
    val = None
    if value != "":
        val = float(value) if field in numeric else value
    db.update_listing(lid, **{field: val})
    # recompute spread + score if economics changed
    if field in {"price", "arv", "est_repair_cost"}:
        from scoring import score_listing
        rec = db.get_listing(lid)
        score, bd = score_listing(rec)
        spread = bd["detail"].get("spread")
        db.update_listing(lid, deal_score=score, score_breakdown=bd,
                          spread=spread, meets_70=1 if bd["detail"].get("meets_70_rule") else 0)
    db.add_event(lid, "edited", f"Edited {field}", user_id=current_user.id)
    rec = db.get_listing(lid, for_user=current_user.id)
    resp = make_response(render_template("deals/_field.html", l=rec, field=field))
    return _toast(resp, "Saved")


@bp.get("/cmdk")
@login_required
def cmdk():
    q = (request.args.get("q") or "").strip()
    results = db.search(q, limit=12) if q else []
    return render_template("partials/_cmdk_results.html", results=results, q=q)


@bp.post("/listing/<int:lid>/note")
@login_required
def add_note(lid):
    body = (request.form.get("note") or "").strip()
    if body:
        db.add_event(lid, "note", body, user_id=current_user.id)
    events = db.listing_events(lid)
    return render_template("listings/_tab_notes.html", l=db.get_listing(lid),
                           events=events, tasks=db.listing_tasks(lid), users=db.list_users())


@bp.post("/listing/<int:lid>/task")
@login_required
def add_task(lid):
    title = (request.form.get("title") or "").strip()
    assignee = request.form.get("assignee_id") or None
    if title:
        db.add_task(lid, title, assignee_id=int(assignee) if assignee else None)
        db.add_event(lid, "task", f"Added task: {title}", user_id=current_user.id)
    return render_template("listings/_tab_notes.html", l=db.get_listing(lid),
                           events=db.listing_events(lid), tasks=db.listing_tasks(lid), users=db.list_users())


@bp.post("/task/<int:tid>/toggle")
@login_required
def toggle_task(tid):
    db.toggle_task(tid)
    return ("", 204)


@bp.post("/listing/<int:lid>/valuation")
@login_required
def pull_valuation(lid):
    """Simulated 'Pull Zillow' — generates a zestimate near ARV (no live API in preview)."""
    import random
    rec = db.get_listing(lid)
    z = round((rec.get("arv") or 200000) * random.uniform(0.92, 1.08))
    db.add_valuation(lid, z, rent_zestimate=round(z * 0.008),
                     comps=[{"address": "Comparable nearby", "price": round(z * random.uniform(0.9, 1.1))} for _ in range(3)])
    db.add_event(lid, "valuation", f"Pulled Zillow zestimate ${z:,.0f}", user_id=current_user.id)
    resp = make_response(render_template("listings/_tab_valuation.html", l=db.get_listing(lid),
                                         val=db.latest_valuation(lid)))
    return _toast(resp, f"Zestimate ${z:,.0f}")


@bp.post("/notifications/read")
@login_required
def read_notifs():
    nid = request.form.get("id")
    db.mark_notifications_read(current_user.id, int(nid) if nid else None)
    return ("", 204)
