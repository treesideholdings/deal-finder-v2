"""Pipeline kanban board with drag-and-drop."""
from __future__ import annotations

from flask import Blueprint, render_template, request
from flask_login import login_required, current_user

import db_adapter as db

bp = Blueprint("pipeline", __name__, url_prefix="/pipeline")


@bp.route("")
@login_required
def board():
    cards = db.pipeline_cards()
    summary = {s["stage"]: s for s in db.pipeline_summary()}
    return render_template("pipeline/board.html", cards=cards, summary=summary)


@bp.post("/move")
@login_required
def move():
    lid = int(request.form["id"])
    stage = request.form["stage"]
    if stage not in db.PIPELINE_STAGES:
        return "bad stage", 400
    db.set_stage(lid, stage, user_id=current_user.id)
    cards = db.pipeline_cards()
    summary = {s["stage"]: s for s in db.pipeline_summary()}
    from flask import make_response
    import json
    resp = make_response(render_template("pipeline/_board_inner.html", cards=cards, summary=summary))
    resp.headers["HX-Trigger"] = json.dumps({"toast": f"Moved to {db.STAGE_LABELS[stage]}"})
    return resp
