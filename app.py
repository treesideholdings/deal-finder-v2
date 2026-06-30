"""Treeside Deal Finder v2 — thin entry point.

Creates the Flask app, wires Flask-Login + blueprints, and runs the dev
server. All real logic lives in blueprints/ and db_adapter.py.

    python app.py            # dev server on :5000
    gunicorn "app:create_app()"
"""
from __future__ import annotations

import os
from datetime import datetime, timezone

from flask import Flask, request
from flask_login import LoginManager, current_user
from werkzeug.middleware.proxy_fix import ProxyFix

import db_adapter as db
from config import get_config
from scoring import score_tier, TIER_EMOJI

login_manager = LoginManager()


class User:
    """Lightweight Flask-Login wrapper around a user dict."""
    def __init__(self, row: dict):
        self.row = row
        self.id = row["id"]

    @property
    def is_authenticated(self): return True
    @property
    def is_active(self): return bool(self.row.get("active", 1))
    @property
    def is_anonymous(self): return False
    def get_id(self): return str(self.id)

    def __getattr__(self, name):
        try:
            return self.row[name]
        except KeyError:
            raise AttributeError(name)


@login_manager.user_loader
def load_user(user_id: str):
    row = db.get_user(int(user_id))
    return User(row) if row and row.get("active", 1) else None


def create_app() -> Flask:
    app = Flask(__name__)
    cfg = get_config()
    app.config.from_object(cfg)

    # ProxyFix first — honour X-Forwarded-* headers from the pplx.app edge.
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

    # When hosted behind the pplx.app port proxy, every URL is prefixed with
    # /port/5000. Wrap the WSGI app to set SCRIPT_NAME so url_for() prepends it.
    script_root = os.environ.get("APPLICATION_ROOT_PREFIX", "").rstrip("/")
    if script_root:
        inner = app.wsgi_app
        def _script_name_middleware(environ, start_response):
            environ["SCRIPT_NAME"] = script_root
            path = environ.get("PATH_INFO", "")
            if path.startswith(script_root):
                environ["PATH_INFO"] = path[len(script_root):] or "/"
            return inner(environ, start_response)
        app.wsgi_app = _script_name_middleware
    # In production behind the pplx.app proxy we MUST keep the __Host- prefix
    # (the edge strips non-__Host- cookies). When hosted under a port prefix,
    # treat this as production-https regardless of COOKIE_SECURE env.
    if script_root:
        app.config["SESSION_COOKIE_SECURE"] = True
        # __Host- prefix requires Path=/ exactly and no Domain attribute.
        app.config["SESSION_COOKIE_PATH"] = "/"
        app.config["SESSION_COOKIE_DOMAIN"] = None
    elif os.environ.get("COOKIE_SECURE", "0") != "1":
        # Local http dev only — drop __Host- (browsers reject it over http).
        app.config["SESSION_COOKIE_NAME"] = "dealfinder_session"
        app.config["SESSION_COOKIE_SECURE"] = False

    db.init_db()

    login_manager.init_app(app)
    login_manager.login_view = "auth.login"

    # blueprints
    from blueprints.auth import bp as auth_bp
    from blueprints.today import bp as today_bp
    from blueprints.deals import bp as deals_bp
    from blueprints.pipeline import bp as pipeline_bp
    from blueprints.listings import bp as listings_bp
    from blueprints.saved import bp as saved_bp
    from blueprints.activity import bp as activity_bp
    from blueprints.settings import bp as settings_bp
    from blueprints.admin import bp as admin_bp
    from blueprints.mobile import bp as mobile_bp
    from blueprints.api import bp as api_bp

    for bp in (auth_bp, today_bp, deals_bp, pipeline_bp, listings_bp, saved_bp,
               activity_bp, settings_bp, admin_bp, mobile_bp, api_bp):
        app.register_blueprint(bp)

    # template globals + filters
    @app.context_processor
    def inject_globals():
        nav_unread = db.unread_count(current_user.id) if current_user.is_authenticated else 0
        theme = request.cookies.get("theme")
        if theme not in ("light", "dark"):
            theme = None
        return {
            "theme": theme,
            "rail_collapsed": request.cookies.get("rail") == "1",
            "BRAND": cfg.BRAND,
            "REGION": cfg.REGION,
            "STAGES": db.PIPELINE_STAGES,
            "STAGE_LABELS": db.STAGE_LABELS,
            "ALL_STAGES": db.STAGES,
            "nav_unread": nav_unread,
            "current_path": request.path,
        }

    @app.template_filter("money")
    def money(v):
        try:
            return "${:,.0f}".format(float(v))
        except (TypeError, ValueError):
            return "—"

    @app.template_filter("money_k")
    def money_k(v):
        try:
            f = float(v)
        except (TypeError, ValueError):
            return "—"
        if abs(f) >= 1000:
            return "${:,.0f}k".format(f / 1000)
        return "${:,.0f}".format(f)

    @app.template_filter("tier")
    def tier(v): return score_tier(v)

    @app.template_filter("tier_emoji")
    def tier_emoji(v): return TIER_EMOJI[score_tier(v)]

    @app.template_filter("scorefmt")
    def scorefmt(v):
        try:
            return "{:.0f}".format(float(v))
        except (TypeError, ValueError):
            return "—"

    @app.template_filter("initials")
    def initials(name):
        if not name:
            return "?"
        parts = str(name).split()
        return (parts[0][0] + (parts[-1][0] if len(parts) > 1 else "")).upper()

    @app.template_filter("ago")
    def ago(v):
        if not v:
            return "—"
        try:
            dt = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
            if not dt.tzinfo:
                dt = dt.replace(tzinfo=timezone.utc)
        except ValueError:
            return v
        secs = (datetime.now(timezone.utc) - dt).total_seconds()
        if secs < 60: return "just now"
        if secs < 3600: return f"{int(secs/60)}m ago"
        if secs < 86400: return f"{int(secs/3600)}h ago"
        d = int(secs / 86400)
        if d < 30: return f"{d}d ago"
        return f"{int(d/30)}mo ago"

    @app.template_filter("days_since")
    def days_since(v):
        if not v:
            return 0
        try:
            dt = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
            if not dt.tzinfo:
                dt = dt.replace(tzinfo=timezone.utc)
        except ValueError:
            return 0
        return int((datetime.now(timezone.utc) - dt).total_seconds() / 86400)

    # Jinja globals — available everywhere, including in macros imported
    # without `with context` (e.g. standalone partial renders for HTMX swaps).
    app.jinja_env.globals.update(
        STAGES=db.PIPELINE_STAGES,
        PIPELINE_STAGES=db.PIPELINE_STAGES,
        STAGE_LABELS=db.STAGE_LABELS,
        ALL_STAGES=db.STAGES,
        BRAND=cfg.BRAND,
        REGION=cfg.REGION,
    )

    @app.route("/healthz")
    def healthz():
        return {"ok": True, "listings": db.count_listings({"status": None})}

    # When mounted behind a port prefix, rewrite absolute-path URLs in HTML
    # responses (href/src/action/hx-* and a few JS string literals) to include
    # the prefix. Cheap regex pass — only runs when APPLICATION_ROOT_PREFIX set.
    if script_root:
        import re
        _RE = re.compile(
            r'((?:href|src|action|hx-get|hx-post|hx-delete|hx-patch|hx-put|formaction|data-href|data-url)=)"(/(?!/|port/)[^"]*)"'
        )
        _RE_JS = re.compile(r"((?:fetch|location\.(?:href|replace|assign)|window\.location\s*=)\s*\(?\s*[\'\"])(/(?!/|port/)[^\'\"]*)")
        def _rewrite(html: str) -> str:
            html = _RE.sub(lambda m: m.group(1) + '"' + script_root + m.group(2) + '"', html)
            html = _RE_JS.sub(lambda m: m.group(1) + script_root + m.group(2), html)
            return html
        @app.after_request
        def _prefix_urls(resp):
            ct = resp.headers.get("Content-Type", "")
            if "text/html" in ct and resp.direct_passthrough is False:
                try:
                    data = resp.get_data(as_text=True)
                    resp.set_data(_rewrite(data))
                except Exception:
                    pass
            return resp

    return app


app = create_app()

if __name__ == "__main__":
    if db.is_empty():
        import seed
        seed.main(if_empty=True)
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=True)
