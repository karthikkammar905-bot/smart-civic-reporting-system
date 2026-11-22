"""Smart Civic Reporting System - Flask backend.

Citizens report civic problems (text, voice, photo, GPS or SMS). The built-in AI finds the
category, priority and duplicates, routes the complaint to a department, and officers manage
it from a dashboard. Citizens follow progress, get notifications and give feedback.

Run:  python app.py        then open http://127.0.0.1:5000
"""
import csv
import io
import os
import re
import secrets
import sqlite3
import urllib.request
import time
import uuid
from functools import wraps

from flask import (Flask, Response, abort, flash, g, jsonify, redirect, render_template,
                   request, session, url_for)
from markupsafe import escape
from werkzeug.security import check_password_hash, generate_password_hash
import mailer
from werkzeug.utils import secure_filename

import config
import database as dbm
import services
from ai import CivicAI
from ai.engine import haversine_m
from ai.evaluate import evaluate
from i18n import LANGS, translate

app = Flask(__name__)
app.config.update(
    SECRET_KEY=config.load_secret_key(),
    MAX_CONTENT_LENGTH=config.MAX_UPLOAD_MB * 1024 * 1024,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    PERMANENT_SESSION_LIFETIME=14 * 24 * 3600,  # "Remember me" keeps a login for 14 days
)
os.makedirs(config.UPLOAD_DIR, exist_ok=True)
dbm.init_db()
app.teardown_appcontext(dbm.close_db)

AI = CivicAI()


def retrain():
    """Train the AI with the seed data plus complaints that staff have reviewed."""
    conn = dbm.connect()
    services.train_ai(conn, AI)
    conn.close()


retrain()

PRIORITY_RANK = {"High": 3, "Medium": 2, "Low": 1}
FAILED_LOGINS = {}


# ===================================================================== helpers
def to_float(value, low, high):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if low <= number <= high else None


def sniff_image(head):
    return (head.startswith(b"\x89PNG\r\n\x1a\n") or head[:3] == b"\xff\xd8\xff"
            or head[:6] in (b"GIF87a", b"GIF89a")
            or (head[:4] == b"RIFF" and head[8:12] == b"WEBP"))


MIME_TYPES = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "gif": "image/gif", "webp": "image/webp"}


def upload_photo(name, data, ext):
    """Store a photo in Supabase Storage and return its public address (None if the upload fails)."""
    url = f"{config.SUPABASE_URL}/storage/v1/object/{config.SUPABASE_BUCKET}/{name}"
    req = urllib.request.Request(url, data=data, method="POST", headers={
        "Authorization": f"Bearer {config.SUPABASE_KEY}", "apikey": config.SUPABASE_KEY,
        "Content-Type": MIME_TYPES.get(ext, "application/octet-stream")})
    try:
        with urllib.request.urlopen(req, timeout=30):
            pass
    except Exception:
        app.logger.exception("Photo upload to Supabase failed")
        return None
    return f"{config.SUPABASE_URL}/storage/v1/object/public/{config.SUPABASE_BUCKET}/{name}"


def save_image(file):
    """Store an uploaded photo under a random name after checking extension AND file header."""
    if not file or not file.filename or "." not in file.filename:
        return None
    ext = file.filename.rsplit(".", 1)[1].lower()
    if ext not in config.ALLOWED_EXT:
        return None
    head = file.stream.read(16)
    file.stream.seek(0)
    if not sniff_image(head):
        return None
    name = secure_filename(f"{uuid.uuid4().hex}.{ext}")
    data = file.stream.read()
    if config.SUPABASE_URL and config.SUPABASE_KEY:
        return upload_photo(name, data, ext)  # Render: photos go to Supabase Storage
    with open(os.path.join(config.UPLOAD_DIR, name), "wb") as fh:
        fh.write(data)
    return name


def csrf_token():
    if "_csrf" not in session:
        session["_csrf"] = secrets.token_hex(16)
    return session["_csrf"]


def too_many_attempts(key):
    now = time.time()
    FAILED_LOGINS[key] = [t for t in FAILED_LOGINS.get(key, []) if now - t < 300]
    return len(FAILED_LOGINS[key]) >= 5


def login_required(view):
    @wraps(view)
    def wrapped(*a, **kw):
        if g.user is None:
            flash("Please log in first.", "warning")
            return redirect(url_for("login", next=request.path))
        return view(*a, **kw)
    return wrapped


def staff_required(view):
    @wraps(view)
    def wrapped(*a, **kw):
        if g.user["role"] not in ("officer", "admin"):
            flash("Officers and administrators only.", "danger")
            return redirect(url_for("dashboard"))
        return view(*a, **kw)
    return wrapped


def admin_required(view):
    @wraps(view)
    def wrapped(*a, **kw):
        if g.user["role"] != "admin":
            flash("Administrators only.", "danger")
            return redirect(url_for("dashboard"))
        return view(*a, **kw)
    return wrapped


def get_complaint(cid):
    return dbm.get_db().execute(
        """SELECT c.*, u.name AS reporter, o.name AS officer_name
           FROM complaints c JOIN users u ON u.id = c.user_id
           LEFT JOIN users o ON o.id = c.assigned_to WHERE c.id=?""", (cid,)).fetchone()


def staff_can_see(c):
    if g.user["role"] == "admin":
        return True
    return g.user["role"] == "officer" and c["department"] == g.user["department"]


# ============================================================ request lifecycle
@app.before_request
def load_user_and_check_csrf():
    if request.endpoint == "static":
        return
    g.user = None
    uid = session.get("user_id")
    if uid:
        row = dbm.get_db().execute("SELECT * FROM users WHERE id=? AND is_active=1", (uid,)).fetchone()
        if row:
            g.user = row
        else:
            session.clear()
    if request.method in ("POST", "PUT", "PATCH", "DELETE") and request.endpoint != "sms_incoming":
        sent = request.form.get("csrf_token") or request.headers.get("X-CSRFToken") or ""
        if not secrets.compare_digest(sent, session.get("_csrf", "")):
            abort(400, "Your session expired. Go back, refresh the page and try again.")


@app.context_processor
def inject():
    lang = session.get("lang", "en")
    unread = 0
    if getattr(g, "user", None):
        unread = dbm.get_db().execute(
            "SELECT COUNT(*) FROM notifications WHERE user_id=? AND is_read=0",
            (g.user["id"],)).fetchone()[0]
    names = {x: translate(x, lang) for x in
             config.CATEGORIES + config.PRIORITIES + config.DEPARTMENTS + config.STATUSES}
    return dict(_=lambda s: translate(s, lang), lang=lang, LANGS=LANGS, csrf_token=csrf_token, NAMES=names,
                unread=unread, user=getattr(g, "user", None), STATUSES=config.STATUSES,
                FLOW=config.FLOW, CATEGORIES=config.CATEGORIES, DEPARTMENTS=config.DEPARTMENTS,
                DISTRICTS=config.DISTRICTS, PRIORITIES=config.PRIORITIES, code=services.code,
                sms_enabled=os.environ.get("SMS_SIMULATOR", "1") == "1")


@app.errorhandler(400)
@app.errorhandler(403)
@app.errorhandler(404)
@app.errorhandler(413)
@app.errorhandler(500)
def show_error(err):
    code = getattr(err, "code", 500)
    messages = {400: "Bad request", 403: "Not allowed", 404: "Page not found",
                413: f"File too large (maximum {config.MAX_UPLOAD_MB} MB)",
                500: "Something went wrong on our side"}
    detail = getattr(err, "description", "") if code in (400, 403) else ""
    return render_template("error.html", status_code=code, title=messages.get(code, "Error"),
                           detail=detail), code


# ================================================================ public pages
@app.route("/")
def index():
    db = dbm.get_db()
    count = lambda where="": db.execute(f"SELECT COUNT(*) FROM complaints {where}").fetchone()[0]
    stats = {
        "total": count(),
        "pending": count("WHERE status IN ('Pending','Verified')"),
        "progress": count("WHERE status='In Progress'"),
        "resolved": count("WHERE status='Resolved'"),
    }
    recent = db.execute(
        "SELECT id, title, category, location, status, priority FROM complaints "
        "WHERE status != 'Rejected' ORDER BY id DESC LIMIT 5").fetchall()
    return render_template("index.html", stats=stats, recent=recent)


@app.route("/set-language/<lang>")
def set_language(lang):
    if lang in LANGS:
        session["lang"] = lang
    target = request.referrer or url_for("index")
    return redirect(target if target.startswith(request.host_url) else url_for("index"))


@app.route("/track")
def track():
    query = request.args.get("id", "").strip()
    complaint, log = None, []
    if query:
        digits = re.sub(r"\D", "", query.upper().replace("CMP-", ""))
        if digits:
            complaint = get_complaint(int(digits))
        if complaint:
            log = dbm.get_db().execute(
                "SELECT * FROM status_log WHERE complaint_id=? ORDER BY id", (complaint["id"],)).fetchall()
        else:
            flash("No complaint found with that ID.", "warning")
    supported = False
    if complaint and g.user:
        supported = bool(dbm.get_db().execute(
            "SELECT 1 FROM supporters WHERE complaint_id=? AND user_id=?",
            (complaint["id"], g.user["id"])).fetchone())
    return render_template("track.html", c=complaint, log=log, q=query, supported=supported)


@app.route("/map")
def issue_map():
    return render_template("map.html")


@app.route("/api/map-data")
def api_map_data():
    db = dbm.get_db()
    rows = db.execute(
        """SELECT id, title, category, location, district, status, priority, latitude, longitude,
                  support_count FROM complaints
           WHERE latitude IS NOT NULL AND longitude IS NOT NULL AND status != 'Rejected'""").fetchall()
    return jsonify(complaints=[dict(r) for r in rows], hotspots=services.hotspots(db))


# ===================================================================== SMS
@app.route("/sms-simulator", methods=["GET", "POST"])
def sms_simulator():
    if os.environ.get("SMS_SIMULATOR", "1") != "1":
        abort(404)
    db = dbm.get_db()
    if request.method == "POST":
        phone = re.sub(r"[^\d+]", "", request.form.get("phone", ""))
        body = request.form.get("body", "").strip()[:500]
        if len(re.sub(r"\D", "", phone)) < 10 or not body:
            flash("Enter a phone number (10 digits or more) and a message.", "danger")
            return redirect(url_for("sms_simulator", phone=phone))
        services.handle_sms(db, AI, phone, body)
        return redirect(url_for("sms_simulator", phone=phone))
    phone = re.sub(r"[^\d+]", "", request.args.get("phone", ""))
    messages = []
    if phone:
        messages = list(reversed(db.execute(
            "SELECT * FROM sms_log WHERE phone=? ORDER BY id DESC LIMIT 30", (phone,)).fetchall()))
    return render_template("sms_simulator.html", phone=phone, messages=messages)


@app.route("/api/sms/incoming", methods=["POST"])
def sms_incoming():
    """Webhook for a real SMS gateway (Twilio-style: From, Body). Set SMS_WEBHOOK_TOKEN to protect it."""
    token = os.environ.get("SMS_WEBHOOK_TOKEN")
    if token and request.args.get("token") != token:
        abort(403)
    reply = services.handle_sms(dbm.get_db(), AI, request.form.get("From", ""), request.form.get("Body", ""))
    xml = f'<?xml version="1.0" encoding="UTF-8"?><Response><Message>{escape(reply)}</Message></Response>'
    return Response(xml, mimetype="text/xml")


# ============================================================== authentication
@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        phone = re.sub(r"[^\d+]", "", request.form.get("phone", ""))
        password = request.form.get("password", "")
        if not name or not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email) or len(password) < 6:
            flash("Enter your name, a valid email and a password of at least 6 characters.", "danger")
            return render_template("register.html", form=request.form)
        try:
            dbm.get_db().execute(
                "INSERT INTO users (name, email, phone, password_hash, created_at) VALUES (?,?,?,?,?)",
                (name, email, phone or None, generate_password_hash(password), services.now_str()))
            dbm.get_db().commit()
        except dbm.IntegrityError:
            flash("Email already registered.", "danger")
            return render_template("register.html", form=request.form)
        flash("Registration successful. Please log in.", "success")
        return redirect(url_for("login"))
    return render_template("register.html", form={})


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        key = f"{email}|{request.remote_addr}"
        if too_many_attempts(key):
            flash("Too many failed attempts. Please wait 5 minutes and try again.", "danger")
            return render_template("login.html")
        user = dbm.get_db().execute("SELECT * FROM users WHERE email=? AND is_active=1", (email,)).fetchone()
        if user and check_password_hash(user["password_hash"], request.form.get("password", "")):
            FAILED_LOGINS.pop(key, None)
            lang = session.get("lang", "en")
            session.clear()
            session.update(user_id=user["id"], lang=lang)
            # "Remember me" ticked: keep the login after the browser closes. Otherwise it ends with the browser.
            session.permanent = request.form.get("remember") == "1"
            nxt = request.args.get("next", "")
            if nxt.startswith("/") and not nxt.startswith("//"):
                return redirect(nxt)
            return redirect(url_for("dashboard"))
        FAILED_LOGINS.setdefault(key, []).append(time.time())
        flash("Invalid email or password.", "danger")
    return render_template("login.html")


RESET_REQUESTS = {}      # email -> time of last code request (cooldown)
RESET_TTL = 600         # code valid for 10 minutes
RESET_MAX_TRIES = 5
RESET_COOLDOWN = 60     # seconds between codes for the same email


@app.route("/forgot-password", methods=["GET", "POST"])
def forgot_password():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        db = dbm.get_db()
        user = db.execute("SELECT * FROM users WHERE email=? AND is_active=1", (email,)).fetchone()
        if user and time.time() - RESET_REQUESTS.get(email, 0) >= RESET_COOLDOWN:
            RESET_REQUESTS[email] = time.time()
            code = f"{secrets.randbelow(1000000):06d}"
            db.execute("UPDATE password_resets SET used=1 WHERE user_id=? AND used=0", (user["id"],))
            db.execute("INSERT INTO password_resets (user_id, code_hash, expires_at, created_at) VALUES (?,?,?,?)",
                       (user["id"], generate_password_hash(code), time.time() + RESET_TTL, services.now_str()))
            db.commit()
            body = (f"Hello {user['name']},\n\n"
                    f"Your password reset code is: {code}\n\n"
                    "It expires in 10 minutes. If you did not ask to reset your password, ignore this email.\n\n"
                    "Smart Civic Reporting System")
            try:
                mode = mailer.send_email(email, "Your password reset code", body)
                if mode == "demo":
                    flash("Demo mode: email is not configured, so the code is printed in the VS Code terminal.", "info")
            except Exception:
                app.logger.exception("Could not send reset email")
                flash("We could not send the email right now. Please try again in a few minutes.", "danger")
                return redirect(url_for("forgot_password"))
        # Same answer whether or not the account exists, so emails cannot be checked this way.
        flash("If an account exists for that email, a 6-digit code has been sent. It is valid for 10 minutes.", "info")
        return redirect(url_for("reset_password", email=email))
    return render_template("forgot_password.html")


@app.route("/reset-password", methods=["GET", "POST"])
def reset_password():
    email = request.values.get("email", "").strip().lower()
    if request.method == "POST":
        code = request.form.get("code", "").strip()
        pw = request.form.get("password", "")
        confirm = request.form.get("confirm", "")
        db = dbm.get_db()
        user = db.execute("SELECT * FROM users WHERE email=? AND is_active=1", (email,)).fetchone()
        row = None
        if user:
            row = db.execute("SELECT * FROM password_resets WHERE user_id=? AND used=0 ORDER BY id DESC LIMIT 1",
                             (user["id"],)).fetchone()
        if not row or row["expires_at"] < time.time() or row["attempts"] >= RESET_MAX_TRIES:
            flash("This code is invalid or has expired. Please request a new one.", "danger")
            return render_template("reset_password.html", email=email)
        if not check_password_hash(row["code_hash"], code):
            db.execute("UPDATE password_resets SET attempts=attempts+1 WHERE id=?", (row["id"],))
            db.commit()
            left = RESET_MAX_TRIES - row["attempts"] - 1
            flash(f"Wrong code. {left} attempt(s) left." if left > 0 else "Wrong code. Request a new one.", "danger")
            return render_template("reset_password.html", email=email)
        if len(pw) < 6 or pw != confirm:
            flash("The two passwords must match and be at least 6 characters long.", "danger")
            return render_template("reset_password.html", email=email)
        db.execute("UPDATE users SET password_hash=? WHERE id=?", (generate_password_hash(pw), user["id"]))
        db.execute("UPDATE password_resets SET used=1 WHERE user_id=?", (user["id"],))
        db.commit()
        FAILED_LOGINS.pop(f"{email}|{request.remote_addr}", None)
        flash("Your password has been changed. You can log in now.", "success")
        return redirect(url_for("login"))
    return render_template("reset_password.html", email=email)


# ================================================================ profile
@app.route("/profile")
@login_required
def profile():
    db = dbm.get_db()
    role = g.user["role"]
    if role == "officer":
        row = db.execute("""SELECT COUNT(*) AS total,
                 SUM(CASE WHEN status IN ('Resolved','Rejected') THEN 0 ELSE 1 END) AS open_n,
                 SUM(CASE WHEN status='Resolved' THEN 1 ELSE 0 END) AS done
                 FROM complaints WHERE assigned_to=?""", (g.user["id"],)).fetchone()
        stats_label = "Complaints assigned to you"
    else:
        row = db.execute("""SELECT COUNT(*) AS total,
                 SUM(CASE WHEN status IN ('Resolved','Rejected') THEN 0 ELSE 1 END) AS open_n,
                 SUM(CASE WHEN status='Resolved' THEN 1 ELSE 0 END) AS done
                 FROM complaints WHERE user_id=?""", (g.user["id"],)).fetchone()
        stats_label = "Complaints you reported"
    initials = "".join(part[0] for part in g.user["name"].split()[:2]).upper() or "?"
    type_label = {"citizen": "Citizen", "officer": "Officer", "admin": "Administrator"}.get(role, role)
    return render_template("profile.html", stats=row, stats_label=stats_label, initials=initials,
                           type_label=type_label)


@app.route("/profile/details", methods=["POST"])
@login_required
def profile_details():
    name = request.form.get("name", "").strip()[:80]
    phone = re.sub(r"[^\d+]", "", request.form.get("phone", "")) or None
    if not name:
        flash("Your name cannot be empty.", "danger")
    elif phone and not re.fullmatch(r"\+?\d{10,15}", phone):
        flash("Enter a valid mobile number with 10 to 15 digits, for example +919800000001.", "danger")
    else:
        db = dbm.get_db()
        if phone and db.execute("SELECT id FROM users WHERE phone=? AND id<>?", (phone, g.user["id"])).fetchone():
            flash("That mobile number is already used by another account.", "danger")
            return redirect(url_for("profile"))
        db.execute("UPDATE users SET name=?, phone=? WHERE id=?", (name, phone, g.user["id"]))
        db.commit()
        flash("Your profile has been updated.", "success")
    return redirect(url_for("profile"))


@app.route("/profile/password", methods=["POST"])
@login_required
def profile_password():
    db = dbm.get_db()
    row = db.execute("SELECT password_hash FROM users WHERE id=?", (g.user["id"],)).fetchone()
    current = request.form.get("current", "")
    new = request.form.get("password", "")
    confirm = request.form.get("confirm", "")
    if not check_password_hash(row["password_hash"], current):
        flash("Your current password is not correct.", "danger")
    elif len(new) < 6 or new != confirm:
        flash("The new passwords must match and be at least 6 characters long.", "danger")
    else:
        db.execute("UPDATE users SET password_hash=? WHERE id=?", (generate_password_hash(new), g.user["id"]))
        db.commit()
        flash("Your password has been changed.", "success")
    return redirect(url_for("profile"))


@app.route("/logout", methods=["POST"])
def logout():
    lang = session.get("lang", "en")
    session.clear()
    session["lang"] = lang
    return redirect(url_for("index"))


# ================================================================ citizen side
@app.route("/dashboard")
@login_required
def dashboard():
    if g.user["role"] != "citizen":
        return redirect(url_for("admin_panel"))
    complaints = dbm.get_db().execute(
        "SELECT * FROM complaints WHERE user_id=? ORDER BY id DESC", (g.user["id"],)).fetchall()
    return render_template("dashboard.html", complaints=complaints)


@app.route("/complaint/new", methods=["GET", "POST"])
@login_required
def new_complaint():
    if g.user["role"] != "citizen":
        flash("Only citizens file complaints. Staff manage them from the dashboard.", "warning")
        return redirect(url_for("admin_panel"))
    if request.method == "POST":
        title = request.form.get("title", "").strip()[:120]
        desc = request.form.get("description", "").strip()[:2000]
        location = request.form.get("location", "").strip()[:200]
        category = request.form.get("category", "auto")
        district = request.form.get("district", "")
        district = district if district in config.DISTRICTS else None
        lat = to_float(request.form.get("latitude"), -90, 90)
        lng = to_float(request.form.get("longitude"), -180, 180)
        if lat is None or lng is None:
            lat = lng = None
        if not (title and desc and location):
            flash("Fill in the title, description and location.", "danger")
            return render_template("complaint_form.html", form=request.form)
        db = dbm.get_db()
        image = save_image(request.files.get("image"))
        cid, _ = services.create_complaint(
            db, AI, user_id=g.user["id"], title=title, description=desc, category=category,
            location=location, district=district, lat=lat, lng=lng, image=image, source="web")
        db.commit()
        return redirect(url_for("submitted", cid=cid))
    return render_template("complaint_form.html", form={})


@app.route("/api/ai/analyze", methods=["POST"])
@login_required
def api_analyze():
    data = request.get_json(silent=True) or {}
    title = str(data.get("title", ""))[:120].strip()
    desc = str(data.get("description", ""))[:2000].strip()
    location = str(data.get("location", ""))[:200].strip()
    if not (title or desc):
        return jsonify(empty=True)
    db = dbm.get_db()
    recent, repeats = services.user_context(db, AI, g.user["id"], title, desc)
    result = AI.analyze(title, desc, location, to_float(data.get("latitude"), -90, 90),
                        to_float(data.get("longitude"), -180, 180), services.candidate_rows(db),
                        recent_count=recent, repeats_own=repeats)
    return jsonify(result)


@app.route("/complaint/<int:cid>/submitted")
@login_required
def submitted(cid):
    c = get_complaint(cid)
    if not c or c["user_id"] != g.user["id"]:
        flash("Complaint not found.", "danger")
        return redirect(url_for("dashboard"))
    return render_template("submitted.html", c=c)


@app.route("/complaint/<int:cid>")
@login_required
def view_complaint(cid):
    db = dbm.get_db()
    c = get_complaint(cid)
    if not c:
        abort(404)
    staff = g.user["role"] in ("officer", "admin")
    if staff and not staff_can_see(c):
        abort(403, "This complaint belongs to another department.")
    if not staff and c["user_id"] != g.user["id"]:
        flash("You can only view your own complaints.", "danger")
        return redirect(url_for("dashboard"))
    log = db.execute("SELECT * FROM status_log WHERE complaint_id=? ORDER BY id", (cid,)).fetchall()
    extra = {}
    if staff:
        extra["duplicates"] = AI.duplicates(c["title"], c["description"], c["location"], c["latitude"],
                                            c["longitude"], c["category"], services.candidate_rows(db),
                                            exclude_id=cid)
        extra["merged"] = db.execute(
            "SELECT id, title FROM complaints WHERE duplicate_of=? AND status='Rejected'", (cid,)).fetchall()
        extra["officers"] = db.execute(
            "SELECT id, name, department FROM users WHERE role='officer' AND is_active=1 ORDER BY name").fetchall()
    comments = db.execute(
        "SELECT cc.*, u.name, u.role FROM complaint_comments cc JOIN users u ON u.id = cc.user_id "
        "WHERE cc.complaint_id=? ORDER BY cc.id", (cid,)).fetchall()
    return render_template("complaint_detail.html", c=c, log=log, staff=staff, comments=comments, **extra)


@app.route("/complaint/<int:cid>/comment", methods=["POST"])
@login_required
def add_comment(cid):
    """Messages between the citizen and the assigned officer on one complaint."""
    db = dbm.get_db()
    c = get_complaint(cid)
    if not c:
        abort(404)
    staff = g.user["role"] in ("officer", "admin")
    if (staff and not staff_can_see(c)) or (not staff and c["user_id"] != g.user["id"]):
        abort(403)
    body = request.form.get("body", "").strip()[:500]
    if not body:
        flash("Write a message first.", "warning")
        return redirect(url_for("view_complaint", cid=cid))
    db.execute("INSERT INTO complaint_comments (complaint_id, user_id, body, created_at) VALUES (?,?,?,?)",
               (cid, g.user["id"], body, services.now_str()))
    recipients = [c["user_id"]] if staff else ([c["assigned_to"]] if c["assigned_to"] else [])
    for uid in recipients:
        if uid != g.user["id"]:
            who = "the officer" if staff else "the citizen"
            services.notify_user(db, uid, cid, f"{services.code(cid)}: new message from {who}.", sms=False)
    db.commit()
    flash("Message sent.", "success")
    return redirect(url_for("view_complaint", cid=cid))


@app.route("/near-me")
def near_me():
    return render_template("near_me.html")


@app.route("/api/nearby")
def api_nearby():
    """Open complaints close to a point. Returns no names, only what is needed to find the complaint."""
    try:
        lat = float(request.args.get("lat", ""))
        lng = float(request.args.get("lng", ""))
        radius = min(max(float(request.args.get("radius", "1000")), 50), 5000)
    except ValueError:
        return jsonify(error="Send lat, lng and optionally radius (metres)."), 400
    rows = dbm.get_db().execute(
        """SELECT id, title, category, status, priority, location, latitude, longitude FROM complaints
           WHERE status NOT IN ('Resolved', 'Rejected') AND latitude IS NOT NULL AND longitude IS NOT NULL""").fetchall()
    items = []
    for r in rows:
        dist = haversine_m(lat, lng, r["latitude"], r["longitude"])
        if dist <= radius:
            items.append({"code": services.code(r["id"]), "title": r["title"], "category": r["category"],
                          "status": r["status"], "priority": r["priority"], "location": r["location"],
                          "distance_m": round(dist), "url": url_for("track", id=services.code(r["id"]))})
    items.sort(key=lambda x: x["distance_m"])
    return jsonify(items=items[:30])


@app.route("/profile/complaints.csv")
@login_required
def profile_export():
    rows = dbm.get_db().execute("SELECT * FROM complaints WHERE user_id=? ORDER BY id", (g.user["id"],)).fetchall()
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["Complaint ID", "Title", "Category", "Department", "Priority", "Status", "District",
                "Location", "Submitted", "Updated", "Resolved", "Citizens affected", "Rating"])
    for c in rows:
        w.writerow([services.code(c["id"]), c["title"], c["category"], c["department"], c["priority"], c["status"],
                    c["district"], c["location"], c["created_at"], c["updated_at"], c["resolved_at"],
                    c["support_count"] + 1, c["feedback_rating"]])
    return Response("\\ufeff" + out.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=my_complaints.csv"})


@app.route("/sw.js")
def service_worker():
    path = os.path.join(app.static_folder, "js", "sw.js")
    with open(path, encoding="utf-8") as fh:
        return Response(fh.read(), mimetype="application/javascript")




@app.route("/complaint/<int:cid>/feedback", methods=["POST"])
@login_required
def feedback(cid):
    c = get_complaint(cid)
    if not c or c["user_id"] != g.user["id"]:
        flash("Complaint not found.", "danger")
        return redirect(url_for("dashboard"))
    if c["status"] != "Resolved" or c["feedback_rating"]:
        flash("Feedback can be given once, after the complaint is resolved.", "warning")
        return redirect(url_for("view_complaint", cid=cid))
    rating = request.form.get("rating", "")
    if not rating.isdigit() or not 1 <= int(rating) <= 5:
        flash("Please choose a rating from 1 to 5.", "danger")
        return redirect(url_for("view_complaint", cid=cid))
    db = dbm.get_db()
    db.execute("UPDATE complaints SET feedback_rating=?, feedback_text=? WHERE id=?",
               (int(rating), request.form.get("feedback_text", "").strip()[:500], cid))
    db.commit()
    flash("Thank you for your feedback!", "success")
    return redirect(url_for("view_complaint", cid=cid))


@app.route("/complaint/<int:cid>/support", methods=["POST"])
@login_required
def support(cid):
    """'I am affected too': adds weight to an existing complaint instead of filing a duplicate."""
    db = dbm.get_db()
    c = get_complaint(cid)
    if not c or c["status"] in ("Resolved", "Rejected"):
        flash("That complaint is no longer open.", "warning")
        return redirect(url_for("dashboard"))
    if g.user["role"] != "citizen" or c["user_id"] == g.user["id"]:
        flash("You cannot support your own complaint.", "warning")
        return redirect(url_for("track", id=cid))
    try:
        db.execute("INSERT INTO supporters (complaint_id, user_id, created_at) VALUES (?,?,?)",
                   (cid, g.user["id"], services.now_str()))
    except dbm.IntegrityError:
        flash("You already supported this complaint.", "info")
        return redirect(url_for("track", id=cid))
    count = c["support_count"] + 1
    db.execute("UPDATE complaints SET support_count=? WHERE id=?", (count, cid))
    new_pri = AI.priority(f"{c['title']}. {c['description']}", count)["priority"]
    if PRIORITY_RANK[new_pri] > PRIORITY_RANK[c["priority"]]:
        db.execute("UPDATE complaints SET priority=? WHERE id=?", (new_pri, cid))
        services.log_status(db, cid, c["status"], f"Priority raised to {new_pri}: {count} citizens affected.")
    services.notify_user(db, c["user_id"], cid, f"{services.code(cid)}: another citizen reported the same problem ({count} affected).", sms=False)
    db.commit()
    flash("Thanks! Your support was added to this complaint and you will receive its updates.", "success")
    return redirect(url_for("track", id=cid))


@app.route("/notifications")
@login_required
def notifications():
    items = dbm.get_db().execute(
        "SELECT * FROM notifications WHERE user_id=? ORDER BY id DESC LIMIT 50", (g.user["id"],)).fetchall()
    return render_template("notifications.html", items=items)


@app.route("/notifications/read", methods=["POST"])
@login_required
def notifications_read():
    db = dbm.get_db()
    db.execute("UPDATE notifications SET is_read=1 WHERE user_id=?", (g.user["id"],))
    db.commit()
    return redirect(url_for("notifications"))


@app.route("/api/notifications/count")
@login_required
def api_notification_count():
    n = dbm.get_db().execute("SELECT COUNT(*) FROM notifications WHERE user_id=? AND is_read=0",
                             (g.user["id"],)).fetchone()[0]
    return jsonify(unread=n)


# ============================================================ officer / admin
def filtered_query(args):
    """Build the WHERE clause for the staff complaint list from the URL filters."""
    sql = "FROM complaints c JOIN users u ON u.id = c.user_id WHERE 1=1"
    params = []
    scope = services.scope_for(g.user)
    sql += " " + scope[0]
    params += scope[1]
    for field, column, allowed in (("status", "c.status", config.STATUSES),
                                   ("category", "c.category", config.CATEGORIES),
                                   ("department", "c.department", config.DEPARTMENTS),
                                   ("priority", "c.priority", config.PRIORITIES),
                                   ("district", "c.district", config.DISTRICTS)):
        if args.get(field) in allowed:
            sql += f" AND {column}=?"
            params.append(args[field])
    q = args.get("q", "").strip()
    if q:
        digits = re.sub(r"\D", "", q.upper().replace("CMP-", ""))
        if q.upper().startswith("CMP-") or q.isdigit():
            sql += " AND c.id=?"
            params.append(int(digits or 0))
        else:
            sql += " AND (c.title LIKE ? OR c.description LIKE ? OR c.location LIKE ?)"
            params += [f"%{q}%"] * 3
    if args.get("flagged") == "1":
        sql += " AND c.suspicion_score >= ? AND c.status NOT IN ('Rejected','Resolved')"
        params.append(config.SUSPICIOUS_AT)
    if args.get("source") in ("web", "sms"):
        sql += " AND c.source=?"
        params.append(args["source"])
    return sql, params


ORDER = (" ORDER BY CASE WHEN c.status IN ('Resolved','Rejected') THEN 1 ELSE 0 END,"
         " CASE c.priority WHEN 'High' THEN 1 WHEN 'Medium' THEN 2 ELSE 3 END, c.id DESC")


@app.route("/admin")
@login_required
@staff_required
def admin_panel():
    db = dbm.get_db()
    base, params = filtered_query(request.args)
    total = db.execute(f"SELECT COUNT(*) {base}", params).fetchone()[0]
    pages = max(1, -(-total // config.PAGE_SIZE))
    page = min(max(request.args.get("page", 1, type=int), 1), pages)
    rows = db.execute(f"SELECT c.*, u.name AS reporter {base}{ORDER} LIMIT ? OFFSET ?",
                      params + [config.PAGE_SIZE, (page - 1) * config.PAGE_SIZE]).fetchall()
    summary = services.analytics(db, services.scope_for(g.user))
    args = {k: v for k, v in request.args.items() if k != "page" and v}
    return render_template("admin.html", complaints=rows, summary=summary, page=page, pages=pages,
                           total=total, args=args)


@app.route("/admin/analytics")
@login_required
@staff_required
def admin_analytics():
    data = services.analytics(dbm.get_db(), services.scope_for(g.user))
    return render_template("admin_analytics.html", data=data)


@app.route("/admin/export.csv")
@login_required
@staff_required
def export_csv():
    base, params = filtered_query(request.args)
    rows = dbm.get_db().execute(f"SELECT c.*, u.name AS reporter {base}{ORDER}", params).fetchall()
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["Complaint ID", "Title", "Category", "AI category", "AI confidence", "Department",
                "Priority", "Status", "District", "Location", "Latitude", "Longitude", "Source",
                "Language", "Citizens affected", "Flagged", "Duplicate of", "Reporter", "Created",
                "Updated", "Resolved", "Rating"])
    for r in rows:
        w.writerow([services.code(r["id"]), r["title"], r["category"], r["ai_category"] or "",
                    r["ai_confidence"] or "", r["department"], r["priority"], r["status"],
                    r["district"] or "", r["location"], r["latitude"] or "", r["longitude"] or "",
                    r["source"], r["language"], r["support_count"] + 1,
                    "yes" if r["suspicion_score"] >= config.SUSPICIOUS_AT else "no",
                    services.code(r["duplicate_of"]) if r["duplicate_of"] else "", r["reporter"],
                    r["created_at"], r["updated_at"], r["resolved_at"] or "", r["feedback_rating"] or ""])
    return Response("﻿" + out.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=complaints.csv"})


@app.route("/complaint/<int:cid>/update", methods=["POST"])
@login_required
@staff_required
def update_complaint(cid):
    db = dbm.get_db()
    c = get_complaint(cid)
    if not c:
        abort(404)
    if not staff_can_see(c):
        abort(403, "This complaint belongs to another department.")
    status = request.form.get("status", c["status"])
    department = request.form.get("department", c["department"])
    priority = request.form.get("priority", c["priority"])
    category = request.form.get("category", c["category"])
    remark = request.form.get("admin_remark", "").strip()[:500]
    officer = request.form.get("assigned_to", "")
    if (status not in config.STATUSES or department not in config.DEPARTMENTS
            or priority not in config.PRIORITIES or category not in config.CATEGORIES):
        flash("Invalid value submitted.", "danger")
        return redirect(url_for("view_complaint", cid=cid))
    if department != c["department"] and not officer:
        assigned = services.pick_officer(db, department)
    elif officer.isdigit() and db.execute(
            "SELECT 1 FROM users WHERE id=? AND role='officer' AND is_active=1 AND department=?",
            (int(officer), department)).fetchone():
        assigned = int(officer)
    else:
        assigned = None if officer == "" else c["assigned_to"]
    resolved_at = c["resolved_at"]
    if status == "Resolved" and c["status"] != "Resolved":
        resolved_at = services.now_str()
    elif status != "Resolved":
        resolved_at = None
    db.execute(
        """UPDATE complaints SET status=?, department=?, priority=?, category=?, assigned_to=?,
           admin_remark=?, category_confirmed=1, resolved_at=?, updated_at=? WHERE id=?""",
        (status, department, priority, category, assigned, remark, resolved_at, services.now_str(), cid))
    notes = []
    if category != c["category"]:
        notes.append(f"Category changed to {category}")
    if department != c["department"]:
        notes.append(f"Transferred to {department}")
    if priority != c["priority"]:
        notes.append(f"Priority set to {priority}")
    if remark and remark != (c["admin_remark"] or ""):
        notes.append(remark)
    if status != c["status"] or notes:
        services.log_status(db, cid, status, ". ".join(notes))
    if status != c["status"] or (remark and remark != (c["admin_remark"] or "")):
        message = f"{services.code(cid)}: status is now {status}."
        if remark:
            message += f" Officer remark: {remark}"
        services.notify_followers(db, cid, message, exclude={g.user["id"]})
    if assigned and assigned != c["assigned_to"]:
        services.notify_user(db, assigned, cid, f"{services.code(cid)} assigned to you: {c['title']}", sms=False)
    db.commit()
    if category != c["category"] or not c["category_confirmed"]:
        retrain()
    flash("Complaint updated.", "success")
    return redirect(url_for("view_complaint", cid=cid))


@app.route("/complaint/<int:cid>/merge", methods=["POST"])
@login_required
@staff_required
def merge_complaint(cid):
    """Mark a complaint as a duplicate of another; its owner follows the original instead."""
    db = dbm.get_db()
    c = get_complaint(cid)
    target = get_complaint(request.form.get("target_id", 0, type=int))
    if not c or not target or target["id"] == cid or not staff_can_see(c):
        flash("Choose a valid complaint to merge into.", "danger")
        return redirect(url_for("view_complaint", cid=cid))
    note = f"Merged: duplicate of {services.code(target['id'])}."
    db.execute("UPDATE complaints SET duplicate_of=?, status='Rejected', admin_remark=?, updated_at=? WHERE id=?",
               (target["id"], note, services.now_str(), cid))
    services.log_status(db, cid, "Rejected", note)
    if c["user_id"] != target["user_id"]:
        cur = db.execute("INSERT OR IGNORE INTO supporters (complaint_id, user_id, created_at) VALUES (?,?,?)",
                         (target["id"], c["user_id"], services.now_str()))
        if cur.rowcount:
            db.execute("UPDATE complaints SET support_count = support_count + 1 WHERE id=?", (target["id"],))
    services.notify_user(db, c["user_id"], cid,
                         f"{services.code(cid)} was merged with {services.code(target['id'])} (same problem). "
                         f"You will receive updates on {services.code(target['id'])}.")
    db.commit()
    flash(f"Merged into {services.code(target['id'])}.", "success")
    return redirect(url_for("view_complaint", cid=target["id"]))


# ------------------------------------------------------------- admin: users, AI
@app.route("/admin/users")
@login_required
@admin_required
def admin_users():
    users = dbm.get_db().execute(
        """SELECT u.*, (SELECT COUNT(*) FROM complaints c WHERE c.user_id=u.id) AS filed,
                  (SELECT COUNT(*) FROM complaints c WHERE c.assigned_to=u.id) AS assigned
           FROM users u WHERE u.email NOT LIKE '%@sms.civic.local' ORDER BY u.role, u.name""").fetchall()
    return render_template("admin_users.html", users=users)


@app.route("/admin/users/new", methods=["POST"])
@login_required
@admin_required
def admin_user_new():
    name = request.form.get("name", "").strip()
    email = request.form.get("email", "").strip().lower()
    role = request.form.get("role", "officer")
    department = request.form.get("department", "")
    password = request.form.get("password", "")
    if (not name or not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email) or len(password) < 6
            or role not in config.ROLES or (role == "officer" and department not in config.DEPARTMENTS)):
        flash("Enter a name, valid email, password (6+ characters), role and department for officers.", "danger")
        return redirect(url_for("admin_users"))
    try:
        dbm.get_db().execute(
            "INSERT INTO users (name, email, password_hash, role, department, created_at) VALUES (?,?,?,?,?,?)",
            (name, email, generate_password_hash(password), role,
             department if role == "officer" else None, services.now_str()))
        dbm.get_db().commit()
        flash(f"{role.title()} account created for {name}.", "success")
    except dbm.IntegrityError:
        flash("Email already registered.", "danger")
    return redirect(url_for("admin_users"))


@app.route("/admin/users/<int:uid>/update", methods=["POST"])
@login_required
@admin_required
def admin_user_update(uid):
    db = dbm.get_db()
    target = db.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
    if not target:
        abort(404)
    role = request.form.get("role", target["role"])
    department = request.form.get("department", "")
    active = 1 if request.form.get("is_active") == "1" else 0
    if role not in config.ROLES or (role == "officer" and department not in config.DEPARTMENTS):
        flash("Officers need a department.", "danger")
        return redirect(url_for("admin_users"))
    if uid == g.user["id"] and (role != "admin" or not active):
        flash("You cannot remove your own administrator access.", "danger")
        return redirect(url_for("admin_users"))
    db.execute("UPDATE users SET role=?, department=?, is_active=? WHERE id=?",
               (role, department if role == "officer" else None, active, uid))
    db.commit()
    flash("User updated.", "success")
    return redirect(url_for("admin_users"))


@app.route("/admin/ai")
@login_required
@admin_required
def admin_ai():
    return render_template("admin_ai.html", info=AI.info(), report=evaluate(AI))


@app.route("/admin/ai/retrain", methods=["POST"])
@login_required
@admin_required
def admin_ai_retrain():
    retrain()
    flash(f"AI retrained with {AI.seed_count} built-in examples and {AI.extra_count} staff-reviewed complaints.", "success")
    return redirect(url_for("admin_ai"))


if __name__ == "__main__":
    host = os.environ.get("HOST", "127.0.0.1")  # set HOST=0.0.0.0 to share on your Wi-Fi
    print(f"Smart Civic Reporting System running at http://{host}:5000")
    print(f"Admin login: {config.DEFAULT_ADMIN_EMAIL} / (see ADMIN_PASSWORD, default 'admin123' - change it!)")
    app.run(host=host, port=5000, debug=os.environ.get("FLASK_DEBUG") == "1")
