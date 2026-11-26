"""Business logic shared by the web routes, the SMS channel and the demo seeder."""
import re
from datetime import datetime, timedelta

from werkzeug.security import generate_password_hash

import config


def now_str():
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def code(cid):
    return f"CMP-{cid}"


# ------------------------------------------------------------ log / notifications
def log_status(db, cid, status, note=""):
    db.execute("INSERT INTO status_log (complaint_id, status, note, changed_at) VALUES (?,?,?,?)",
               (cid, status, note, now_str()))


def send_sms(db, phone, body, cid=None):
    """Outgoing SMS. In this project it is only logged (simulated gateway)."""
    if phone:
        db.execute("INSERT INTO sms_log (direction, phone, body, complaint_id, created_at) "
                   "VALUES ('out',?,?,?,?)", (phone, body, cid, now_str()))


def notify_user(db, user_id, cid, message, sms=True):
    db.execute("INSERT INTO notifications (user_id, complaint_id, message, created_at) "
               "VALUES (?,?,?,?)", (user_id, cid, message, now_str()))
    if sms:
        row = db.execute("SELECT phone, role FROM users WHERE id=?", (user_id,)).fetchone()
        if row and row["phone"] and row["role"] == "citizen":
            send_sms(db, row["phone"], message, cid)


def follower_ids(db, cid):
    """Owner, supporters and owners of merged duplicates all follow a complaint."""
    ids = set()
    owner = db.execute("SELECT user_id FROM complaints WHERE id=?", (cid,)).fetchone()
    if owner:
        ids.add(owner["user_id"])
    ids.update(r["user_id"] for r in db.execute(
        "SELECT user_id FROM supporters WHERE complaint_id=?", (cid,)))
    ids.update(r["user_id"] for r in db.execute(
        "SELECT user_id FROM complaints WHERE duplicate_of=?", (cid,)))
    return ids


def notify_followers(db, cid, message, exclude=()):
    for uid in follower_ids(db, cid):
        if uid not in exclude:
            notify_user(db, uid, cid, message)


# ------------------------------------------------------------------- routing
def pick_officer(db, department):
    """Automatic routing: the active officer of the department with the fewest open complaints."""
    row = db.execute(
        """SELECT u.id FROM users u
           WHERE u.role='officer' AND u.is_active=1 AND u.department=?
           ORDER BY (SELECT COUNT(*) FROM complaints c
                     WHERE c.assigned_to=u.id AND c.status IN ('Pending','Verified','In Progress')),
                    u.id
           LIMIT 1""", (department,)).fetchone()
    return row["id"] if row else None


# ------------------------------------------------------------------------ AI
def train_ai(db, ai):
    """(Re)train the AI with complaints whose category was reviewed by staff."""
    rows = db.execute(
        "SELECT category, title, description FROM complaints WHERE category_confirmed=1").fetchall()
    ai.train([(r["category"], f"{r['title']}. {r['description']}") for r in rows])


def candidate_rows(db, limit=300):
    return db.execute(
        """SELECT id, title, description, location, latitude, longitude, category, status
           FROM complaints WHERE status IN ('Pending','Verified','In Progress')
           ORDER BY id DESC LIMIT ?""", (limit,)).fetchall()


def user_context(db, ai, user_id, title, description):
    """Facts about the user's recent activity used by the suspicion check."""
    since = (datetime.now() - timedelta(minutes=10)).strftime("%Y-%m-%d %H:%M")
    recent = db.execute("SELECT COUNT(*) FROM complaints WHERE user_id=? AND created_at>=?",
                        (user_id, since)).fetchone()[0]
    week = (datetime.now() - timedelta(days=7)).strftime("%Y-%m-%d %H:%M")
    prev = [f"{r['title']} {r['description']}" for r in db.execute(
        "SELECT title, description FROM complaints WHERE user_id=? AND created_at>=? "
        "ORDER BY id DESC LIMIT 30", (user_id, week))]
    return recent, ai.is_repeat(title, description, prev)


def create_complaint(db, ai, *, user_id, title, description, category, location,
                     district=None, lat=None, lng=None, image=None, source="web"):
    """Run the AI pipeline (classify, prioritise, duplicate check, verify) and store the complaint."""
    recent, repeats = user_context(db, ai, user_id, title, description)
    result = ai.analyze(title, description, location, lat, lng, candidate_rows(db),
                        recent_count=recent, repeats_own=repeats)
    ai_cat = result["category"]["category"]
    chosen = category if category in config.CATEGORIES else ai_cat
    department = config.CATEGORY_DEPARTMENT[chosen]
    priority = result["priority"]["priority"]
    dups = result["duplicates"]
    duplicate_of = dups[0]["id"] if dups and dups[0]["level"] == "likely" else None
    susp = result["suspicion"]
    officer = pick_officer(db, department)
    stamp = now_str()
    cur = db.execute(
        """INSERT INTO complaints (user_id,title,description,category,location,district,latitude,
           longitude,image,source,language,priority,status,department,assigned_to,ai_category,
           ai_confidence,suspicion_score,suspicion_flags,duplicate_of,created_at,updated_at)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,'Pending',?,?,?,?,?,?,?,?,?)""",
        (user_id, title, description, chosen, location, district or None, lat, lng, image, source,
         result["language"], priority, department, officer, ai_cat,
         result["category"]["confidence"], susp["score"],
         "; ".join(f["label"] for f in susp["flags"]) or None, duplicate_of, stamp, stamp))
    cid = cur.lastrowid
    log_status(db, cid, "Pending", f"Complaint submitted ({source})")
    how = "chosen by the citizen" if category in config.CATEGORIES else \
        f"detected by AI ({int(result['category']['confidence'] * 100)}% sure)"
    log_status(db, cid, "Pending", f"Category {chosen} {how}; routed to {department}.")
    if officer:
        notify_user(db, officer, cid, f"{code(cid)} assigned to you: {title}", sms=False)
    result.update(id=cid, chosen_category=chosen, department=department, duplicate_of=duplicate_of)
    return cid, result


# ------------------------------------------------------------------------ SMS
def get_or_create_sms_user(db, phone):
    digits = re.sub(r"\D", "", phone)
    email = f"sms{digits}@sms.civic.local"
    row = db.execute("SELECT id FROM users WHERE email=?", (email,)).fetchone()
    if row:
        return row["id"]
    cur = db.execute(
        "INSERT INTO users (name, email, phone, password_hash, role, created_at) VALUES (?,?,?,?,?,?)",
        (f"SMS user {digits[-4:]}", email, phone, generate_password_hash(email + now_str()),
         "citizen", now_str()))
    return cur.lastrowid


def handle_sms(db, ai, phone, body):
    """Commands:  REPORT <problem> @ <place>  |  STATUS <id>  |  HELP.  Returns the reply text."""
    phone = (phone or "").strip()
    body = (body or "").strip()
    db.execute("INSERT INTO sms_log (direction, phone, body, created_at) VALUES ('in',?,?,?)",
               (phone, body, now_str()))
    word, _, rest = body.partition(" ")
    cmd = word.upper()
    if cmd == "STATUS":
        digits = re.sub(r"\D", "", rest)
        row = db.execute("SELECT * FROM complaints WHERE id=?", (int(digits),)).fetchone() if digits else None
        reply = (f"{code(row['id'])}: {row['status']}. Dept: {row['department']}. "
                 f"Updated {row['updated_at']}." if row else "Complaint not found. Send STATUS <number>.")
    elif cmd == "HELP" or len(body) < 10:
        reply = "Civic Reporting: REPORT <problem> @ <place> to file a complaint, STATUS <number> to track."
    else:
        text = rest if cmd == "REPORT" else body
        problem, _, place = text.partition("@")
        problem, place = problem.strip(), place.strip() or "Location not given (SMS)"
        user_id = get_or_create_sms_user(db, phone)
        title = (problem[:60] + "...") if len(problem) > 60 else problem
        cid, res = create_complaint(db, ai, user_id=user_id, title=title, description=problem,
                                    category="auto", location=place, source="sms")
        reply = (f"{code(cid)} registered. Category: {res['chosen_category']}, "
                 f"priority {res['priority']['priority']}. Sent to {res['department']}. "
                 f"Reply STATUS {cid} to track.")
        db.execute("UPDATE sms_log SET complaint_id=? WHERE id=(SELECT MAX(id) FROM sms_log "
                   "WHERE direction='in' AND phone=?)", (cid, phone))
    db.execute("INSERT INTO sms_log (direction, phone, body, created_at) VALUES ('out',?,?,?)",
               (phone, reply, now_str()))
    db.commit()
    return reply


# ------------------------------------------------------------------ analytics
def scope_for(user):
    """SQL fragment limiting what an officer sees to their own department."""
    if user and user["role"] == "officer":
        return "AND c.department = ?", [user["department"]]
    return "", []


def _group(db, column, scope, order="n DESC", limit=None):
    sql = (f"SELECT COALESCE({column}, 'Not given') AS label, COUNT(*) AS n FROM complaints c "
           f"WHERE 1=1 {scope[0]} GROUP BY label ORDER BY {order}")
    if limit:
        sql += f" LIMIT {int(limit)}"
    return [dict(r) for r in db.execute(sql, scope[1])]


def hotspots(db, scope=("", []), min_count=3):
    """Group open complaints into ~550 m grid cells; cells with several complaints are hotspots."""
    rows = db.execute(
        f"""SELECT c.id, c.latitude, c.longitude, c.category, c.location FROM complaints c
            WHERE c.latitude IS NOT NULL AND c.longitude IS NOT NULL
            AND c.status IN ('Pending','Verified','In Progress') {scope[0]}""", scope[1]).fetchall()
    cells = {}
    for r in rows:
        key = (round(r["latitude"] / 0.005), round(r["longitude"] / 0.005))
        cells.setdefault(key, []).append(r)
    out = []
    for items in cells.values():
        if len(items) < min_count:
            continue
        cats = {}
        for i in items:
            cats[i["category"]] = cats.get(i["category"], 0) + 1
        out.append({
            "lat": sum(i["latitude"] for i in items) / len(items),
            "lng": sum(i["longitude"] for i in items) / len(items),
            "count": len(items),
            "top_category": max(cats, key=cats.get),
            "place": items[0]["location"],
            "ids": [i["id"] for i in items][:6]})
    out.sort(key=lambda h: h["count"], reverse=True)
    return out


def analytics(db, scope=("", [])):
    s = scope
    if getattr(db, "is_pg", False):
        hours_sql = "CAST(ROUND(CAST(AVG(EXTRACT(EPOCH FROM (CAST(resolved_at AS TIMESTAMP) - CAST(created_at AS TIMESTAMP))) / 3600) AS NUMERIC), 1) AS DOUBLE PRECISION)"
    else:
        hours_sql = "CAST(ROUND(CAST(AVG((julianday(resolved_at) - julianday(created_at)) * 24) AS NUMERIC), 1) AS DOUBLE PRECISION)"
    total = db.execute(f"SELECT COUNT(*) FROM complaints c WHERE 1=1 {s[0]}", s[1]).fetchone()[0]
    days = [(datetime.now() - timedelta(days=i)).strftime("%Y-%m-%d") for i in range(13, -1, -1)]
    created = {r["d"]: r["n"] for r in db.execute(
        f"SELECT substr(created_at,1,10) d, COUNT(*) n FROM complaints c WHERE 1=1 {s[0]} GROUP BY d", s[1])}
    resolved = {r["d"]: r["n"] for r in db.execute(
        f"SELECT substr(resolved_at,1,10) d, COUNT(*) n FROM complaints c "
        f"WHERE resolved_at IS NOT NULL {s[0]} GROUP BY d", s[1])}
    resolution = [dict(r) for r in db.execute(
        f"""SELECT department label,
                   {hours_sql} hours,
                   COUNT(*) n
            FROM complaints c WHERE resolved_at IS NOT NULL {s[0]} GROUP BY department""", s[1])]
    dept_stats = [dict(r) for r in db.execute(
        f"""SELECT department label, COUNT(*) total,
                   SUM(CASE WHEN status='Resolved' THEN 1 ELSE 0 END) resolved,
                   SUM(CASE WHEN status IN ('Pending','Verified','In Progress') THEN 1 ELSE 0 END) open,
                   CAST(ROUND(CAST(AVG(feedback_rating) AS NUMERIC), 1) AS DOUBLE PRECISION) rating
            FROM complaints c WHERE 1=1 {s[0]} GROUP BY department ORDER BY total DESC""", s[1])]
    agree = db.execute(
        f"""SELECT COUNT(*) n, SUM(CASE WHEN ai_category = category THEN 1 ELSE 0 END) ok FROM complaints c
            WHERE ai_category IS NOT NULL {s[0]}""", s[1]).fetchone()
    rating = db.execute(f"SELECT CAST(ROUND(CAST(AVG(feedback_rating) AS NUMERIC),1) AS DOUBLE PRECISION) FROM complaints c "
                        f"WHERE feedback_rating IS NOT NULL {s[0]}", s[1]).fetchone()[0]
    return {
        "total": total,
        "status": _group(db, "status", s),
        "category": _group(db, "category", s),
        "department": _group(db, "department", s),
        "district": _group(db, "district", s, limit=8),
        "source": _group(db, "source", s),
        "priority": _group(db, "priority", s),
        "trend": {"days": [d[5:] for d in days],
                  "created": [created.get(d, 0) for d in days],
                  "resolved": [resolved.get(d, 0) for d in days]},
        "resolution": resolution,
        "dept_stats": dept_stats,
        "flagged": db.execute(f"SELECT COUNT(*) FROM complaints c WHERE suspicion_score>=? "
                              f"AND status NOT IN ('Rejected','Resolved') {s[0]}",
                              [config.SUSPICIOUS_AT] + s[1]).fetchone()[0],
        "duplicates": db.execute(f"SELECT COUNT(*) FROM complaints c WHERE duplicate_of IS NOT NULL {s[0]}",
                                 s[1]).fetchone()[0],
        "avg_rating": rating,
        "ai_agreement": (round(agree["ok"] / agree["n"] * 100) if agree["n"] else None),
        "hotspots": hotspots(db, s),
        "repeat_places": [dict(r) for r in db.execute(
            f"""SELECT MIN(location) label, COUNT(*) n FROM complaints c
                WHERE status IN ('Pending','Verified','In Progress') {s[0]}
                GROUP BY lower(location) HAVING COUNT(*) >= 2 ORDER BY n DESC LIMIT 6""", s[1])],
    }
