"""Today landing page — the daily briefing."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from flask import Blueprint, render_template
from flask_login import login_required, current_user

import db_adapter as db
from ._helpers import saved_ids

bp = Blueprint("today", __name__)


@bp.route("/")
@login_required
def index():
    # "since last login" — use the user's previous login (fall back to 2 days ago)
    last = current_user.last_login_at
    if last:
        since = last
    else:
        since = (datetime.now(timezone.utc) - timedelta(days=2)).isoformat()
    new_count, new_cards = db.new_since(since, limit=5)
    high = db.high_unreviewed(limit=6)
    stalled = db.stalled_deals(days=7, limit=6)
    tasks = db.tasks_for_user(current_user.id, status="open")
    mentions = db.notifications_for(current_user.id, only_unread=False, limit=6, kind="mention")
    funnel = db.pipeline_summary()
    funnel_max = max((s["count"] for s in funnel), default=1) or 1
    return render_template(
        "today/index.html",
        new_count=new_count, new_cards=new_cards, high=high, stalled=stalled,
        tasks=tasks, mentions=mentions, funnel=funnel, funnel_max=funnel_max,
        saved=saved_ids(),
    )
