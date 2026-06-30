"""Data access layer.

Abstracts all persistence behind module-level functions so views never touch
SQL directly. Today this is backed by SQLite; swapping to Postgres later means
reimplementing the connection + query helpers here (or adding a sibling
``pg_adapter``) without changing a single blueprint.

Design notes
------------
* Stage values match v1: lead | contacted | offer | under_contract | closed | dead.
  NULL stage means "unreviewed" (not yet in the pipeline).
* JSON columns (photos, tags, score_breakdown) are stored as TEXT and parsed
  on the way out. ``_row`` does the parsing centrally.
* All returned rows are plain dicts. Datetime columns are ISO strings.
"""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Iterable

from config import get_config

CFG = get_config()

# Pipeline stages in order (terminal: closed, dead)
STAGES = ["lead", "contacted", "offer", "under_contract", "closed", "dead"]
PIPELINE_STAGES = ["lead", "contacted", "offer", "under_contract", "closed"]
STAGE_LABELS = {
    "lead": "Lead",
    "contacted": "Contacted",
    "offer": "Offer",
    "under_contract": "Contract",
    "closed": "Closed",
    "dead": "Passed",
}
NON_TERMINAL = {"lead", "contacted", "offer", "under_contract"}
WIP_LIMITS = {"lead": 99, "contacted": 12, "offer": 8, "under_contract": 5, "closed": 99}

JSON_COLS = {"photos", "tags", "score_breakdown", "comps", "params", "ui_prefs", "manual_fields", "detail"}


# --------------------------------------------------------------------------
# Connection
# --------------------------------------------------------------------------
def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(CFG.DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


@contextmanager
def get_conn():
    conn = _connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _row(r: sqlite3.Row | None) -> dict | None:
    if r is None:
        return None
    d = dict(r)
    for k, v in list(d.items()):
        if k in JSON_COLS and isinstance(v, str):
            try:
                d[k] = json.loads(v)
            except (json.JSONDecodeError, TypeError):
                d[k] = [] if k in ("photos", "tags", "manual_fields") else {}
    return d


def _rows(rs: Iterable[sqlite3.Row]) -> list[dict]:
    return [_row(r) for r in rs]


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


# --------------------------------------------------------------------------
# Schema
# --------------------------------------------------------------------------
SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    email         TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    full_name     TEXT,
    role          TEXT NOT NULL DEFAULT 'member',   -- admin | member | client
    is_admin      INTEGER NOT NULL DEFAULT 0,
    active        INTEGER NOT NULL DEFAULT 1,
    phone         TEXT,
    title         TEXT,
    company       TEXT,
    avatar        TEXT,
    notify_new_listings INTEGER NOT NULL DEFAULT 1,
    last_login_at TEXT,
    created_at    TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS listers (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    fb_name       TEXT NOT NULL,
    phone         TEXT,
    email         TEXT
);

CREATE TABLE IF NOT EXISTS listings (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    source          TEXT NOT NULL DEFAULT 'facebook_group',
    source_kind     TEXT NOT NULL DEFAULT 'facebook_group',  -- facebook_group | manual
    group_name      TEXT,
    lister_id       INTEGER REFERENCES listers(id) ON DELETE SET NULL,
    post_url        TEXT,
    posted_at       TEXT,
    raw_text        TEXT,

    price           REAL,
    arv             REAL,
    est_repair_cost REAL,
    spread          REAL,

    address_full    TEXT,
    city            TEXT,
    county          TEXT,
    state           TEXT,
    zip             TEXT,
    latitude        REAL,
    longitude       REAL,

    property_type   TEXT,
    beds            REAL,
    baths           REAL,
    sqft            INTEGER,
    year_built      INTEGER,

    contact_phone   TEXT,
    contact_email   TEXT,
    photos          TEXT NOT NULL DEFAULT '[]',
    description     TEXT,

    status          TEXT NOT NULL DEFAULT 'live',   -- live | stale | gone | archived
    stage           TEXT,                            -- NULL = unreviewed
    stage_changed_at TEXT,
    tags            TEXT NOT NULL DEFAULT '[]',
    assigned_to     INTEGER REFERENCES users(id) ON DELETE SET NULL,
    notes           TEXT,

    deal_score      REAL,
    meets_70        INTEGER,
    score_breakdown TEXT,

    created_at      TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at      TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_listings_stage  ON listings(stage);
CREATE INDEX IF NOT EXISTS idx_listings_score  ON listings(deal_score DESC);
CREATE INDEX IF NOT EXISTS idx_listings_status ON listings(status);

CREATE TABLE IF NOT EXISTS listing_events (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    listing_id  INTEGER NOT NULL REFERENCES listings(id) ON DELETE CASCADE,
    user_id     INTEGER REFERENCES users(id) ON DELETE SET NULL,
    kind        TEXT NOT NULL,   -- created|scraped|edited|status|note|valuation|task|assign|tag
    summary     TEXT,
    detail      TEXT,
    created_at  TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_events_listing ON listing_events(listing_id, created_at DESC);

CREATE TABLE IF NOT EXISTS tasks (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    listing_id   INTEGER REFERENCES listings(id) ON DELETE CASCADE,
    title        TEXT NOT NULL,
    notes        TEXT,
    due_date     TEXT,
    status       TEXT NOT NULL DEFAULT 'open',  -- open | done
    assignee_id  INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at   TEXT NOT NULL DEFAULT (datetime('now')),
    completed_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_tasks_assignee ON tasks(assignee_id, status);

CREATE TABLE IF NOT EXISTS valuations (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    listing_id     INTEGER NOT NULL REFERENCES listings(id) ON DELETE CASCADE,
    source         TEXT NOT NULL DEFAULT 'zillow',
    zestimate      REAL,
    rent_zestimate REAL,
    comps          TEXT,
    fetched_at     TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS saved_views (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER REFERENCES users(id) ON DELETE CASCADE,
    name        TEXT NOT NULL,
    params      TEXT NOT NULL DEFAULT '{}',
    created_at  TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS saved_items (
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    listing_id  INTEGER NOT NULL REFERENCES listings(id) ON DELETE CASCADE,
    created_at  TEXT NOT NULL DEFAULT (datetime('now')),
    PRIMARY KEY (user_id, listing_id)
);

CREATE TABLE IF NOT EXISTS notifications (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    kind        TEXT NOT NULL,   -- new_listing | mention | task | system
    body        TEXT NOT NULL,
    link        TEXT,
    read_at     TEXT,
    created_at  TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_notif_user ON notifications(user_id, read_at, created_at DESC);

CREATE TABLE IF NOT EXISTS password_resets (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id     INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    token_hash  TEXT NOT NULL UNIQUE,
    expires_at  TEXT NOT NULL,
    used_at     TEXT,
    created_at  TEXT NOT NULL DEFAULT (datetime('now'))
);
"""


def init_db() -> None:
    with get_conn() as conn:
        conn.executescript(SCHEMA)


def is_empty() -> bool:
    with get_conn() as conn:
        try:
            n = conn.execute("SELECT COUNT(*) AS c FROM listings").fetchone()["c"]
            return n == 0
        except sqlite3.OperationalError:
            return True


# --------------------------------------------------------------------------
# Users
# --------------------------------------------------------------------------
def get_user(user_id: int) -> dict | None:
    with get_conn() as conn:
        return _row(conn.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone())


def get_user_by_email(email: str) -> dict | None:
    with get_conn() as conn:
        return _row(conn.execute("SELECT * FROM users WHERE lower(email)=lower(?)", (email,)).fetchone())


def list_users() -> list[dict]:
    with get_conn() as conn:
        return _rows(conn.execute("SELECT * FROM users ORDER BY created_at").fetchall())


def create_user(email, password_hash, full_name, role="member", is_admin=0, **extra) -> int:
    with get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO users (email, password_hash, full_name, role, is_admin, phone, title, company) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (email, password_hash, full_name, role, is_admin,
             extra.get("phone"), extra.get("title"), extra.get("company")),
        )
        return cur.lastrowid


def update_user(user_id: int, **fields) -> None:
    if not fields:
        return
    cols = ", ".join(f"{k}=?" for k in fields)
    with get_conn() as conn:
        conn.execute(f"UPDATE users SET {cols} WHERE id=?", (*fields.values(), user_id))


def set_password(user_id: int, password_hash: str) -> None:
    update_user(user_id, password_hash=password_hash)


# --------------------------------------------------------------------------
# Listings — query builder
# --------------------------------------------------------------------------
def _apply_filters(filters: dict) -> tuple[str, list]:
    where, params = ["1=1"], []
    f = filters or {}

    if f.get("status"):
        where.append("l.status = ?"); params.append(f["status"])
    else:
        where.append("l.status != 'gone'")

    if f.get("q"):
        like = f"%{f['q'].strip()}%"
        where.append("(l.address_full LIKE ? OR l.city LIKE ? OR l.contact_phone LIKE ? "
                     "OR lr.fb_name LIKE ? OR l.tags LIKE ?)")
        params += [like, like, like, like, like]
    if f.get("city"):
        where.append("l.city = ?"); params.append(f["city"])
    if f.get("state"):
        where.append("l.state = ?"); params.append(f["state"])
    if f.get("min_price") not in (None, ""):
        where.append("l.price >= ?"); params.append(float(f["min_price"]))
    if f.get("max_price") not in (None, ""):
        where.append("l.price <= ?"); params.append(float(f["max_price"]))
    if f.get("min_spread") not in (None, ""):
        where.append("l.spread >= ?"); params.append(float(f["min_spread"]))
    if f.get("min_score") not in (None, ""):
        where.append("l.deal_score >= ?"); params.append(float(f["min_score"]))
    if f.get("meets_70"):
        where.append("l.meets_70 = 1")
    if f.get("source_kind"):
        where.append("l.source_kind = ?"); params.append(f["source_kind"])
    if f.get("property_type"):
        where.append("l.property_type = ?"); params.append(f["property_type"])
    if f.get("stage"):
        if f["stage"] == "__none__":
            where.append("l.stage IS NULL")
        else:
            where.append("l.stage = ?"); params.append(f["stage"])
    if f.get("unreviewed"):
        where.append("l.stage IS NULL")
    if f.get("tag"):
        where.append("l.tags LIKE ?"); params.append(f"%\"{f['tag']}\"%")
    if f.get("assigned_to"):
        where.append("l.assigned_to = ?"); params.append(int(f["assigned_to"]))
    return " AND ".join(where), params


SORT_MAP = {
    "score": "l.deal_score DESC",
    "price": "l.price DESC",
    "spread": "l.spread DESC",
    "posted": "l.posted_at DESC",
    "newest": "l.created_at DESC",
}


def list_listings(filters: dict | None = None, sort: str = "score",
                  limit: int | None = None, offset: int = 0,
                  for_user: int | None = None) -> list[dict]:
    where, params = _apply_filters(filters or {})
    order = SORT_MAP.get(sort, SORT_MAP["score"])
    saved_sel = ""
    if for_user is not None:
        saved_sel = ("(SELECT 1 FROM saved_items s WHERE s.listing_id=l.id AND s.user_id=?) AS is_saved, ")
    sql = (f"SELECT l.*, lr.fb_name AS lister_name, lr.phone AS lister_phone, "
           f"u.full_name AS assignee_name, {saved_sel}"
           f"(SELECT COUNT(*) FROM saved_items si WHERE si.listing_id=l.id) AS save_count "
           f"FROM listings l "
           f"LEFT JOIN listers lr ON lr.id = l.lister_id "
           f"LEFT JOIN users u ON u.id = l.assigned_to "
           f"WHERE {where} ORDER BY {order}")
    if limit:
        sql += f" LIMIT {int(limit)} OFFSET {int(offset)}"
    head = [for_user] if for_user is not None else []
    with get_conn() as conn:
        return _rows(conn.execute(sql, (*head, *params)).fetchall())


def count_listings(filters: dict | None = None) -> int:
    where, params = _apply_filters(filters or {})
    sql = (f"SELECT COUNT(*) AS c FROM listings l "
           f"LEFT JOIN listers lr ON lr.id = l.lister_id WHERE {where}")
    with get_conn() as conn:
        return conn.execute(sql, params).fetchone()["c"]


def get_listing(listing_id: int, for_user: int | None = None) -> dict | None:
    saved_sel = ""
    head = []
    if for_user is not None:
        saved_sel = "(SELECT 1 FROM saved_items s WHERE s.listing_id=l.id AND s.user_id=?) AS is_saved, "
        head = [for_user]
    sql = (f"SELECT l.*, lr.fb_name AS lister_name, lr.phone AS lister_phone, "
           f"lr.email AS lister_email, u.full_name AS assignee_name, {saved_sel}"
           f"(SELECT COUNT(*) FROM saved_items si WHERE si.listing_id=l.id) AS save_count "
           f"FROM listings l LEFT JOIN listers lr ON lr.id=l.lister_id "
           f"LEFT JOIN users u ON u.id=l.assigned_to WHERE l.id=?")
    with get_conn() as conn:
        return _row(conn.execute(sql, (*head, listing_id)).fetchone())


def update_listing(listing_id: int, **fields) -> None:
    if not fields:
        return
    for jc in JSON_COLS & set(fields):
        if not isinstance(fields[jc], str):
            fields[jc] = json.dumps(fields[jc])
    fields["updated_at"] = now_iso()
    cols = ", ".join(f"{k}=?" for k in fields)
    with get_conn() as conn:
        conn.execute(f"UPDATE listings SET {cols} WHERE id=?", (*fields.values(), listing_id))


def set_stage(listing_id: int, stage: str | None, user_id: int | None = None) -> None:
    with get_conn() as conn:
        conn.execute("UPDATE listings SET stage=?, stage_changed_at=?, updated_at=? WHERE id=?",
                     (stage, now_iso(), now_iso(), listing_id))
        label = STAGE_LABELS.get(stage, "Unreviewed") if stage else "Unreviewed"
        conn.execute("INSERT INTO listing_events (listing_id, user_id, kind, summary) VALUES (?,?,?,?)",
                     (listing_id, user_id, "status", f"Moved to {label}"))


def set_tags(listing_id: int, tags: list[str], user_id: int | None = None) -> None:
    with get_conn() as conn:
        conn.execute("UPDATE listings SET tags=?, updated_at=? WHERE id=?",
                     (json.dumps(tags), now_iso(), listing_id))
        conn.execute("INSERT INTO listing_events (listing_id, user_id, kind, summary) VALUES (?,?,?,?)",
                     (listing_id, user_id, "tag", "Updated tags"))


def add_listing(data: dict) -> int:
    cols = [k for k in data if k in _LISTING_COLS]
    for jc in JSON_COLS & set(cols):
        if not isinstance(data[jc], str):
            data[jc] = json.dumps(data[jc])
    placeholders = ", ".join("?" for _ in cols)
    with get_conn() as conn:
        cur = conn.execute(
            f"INSERT INTO listings ({', '.join(cols)}) VALUES ({placeholders})",
            [data[c] for c in cols])
        return cur.lastrowid


_LISTING_COLS = {
    "source", "source_kind", "group_name", "lister_id", "post_url", "posted_at",
    "raw_text", "price", "arv", "est_repair_cost", "spread", "address_full",
    "city", "county", "state", "zip", "latitude", "longitude", "property_type",
    "beds", "baths", "sqft", "year_built", "contact_phone", "contact_email",
    "photos", "description", "status", "stage", "stage_changed_at", "tags",
    "assigned_to", "notes", "deal_score", "meets_70", "score_breakdown",
}


# --------------------------------------------------------------------------
# Saved
# --------------------------------------------------------------------------
def is_saved(user_id: int, listing_id: int) -> bool:
    with get_conn() as conn:
        return conn.execute("SELECT 1 FROM saved_items WHERE user_id=? AND listing_id=?",
                            (user_id, listing_id)).fetchone() is not None


def toggle_saved(user_id: int, listing_id: int) -> bool:
    with get_conn() as conn:
        exists = conn.execute("SELECT 1 FROM saved_items WHERE user_id=? AND listing_id=?",
                              (user_id, listing_id)).fetchone()
        if exists:
            conn.execute("DELETE FROM saved_items WHERE user_id=? AND listing_id=?", (user_id, listing_id))
            return False
        conn.execute("INSERT INTO saved_items (user_id, listing_id) VALUES (?,?)", (user_id, listing_id))
        return True


def saved_listing_ids(user_id: int) -> set[int]:
    with get_conn() as conn:
        return {r["listing_id"] for r in
                conn.execute("SELECT listing_id FROM saved_items WHERE user_id=?", (user_id,)).fetchall()}


# --------------------------------------------------------------------------
# Listing detail extras
# --------------------------------------------------------------------------
def listing_events(listing_id: int, limit: int = 50) -> list[dict]:
    with get_conn() as conn:
        return _rows(conn.execute(
            "SELECT e.*, u.full_name AS user_name FROM listing_events e "
            "LEFT JOIN users u ON u.id=e.user_id WHERE e.listing_id=? "
            "ORDER BY e.created_at DESC LIMIT ?", (listing_id, limit)).fetchall())


def add_event(listing_id: int, kind: str, summary: str, user_id: int | None = None, detail: dict | None = None) -> None:
    with get_conn() as conn:
        conn.execute("INSERT INTO listing_events (listing_id, user_id, kind, summary, detail) VALUES (?,?,?,?,?)",
                     (listing_id, user_id, kind, summary, json.dumps(detail or {})))


def listing_tasks(listing_id: int) -> list[dict]:
    with get_conn() as conn:
        return _rows(conn.execute(
            "SELECT t.*, u.full_name AS assignee_name FROM tasks t "
            "LEFT JOIN users u ON u.id=t.assignee_id WHERE t.listing_id=? "
            "ORDER BY t.status, t.due_date", (listing_id,)).fetchall())


def add_task(listing_id, title, assignee_id=None, due_date=None) -> int:
    with get_conn() as conn:
        cur = conn.execute("INSERT INTO tasks (listing_id, title, assignee_id, due_date) VALUES (?,?,?,?)",
                           (listing_id, title, assignee_id, due_date))
        return cur.lastrowid


def toggle_task(task_id: int) -> None:
    with get_conn() as conn:
        t = conn.execute("SELECT status FROM tasks WHERE id=?", (task_id,)).fetchone()
        if not t:
            return
        new = "open" if t["status"] == "done" else "done"
        conn.execute("UPDATE tasks SET status=?, completed_at=? WHERE id=?",
                     (new, now_iso() if new == "done" else None, task_id))


def tasks_for_user(user_id: int, status: str = "open") -> list[dict]:
    with get_conn() as conn:
        return _rows(conn.execute(
            "SELECT t.*, l.address_full FROM tasks t LEFT JOIN listings l ON l.id=t.listing_id "
            "WHERE t.assignee_id=? AND t.status=? ORDER BY t.due_date", (user_id, status)).fetchall())


def latest_valuation(listing_id: int) -> dict | None:
    with get_conn() as conn:
        return _row(conn.execute(
            "SELECT * FROM valuations WHERE listing_id=? ORDER BY fetched_at DESC LIMIT 1",
            (listing_id,)).fetchone())


def add_valuation(listing_id, zestimate, rent_zestimate=None, comps=None) -> None:
    with get_conn() as conn:
        conn.execute("INSERT INTO valuations (listing_id, zestimate, rent_zestimate, comps) VALUES (?,?,?,?)",
                     (listing_id, zestimate, rent_zestimate, json.dumps(comps or [])))


# --------------------------------------------------------------------------
# Notifications
# --------------------------------------------------------------------------
def notifications_for(user_id: int, only_unread: bool = False, limit: int = 50, kind: str | None = None) -> list[dict]:
    sql = "SELECT * FROM notifications WHERE user_id=?"
    params = [user_id]
    if only_unread:
        sql += " AND read_at IS NULL"
    if kind:
        sql += " AND kind=?"; params.append(kind)
    sql += " ORDER BY created_at DESC LIMIT ?"
    params.append(limit)
    with get_conn() as conn:
        return _rows(conn.execute(sql, params).fetchall())


def unread_count(user_id: int) -> int:
    with get_conn() as conn:
        return conn.execute("SELECT COUNT(*) AS c FROM notifications WHERE user_id=? AND read_at IS NULL",
                            (user_id,)).fetchone()["c"]


def mark_notifications_read(user_id: int, notif_id: int | None = None) -> None:
    with get_conn() as conn:
        if notif_id:
            conn.execute("UPDATE notifications SET read_at=? WHERE id=? AND user_id=?",
                         (now_iso(), notif_id, user_id))
        else:
            conn.execute("UPDATE notifications SET read_at=? WHERE user_id=? AND read_at IS NULL",
                         (now_iso(), user_id))


def add_notification(user_id, kind, body, link=None, created_at=None) -> None:
    with get_conn() as conn:
        if created_at:
            conn.execute("INSERT INTO notifications (user_id, kind, body, link, created_at) VALUES (?,?,?,?,?)",
                         (user_id, kind, body, link, created_at))
        else:
            conn.execute("INSERT INTO notifications (user_id, kind, body, link) VALUES (?,?,?,?)",
                         (user_id, kind, body, link))


# --------------------------------------------------------------------------
# Saved views
# --------------------------------------------------------------------------
def saved_views_for(user_id: int) -> list[dict]:
    with get_conn() as conn:
        return _rows(conn.execute("SELECT * FROM saved_views WHERE user_id=? ORDER BY id", (user_id,)).fetchall())


def add_saved_view(user_id, name, params) -> int:
    with get_conn() as conn:
        cur = conn.execute("INSERT INTO saved_views (user_id, name, params) VALUES (?,?,?)",
                           (user_id, name, json.dumps(params)))
        return cur.lastrowid


# --------------------------------------------------------------------------
# Aggregations / dashboards
# --------------------------------------------------------------------------
def pipeline_summary() -> list[dict]:
    """Per-stage count + sum of spread (pipeline stages only)."""
    out = []
    with get_conn() as conn:
        for st in PIPELINE_STAGES:
            r = conn.execute(
                "SELECT COUNT(*) AS n, COALESCE(SUM(spread),0) AS spread FROM listings "
                "WHERE stage=? AND status!='gone'", (st,)).fetchone()
            out.append({"stage": st, "label": STAGE_LABELS[st], "count": r["n"],
                        "spread": r["spread"], "wip": WIP_LIMITS.get(st)})
    return out


def pipeline_cards() -> dict[str, list[dict]]:
    cards: dict[str, list[dict]] = {s: [] for s in PIPELINE_STAGES}
    with get_conn() as conn:
        rows = _rows(conn.execute(
            "SELECT l.*, lr.fb_name AS lister_name FROM listings l "
            "LEFT JOIN listers lr ON lr.id=l.lister_id "
            "WHERE l.stage IN ('lead','contacted','offer','under_contract','closed') "
            "AND l.status!='gone' ORDER BY l.deal_score DESC").fetchall())
    for r in rows:
        cards[r["stage"]].append(r)
    return cards


def kpis() -> dict:
    with get_conn() as conn:
        live = conn.execute("SELECT COUNT(*) AS c FROM listings WHERE status='live'").fetchone()["c"]
        avg = conn.execute("SELECT AVG(deal_score) AS a FROM listings WHERE status='live'").fetchone()["a"] or 0
        hot = conn.execute("SELECT COUNT(*) AS c FROM listings WHERE deal_score>=85 AND status='live'").fetchone()["c"]
        closed = conn.execute(
            "SELECT COUNT(*) AS c FROM listings WHERE stage='closed' "
            "AND stage_changed_at >= datetime('now','-30 days')").fetchone()["c"]
        stalled = conn.execute(
            "SELECT COUNT(*) AS c FROM listings WHERE stage IN ('lead','contacted','offer','under_contract') "
            "AND stage_changed_at <= datetime('now','-7 days')").fetchone()["c"]
    return {"live": live, "avg_score": round(avg, 1), "hot": hot, "stalled": stalled, "closed_month": closed}


def stalled_deals(days: int = 7, limit: int = 10) -> list[dict]:
    with get_conn() as conn:
        return _rows(conn.execute(
            f"SELECT l.*, lr.fb_name AS lister_name, "
            f"CAST(julianday('now') - julianday(l.stage_changed_at) AS INTEGER) AS days_aging "
            f"FROM listings l LEFT JOIN listers lr ON lr.id=l.lister_id "
            f"WHERE l.stage IN ('lead','contacted','offer','under_contract') "
            f"AND l.stage_changed_at <= datetime('now','-{int(days)} days') "
            f"ORDER BY l.stage_changed_at LIMIT ?", (limit,)).fetchall())


def new_since(iso_ts: str, limit: int = 5) -> tuple[int, list[dict]]:
    with get_conn() as conn:
        n = conn.execute("SELECT COUNT(*) AS c FROM listings WHERE created_at > ? AND status='live'",
                         (iso_ts,)).fetchone()["c"]
        rows = _rows(conn.execute(
            "SELECT l.*, lr.fb_name AS lister_name FROM listings l LEFT JOIN listers lr ON lr.id=l.lister_id "
            "WHERE l.created_at > ? AND l.status='live' ORDER BY l.deal_score DESC LIMIT ?",
            (iso_ts, limit)).fetchall())
    return n, rows


def high_unreviewed(limit: int = 8) -> list[dict]:
    return list_listings({"min_score": 70, "unreviewed": True, "status": "live"}, sort="score", limit=limit)


def distinct_values(col: str) -> list[str]:
    if col not in {"city", "state", "property_type", "group_name"}:
        return []
    with get_conn() as conn:
        rows = conn.execute(
            f"SELECT DISTINCT {col} AS v FROM listings WHERE {col} IS NOT NULL AND {col}!='' ORDER BY {col}"
        ).fetchall()
    return [r["v"] for r in rows]


def all_tags() -> list[str]:
    tags: set[str] = set()
    with get_conn() as conn:
        for r in conn.execute("SELECT tags FROM listings WHERE tags != '[]'").fetchall():
            try:
                tags.update(json.loads(r["tags"]))
            except (json.JSONDecodeError, TypeError):
                pass
    return sorted(tags)


def map_points(filters: dict | None = None) -> list[dict]:
    rows = list_listings(filters or {}, sort="score", limit=500)
    return [{"id": r["id"], "lat": r["latitude"], "lng": r["longitude"],
             "score": r["deal_score"], "address": r["address_full"],
             "price": r["price"], "spread": r["spread"]}
            for r in rows if r.get("latitude") and r.get("longitude")]


def search(q: str, limit: int = 12) -> list[dict]:
    return list_listings({"q": q}, sort="score", limit=limit)


def recent_activity(limit: int = 50, kind: str | None = None) -> list[dict]:
    sql = ("SELECT e.*, u.full_name AS user_name, l.address_full FROM listing_events e "
           "LEFT JOIN users u ON u.id=e.user_id LEFT JOIN listings l ON l.id=e.listing_id ")
    params = []
    if kind:
        sql += "WHERE e.kind=? "
        params.append(kind)
    sql += "ORDER BY e.created_at DESC LIMIT ?"
    params.append(limit)
    with get_conn() as conn:
        return _rows(conn.execute(sql, params).fetchall())
