"""Admin — user list with role / active toggles (is_admin only)."""
from __future__ import annotations

from flask import Blueprint, render_template, request, redirect, url_for
from flask_login import login_required, current_user

import db_adapter as db
from ._helpers import admin_required

bp = Blueprint("admin", __name__, url_prefix="/admin")


@bp.route("/users")
@login_required
@admin_required
def users():
    return render_template("admin/users.html", users=db.list_users())


@bp.post("/users/<int:uid>/toggle")
@login_required
@admin_required
def toggle(uid):
    field = request.form.get("field")
    u = db.get_user(uid)
    if not u or field not in ("active", "is_admin"):
        return "bad", 400
    db.update_user(uid, **{field: 0 if u[field] else 1})
    return redirect(url_for("admin.users"))


@bp.post("/users/<int:uid>/role")
@login_required
@admin_required
def role(uid):
    r = request.form.get("role")
    if r in ("admin", "member", "client"):
        db.update_user(uid, role=r, is_admin=1 if r == "admin" else 0)
    return redirect(url_for("admin.users"))
