"""Authentication: login, signup, forgot/reset password (Flask-Login)."""
from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from flask import (Blueprint, render_template, request, redirect, url_for, flash)
from flask_login import login_user, logout_user, login_required, current_user
from werkzeug.security import check_password_hash, generate_password_hash

import db_adapter as db

bp = Blueprint("auth", __name__)


def _user_obj(row):
    from app import User
    return User(row)


@bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("today.index"))
    if request.method == "POST":
        email = request.form.get("email", "").strip()
        pw = request.form.get("password", "")
        row = db.get_user_by_email(email)
        if row and row.get("active", 1) and check_password_hash(row["password_hash"], pw):
            db.update_user(row["id"], last_login_at=db.now_iso())
            login_user(_user_obj(row), remember=True)
            return redirect(request.args.get("next") or url_for("today.index"))
        flash("Invalid email or password.", "error")
    return render_template("auth/login.html")


@bp.route("/signup", methods=["GET", "POST"])
def signup():
    if request.method == "POST":
        email = request.form.get("email", "").strip()
        pw = request.form.get("password", "")
        name = request.form.get("full_name", "").strip() or email.split("@")[0]
        if not email or not pw:
            flash("Email and password are required.", "error")
        elif db.get_user_by_email(email):
            flash("An account with that email already exists.", "error")
        else:
            uid = db.create_user(email, generate_password_hash(pw), name, role="member")
            login_user(_user_obj(db.get_user(uid)), remember=True)
            return redirect(url_for("today.index"))
    return render_template("auth/signup.html")


@bp.route("/forgot", methods=["GET", "POST"])
def forgot():
    sent_token = None
    if request.method == "POST":
        email = request.form.get("email", "").strip()
        row = db.get_user_by_email(email)
        if row:
            token = secrets.token_urlsafe(24)
            token_hash = hashlib.sha256(token.encode()).hexdigest()
            exp = (datetime.now(timezone.utc) + timedelta(hours=2)).isoformat()
            with db.get_conn() as conn:
                conn.execute("INSERT INTO password_resets (user_id, token_hash, expires_at) VALUES (?,?,?)",
                             (row["id"], token_hash, exp))
            sent_token = token  # demo: surface the link directly (no SMTP in preview)
        flash("If that email exists, a reset link has been generated.", "ok")
    return render_template("auth/forgot.html", sent_token=sent_token)


@bp.route("/reset/<token>", methods=["GET", "POST"])
def reset(token):
    token_hash = hashlib.sha256(token.encode()).hexdigest()
    with db.get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM password_resets WHERE token_hash=? AND used_at IS NULL", (token_hash,)
        ).fetchone()
    valid = row is not None and row["expires_at"] > datetime.now(timezone.utc).isoformat()
    if request.method == "POST" and valid:
        pw = request.form.get("password", "")
        if len(pw) < 4:
            flash("Password too short.", "error")
        else:
            db.set_password(row["user_id"], generate_password_hash(pw))
            with db.get_conn() as conn:
                conn.execute("UPDATE password_resets SET used_at=? WHERE id=?", (db.now_iso(), row["id"]))
            flash("Password reset. You can log in now.", "ok")
            return redirect(url_for("auth.login"))
    return render_template("auth/reset.html", token=token, valid=valid)


@bp.route("/logout")
@login_required
def logout():
    logout_user()
    return redirect(url_for("auth.login"))
