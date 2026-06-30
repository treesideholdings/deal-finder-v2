"""Seed the SQLite database with realistic demo data.

Run:
    python seed.py            # wipe + reseed
    python seed.py --if-empty # only seed if listings table is empty

Generates ~80 listings across the Philadelphia / South Jersey / Eastern PA
region, two demo users, tags, stage assignments, notes, events, tasks,
notifications, saved views, and saved items. Scores are computed with the
ported v1 scorer so they match production semantics.
"""
from __future__ import annotations

import json
import os
import random
import sys
from datetime import datetime, timedelta, timezone

from werkzeug.security import generate_password_hash

import db_adapter as db
from scoring import score_listing, compute_mao

random.seed(20260630)
NOW = datetime.now(timezone.utc)


def iso(dt: datetime) -> str:
    return dt.replace(tzinfo=timezone.utc).isoformat() if dt.tzinfo is None else dt.isoformat()


# region: city, state, county, zip prefix, lat range, lng range
CITIES = [
    ("Philadelphia", "PA", "Philadelphia", "191", (39.90, 40.07), (-75.23, -75.02)),
    ("Camden", "NJ", "Camden", "081", (39.92, 39.96), (-75.13, -75.08)),
    ("Cherry Hill", "NJ", "Camden", "080", (39.92, 39.96), (-75.04, -74.96)),
    ("Reading", "PA", "Berks", "196", (40.31, 40.36), (-75.95, -75.90)),
    ("Allentown", "PA", "Lehigh", "181", (40.58, 40.63), (-75.51, -75.44)),
    ("Trenton", "NJ", "Mercer", "086", (40.20, 40.24), (-74.79, -74.74)),
    ("Wilmington", "DE", "New Castle", "198", (39.72, 39.77), (-75.58, -75.52)),
]

STREETS = [
    "Spruce St", "Pine St", "Wharton St", "Tasker St", "Dickinson St", "Lehigh Ave",
    "Girard Ave", "Fairmount Ave", "Federal St", "Snyder Ave", "Passyunk Ave",
    "Cumberland St", "York St", "Diamond St", "Tioga St", "Allegheny Ave",
    "Cooper St", "Haddon Ave", "Kaighn Ave", "Mickle Blvd", "Penn St",
    "Hamilton St", "Linden St", "Tilghman St", "Greenwich St", "Market St",
    "Union St", "Delaware Ave", "Concord Ave", "Lancaster Ave", "Chestnut St",
]

PROPERTY_TYPES = ["Row/Townhouse", "Single Family", "Duplex", "Multi-Family", "Twin/Semi-Detached"]
GROUPS = [
    "Philly Wholesale Deals", "South Jersey Investors", "PA Off-Market Properties",
    "Distressed Homes DMV", "Cash Buyers Network — Philly", "Fix & Flip Northeast",
]
LISTER_NAMES = [
    ("Marcus Bell", "(215) 555-0182"), ("Dana Whitfield", "(856) 555-0147"),
    ("Tariq Johnson", "(267) 555-0123"), ("Lena Park", "(610) 555-0198"),
    ("Carlos Mendez", "(484) 555-0166"), ("Brianna Cole", "(302) 555-0119"),
    ("Sam Iverson", "(609) 555-0175"), ("Priya Nair", "(215) 555-0144"),
    ("Devon Wright", "(856) 555-0133"), ("Grace Liu", "(267) 555-0190"),
]
TAG_POOL = ["fire", "needs-rehab", "vacant", "tenant-occupied", "estate-sale",
            "motivated-seller", "cash-only", "verified", "drive-by", "callback"]
DESCRIPTIONS = [
    "Vacant brick row, full gut needed. Seller motivated, quick close preferred.",
    "Estate sale, original owner 40+ years. Solid bones, dated interior.",
    "Tenant-occupied duplex, both units paying. Off-market, cash buyers only.",
    "Fire-damaged shell, structural intact. Priced for the right rehabber.",
    "Probate property, heirs want out fast. Roof recently replaced.",
    "Wholesale assignment, clean title, ready to assign this week.",
    "Boarded-up corner property, high-traffic block, strong ARV comps nearby.",
    "Inherited home, no repairs done since 1998. Big upside after cosmetic work.",
    "Pre-foreclosure, owner relocating. Needs kitchen + baths, otherwise livable.",
    "Distressed multi-family, partial vacancy. Value-add play for buy-and-hold.",
]


def addr_for(city_tuple):
    city, state, county, zprefix, lat_r, lng_r = city_tuple
    num = random.randint(100, 3999)
    street = random.choice(STREETS)
    zipc = zprefix + str(random.randint(10, 99))
    lat = round(random.uniform(*lat_r), 6)
    lng = round(random.uniform(*lng_r), 6)
    return f"{num} {street}", city, state, county, zipc, lat, lng


def photos_for(seed: int, n: int) -> list[str]:
    return [f"https://picsum.photos/seed/df{seed}-{i}/960/640" for i in range(n)]


def make_listing(idx: int, posted_days_ago: float, lister_id: int) -> dict:
    ct = random.choice(CITIES)
    street, city, state, county, zipc, lat, lng = addr_for(ct)
    ptype = random.choice(PROPERTY_TYPES)

    # Build economics so scores land in a realistic spread.
    arv = random.choice([165000, 185000, 210000, 240000, 275000, 310000, 350000, 420000])
    repair = random.choice([15000, 25000, 35000, 45000, 60000, 80000])
    margin_target = random.uniform(0.05, 0.42)
    price = max(20000, round((arv * (1 - margin_target) - repair) / 1000) * 1000)
    spread = round(arv - price - repair, 2)

    beds = random.choice([2, 2, 3, 3, 3, 4, 4, 5])
    baths = random.choice([1, 1, 1.5, 2, 2, 2.5, 3])
    sqft = random.choice([900, 1050, 1200, 1380, 1500, 1750, 2100, 2600])
    year = random.choice([1900, 1915, 1925, 1940, 1955, 1962, 1978, 1990])
    posted = NOW - timedelta(days=posted_days_ago, hours=random.randint(0, 23))

    rec = {
        "source": "facebook_group", "source_kind": "facebook_group",
        "group_name": random.choice(GROUPS), "lister_id": lister_id,
        "post_url": f"https://facebook.com/groups/deals/posts/{1000000 + idx}",
        "posted_at": iso(posted),
        "raw_text": random.choice(DESCRIPTIONS),
        "price": price, "arv": arv, "est_repair_cost": repair, "spread": spread,
        "address_full": f"{street}, {city}, {state} {zipc}",
        "city": city, "state": state, "county": county, "zip": zipc,
        "latitude": lat, "longitude": lng,
        "property_type": ptype, "beds": beds, "baths": baths, "sqft": sqft, "year_built": year,
        "contact_phone": None, "contact_email": None,
        "photos": photos_for(idx, random.randint(2, 4)),
        "description": random.choice(DESCRIPTIONS),
        "status": "live", "stage": None, "tags": [],
    }
    score, breakdown = score_listing(rec, now=NOW)
    rec["deal_score"] = score
    rec["meets_70"] = 1 if breakdown["detail"].get("meets_70_rule") else 0
    rec["score_breakdown"] = breakdown
    return rec


def boost_to(target_min: float, rec: dict) -> dict:
    """Nudge economics until deal_score >= target_min (for the 'hot' bucket)."""
    arv = rec["arv"]
    repair = 20000
    price = round((arv * 0.55) / 1000) * 1000  # very deep discount
    rec["price"] = price
    rec["est_repair_cost"] = repair
    rec["spread"] = round(arv - price - repair, 2)
    rec["posted_at"] = iso(NOW - timedelta(hours=random.randint(2, 30)))  # fresh => recency high
    score, breakdown = score_listing(rec, now=NOW)
    rec["deal_score"] = score
    rec["meets_70"] = 1 if breakdown["detail"].get("meets_70_rule") else 0
    rec["score_breakdown"] = breakdown
    return rec


def main(if_empty: bool = False):
    db.init_db()
    if if_empty and not db.is_empty():
        print("Database already seeded; skipping (--if-empty).")
        return

    # Wipe (order respects FKs)
    with db.get_conn() as conn:
        for t in ["listing_events", "tasks", "valuations", "saved_items", "saved_views",
                  "notifications", "password_resets", "listings", "listers", "users"]:
            conn.execute(f"DELETE FROM {t}")
        for t in ["listings", "listers", "users", "listing_events", "tasks",
                  "valuations", "saved_views", "notifications"]:
            conn.execute("DELETE FROM sqlite_sequence WHERE name=?", (t,))

    # --- users ---
    shia_id = db.create_user("shia@treesideholdings.com", generate_password_hash("demo"),
                             "Shia Devereaux", role="admin", is_admin=1,
                             title="Principal", company="Treeside Holdings", phone="(215) 555-0100")
    rep_id = db.create_user("rep@treesideholdings.com", generate_password_hash("demo"),
                            "Reggie Park", role="member", is_admin=0,
                            title="Acquisitions Rep", company="Treeside Holdings", phone="(267) 555-0200")
    db.update_user(shia_id, last_login_at=iso(NOW - timedelta(days=1, hours=4)))
    db.update_user(rep_id, last_login_at=iso(NOW - timedelta(days=2)))

    # --- listers ---
    lister_ids = []
    with db.get_conn() as conn:
        for name, phone in LISTER_NAMES:
            cur = conn.execute("INSERT INTO listers (fb_name, phone) VALUES (?,?)", (name, phone))
            lister_ids.append(cur.lastrowid)

    def rl():
        return random.choice(lister_ids)

    listing_ids: list[int] = []
    idx = 1

    def insert(rec):
        nonlocal idx
        # 70% of listings expose a contact phone (drives completeness)
        if random.random() < 0.7:
            rec["contact_phone"] = LISTER_NAMES[lister_ids.index(rec["lister_id"])][1]
        lid = db.add_listing(rec)
        listing_ids.append(lid)
        idx += 1
        return lid

    # 20 fresh, unreviewed (posted < 2 days)
    fresh_ids = []
    for _ in range(20):
        rec = make_listing(idx, random.uniform(0.05, 1.9), rl())
        lid = insert(rec)
        fresh_ids.append(lid)
        db.add_event(lid, "created", "Imported from Facebook group", detail={"group": rec["group_name"]})

    # 15 high-score (>=85) hot deals — fresh, deep discounts
    hot_ids = []
    for _ in range(15):
        rec = boost_to(85, make_listing(idx, random.uniform(0.1, 2.0), rl()))
        rec["tags"] = ["fire"] + random.sample(TAG_POOL[1:], random.randint(0, 2))
        lid = insert(rec)
        hot_ids.append(lid)
        db.add_event(lid, "created", "Imported from Facebook group")

    # 30 in various pipeline stages
    staged_ids = []
    for _ in range(30):
        rec = make_listing(idx, random.uniform(2, 40), rl())
        st = random.choice(["lead", "lead", "contacted", "contacted", "offer", "under_contract"])
        rec["stage"] = st
        rec["assigned_to"] = random.choice([shia_id, rep_id])
        rec["tags"] = random.sample(TAG_POOL, random.randint(0, 3))
        # stage_changed_at: some recent, some stalled (>7d)
        aged = random.choice([1, 2, 3, 5, 8, 11, 16, 22])
        rec["stage_changed_at"] = iso(NOW - timedelta(days=aged))
        if random.random() < 0.4:
            rec["notes"] = random.choice([
                "Left voicemail, waiting on callback.",
                "Seller wants 5k more than our MAO. Negotiating.",
                "Walked the property — roof is shot, adjust repairs up.",
                "Title cleared. Drafting offer letter.",
            ])
        lid = insert(rec)
        staged_ids.append(lid)
        db.add_event(lid, "created", "Imported from Facebook group")
        db.add_event(lid, "status", f"Moved to {db.STAGE_LABELS[st]}",
                     user_id=random.choice([shia_id, rep_id]))

    # 10 closed in last 60 days
    closed_ids = []
    for _ in range(10):
        rec = make_listing(idx, random.uniform(30, 90), rl())
        rec["stage"] = "closed"
        rec["status"] = "live"
        rec["assigned_to"] = random.choice([shia_id, rep_id])
        rec["stage_changed_at"] = iso(NOW - timedelta(days=random.randint(2, 58)))
        rec["tags"] = ["verified"]
        lid = insert(rec)
        closed_ids.append(lid)
        db.add_event(lid, "status", "Moved to Closed", user_id=shia_id)

    # 5 archived / passed
    for _ in range(5):
        rec = make_listing(idx, random.uniform(20, 70), rl())
        rec["stage"] = "dead"
        rec["status"] = "archived"
        rec["stage_changed_at"] = iso(NOW - timedelta(days=random.randint(5, 40)))
        lid = insert(rec)
        db.add_event(lid, "status", "Marked as Passed", user_id=rep_id)

    # --- tasks (assigned to current users) ---
    task_targets = random.sample(staged_ids, 6)
    for i, lid in enumerate(task_targets):
        assignee = shia_id if i % 2 == 0 else rep_id
        title = random.choice([
            "Call lister to confirm price", "Schedule property walkthrough",
            "Run comps in ARV Pro", "Send offer letter", "Follow up on inspection",
            "Verify title is clean",
        ])
        due = (NOW + timedelta(days=random.randint(-2, 5))).date().isoformat()
        db.add_task(lid, title, assignee_id=assignee, due_date=due)

    # --- valuations for some staged listings ---
    for lid in random.sample(staged_ids + hot_ids, 12):
        rec = db.get_listing(lid)
        z = round((rec["arv"] or 200000) * random.uniform(0.92, 1.08))
        db.add_valuation(lid, z, rent_zestimate=round(z * 0.008),
                         comps=[{"address": "comp nearby", "price": round(z * random.uniform(0.9, 1.1))}
                                for _ in range(3)])
        db.add_event(lid, "valuation", f"Pulled Zillow zestimate ${z:,.0f}", user_id=shia_id)

    # --- saved items ---
    for lid in random.sample(hot_ids + fresh_ids, 8):
        db.toggle_saved(shia_id, lid)
    for lid in random.sample(hot_ids + staged_ids, 5):
        db.toggle_saved(rep_id, lid)

    # --- saved views ---
    db.add_saved_view(shia_id, "Hot (\u226585)", {"min_score": 85})
    db.add_saved_view(shia_id, "New today", {"unreviewed": True, "sort": "newest"})
    db.add_saved_view(shia_id, "My pipeline", {"assigned_to": shia_id})
    db.add_saved_view(shia_id, "Cherry Hill", {"city": "Cherry Hill"})

    # --- notifications (3-5 unread) ---
    db.add_notification(shia_id, "new_listing", f"{len(hot_ids)} new hot deals scored \u226585 overnight",
                        link="/deals?min_score=85")
    db.add_notification(shia_id, "mention", "Reggie mentioned you on 1200 Wharton St",
                        link=f"/deals/{staged_ids[0]}")
    db.add_notification(shia_id, "task", "Task due tomorrow: Send offer letter",
                        link=f"/deals/{task_targets[0]}")
    db.add_notification(shia_id, "system", "Weekly pipeline report is ready", link="/activity")
    # one read
    db.add_notification(shia_id, "new_listing", "12 new listings imported", link="/deals")
    with db.get_conn() as conn:
        conn.execute("UPDATE notifications SET read_at=? WHERE user_id=? AND kind='new_listing' "
                     "AND body LIKE '12 new%'", (iso(NOW - timedelta(hours=20)), shia_id))
    db.add_notification(rep_id, "task", "You have 3 open tasks", link="/activity")
    db.add_notification(rep_id, "new_listing", "New deal in Camden scored 91", link="/deals")

    print(f"Seeded {len(listing_ids)} listings, 2 users, "
          f"{len(task_targets)} tasks. DB at {db.CFG.DB_PATH}")


if __name__ == "__main__":
    main(if_empty="--if-empty" in sys.argv)
