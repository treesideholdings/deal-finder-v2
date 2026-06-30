"""Activity — combined notifications + audit log, filterable by kind."""
from __future__ import annotations

from flask import Blueprint, render_template, request
from flask_login import login_required, current_user

import db_adapter as db

bp = Blueprint("activity", __name__, url_prefix="/activity")

KINDS = ["all", "new_listing", "mention", "task", "status", "note", "valuation", "edited", "system"]


@bp.route("")
@login_required
def index():
    kind = request.args.get("kind", "all")
    notif_kind = kind if kind in ("new_listing", "mention", "task", "system") else None
    event_kind = kind if kind in ("status", "note", "valuation", "edited", "created", "tag") else None

    if kind == "all":
        notifs = db.notifications_for(current_user.id, limit=40)
        events = db.recent_activity(limit=40)
    elif notif_kind:
        notifs = db.notifications_for(current_user.id, limit=40, kind=notif_kind)
        events = []
    else:
        notifs = []
        events = db.recent_activity(limit=40, kind=event_kind)

    # mark all read on view
    db.mark_notifications_read(current_user.id)
    return render_template("activity/index.html", notifs=notifs, events=events,
                           kinds=KINDS, active_kind=kind)
