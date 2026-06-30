"""Settings — profile + preferences against the new design system."""
from __future__ import annotations

from flask import Blueprint, render_template, request, redirect, url_for, flash
from flask_login import login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash

import db_adapter as db

bp = Blueprint("settings", __name__, url_prefix="/settings")


@bp.route("", methods=["GET", "POST"])
@login_required
def index():
    if request.method == "POST":
        action = request.form.get("action", "profile")
        if action == "profile":
            db.update_user(current_user.id,
                           full_name=request.form.get("full_name", "").strip(),
                           phone=request.form.get("phone", "").strip(),
                           title=request.form.get("title", "").strip(),
                           company=request.form.get("company", "").strip(),
                           notify_new_listings=1 if request.form.get("notify_new_listings") else 0)
            flash("Profile updated.", "ok")
        elif action == "password":
            cur = request.form.get("current_password", "")
            new = request.form.get("new_password", "")
            row = db.get_user(current_user.id)
            if not check_password_hash(row["password_hash"], cur):
                flash("Current password is incorrect.", "error")
            elif len(new) < 4:
                flash("New password is too short.", "error")
            else:
                db.set_password(current_user.id, generate_password_hash(new))
                flash("Password changed.", "ok")
        return redirect(url_for("settings.index"))
    return render_template("settings/index.html", u=db.get_user(current_user.id))
