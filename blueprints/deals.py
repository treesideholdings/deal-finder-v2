"""Deals — Browse table, Map view, Add new, drawer + row partials."""
from __future__ import annotations

from flask import Blueprint, render_template, request, redirect, url_for, abort
from flask_login import login_required, current_user

import db_adapter as db
from scoring import score_listing
from ._helpers import parse_filters, filter_chips, saved_ids

bp = Blueprint("deals", __name__, url_prefix="/deals")

SAVED_VIEW_PRESETS = [
    {"id": "all", "name": "All deals", "params": {}},
    {"id": "hot", "name": "Hot (\u226585)", "params": {"min_score": "85"}},
    {"id": "new", "name": "New today", "params": {"unreviewed": "1", "sort": "newest"}},
]


@bp.route("")
@login_required
def browse():
    view = request.args.get("view", "browse")
    f = parse_filters()
    f.setdefault("status", "live")
    sort = request.args.get("sort", "score")
    rows = db.list_listings(f, sort=sort, limit=200, for_user=current_user.id)
    if view == "map":
        return render_template("deals/map.html",
                               points=db.map_points(f), filters=f, chips=filter_chips(f),
                               kpis=db.kpis(), cities=db.distinct_values("city"),
                               states=db.distinct_values("state"),
                               ptypes=db.distinct_values("property_type"),
                               all_tags=db.all_tags(), users=db.list_users(),
                               saved_views=SAVED_VIEW_PRESETS, active_view=request.args.get("v", "all"),
                               sort=sort)
    return render_template("deals/browse.html",
                           rows=rows, filters=f, chips=filter_chips(f), kpis=db.kpis(),
                           cities=db.distinct_values("city"), states=db.distinct_values("state"),
                           ptypes=db.distinct_values("property_type"), all_tags=db.all_tags(),
                           users=db.list_users(), saved=saved_ids(),
                           saved_views=SAVED_VIEW_PRESETS, active_view=request.args.get("v", "all"),
                           sort=sort, total=len(rows))


@bp.route("/rows")
@login_required
def rows():
    """HTMX partial: just the table body for filter/sort updates."""
    f = parse_filters()
    f.setdefault("status", "live")
    sort = request.args.get("sort", "score")
    rows = db.list_listings(f, sort=sort, limit=200, for_user=current_user.id)
    return render_template("deals/_rows.html", rows=rows, saved=saved_ids())


@bp.route("/<int:lid>/drawer")
@login_required
def drawer(lid):
    rec = db.get_listing(lid, for_user=current_user.id)
    if not rec:
        abort(404)
    return render_template("deals/_drawer.html", l=rec,
                           events=db.listing_events(lid, limit=8),
                           val=db.latest_valuation(lid), saved=saved_ids())


@bp.route("/new", methods=["GET", "POST"])
@login_required
def new():
    if request.method == "POST":
        fd = request.form
        def num(k):
            v = fd.get(k, "").strip()
            return float(v) if v else None
        rec = {
            "source_kind": "manual", "source": "manual",
            "address_full": fd.get("address_full", "").strip(),
            "city": fd.get("city", "").strip(), "state": fd.get("state", "").strip(),
            "zip": fd.get("zip", "").strip(),
            "price": num("price"), "arv": num("arv"), "est_repair_cost": num("est_repair_cost"),
            "beds": num("beds"), "baths": num("baths"), "sqft": num("sqft"),
            "property_type": fd.get("property_type") or None,
            "contact_phone": fd.get("contact_phone") or None,
            "description": fd.get("description") or None,
            "group_name": "Manual entry", "status": "live",
            "posted_at": db.now_iso(), "photos": [],
        }
        score, bd = score_listing(rec)
        rec["deal_score"] = score
        rec["spread"] = bd["detail"].get("spread")
        rec["meets_70"] = 1 if bd["detail"].get("meets_70_rule") else 0
        rec["score_breakdown"] = bd
        lid = db.add_listing(rec)
        db.add_event(lid, "created", "Manually added", user_id=current_user.id)
        return redirect(url_for("listings.detail", lid=lid))
    return render_template("deals/new.html", ptypes=db.distinct_values("property_type"))
