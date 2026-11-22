"""Automated tests. Run from the project folder:   python -m unittest discover -s tests -v

Uses a temporary database and upload folder, so your real data is never touched.
"""
import io
import json
import os
import re
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
TMP = tempfile.mkdtemp(prefix="civic_test_")
os.environ["CIVIC_DB"] = os.path.join(TMP, "test.db")

import config  # noqa: E402

config.UPLOAD_DIR = os.path.join(TMP, "uploads")
os.makedirs(config.UPLOAD_DIR, exist_ok=True)

import app as appmod  # noqa: E402
import database as dbm  # noqa: E402
import services  # noqa: E402
from ai import CivicAI  # noqa: E402
from ai.evaluate import evaluate  # noqa: E402

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
POTHOLE = "Big pothole on the main road near the bus stand, bikes are falling and accidents happen"


def reset_db():
    conn = dbm.connect()
    dbm.wipe(conn)
    conn.close()
    dbm.init_db()
    appmod.retrain()


def db():
    return dbm.connect()


def new_client():
    c = appmod.app.test_client()
    with c.session_transaction() as s:
        s["_csrf"] = "test-token"
    return c


def post(client, url, data=None, **kw):
    # Login/logout rotate the session, so always make sure our known token is in it.
    with client.session_transaction() as s:
        s["_csrf"] = "test-token"
    data = dict(data or {})
    data["csrf_token"] = "test-token"
    return client.post(url, data=data, **kw)


def register_and_login(client, name, email, password="secret1", phone=""):
    post(client, "/register", {"name": name, "email": email, "password": password, "phone": phone})
    return post(client, "/login", {"email": email, "password": password})


def staff_login(client, email=config.DEFAULT_ADMIN_EMAIL, password=config.DEFAULT_ADMIN_PASSWORD):
    return post(client, "/login", {"email": email, "password": password})


def file_complaint(client, title="Pothole on main road", desc=POTHOLE, location="Hanagal Road, Haveri",
                   lat="14.7951", lng="75.4043", category="auto", **extra):
    data = {"title": title, "description": desc, "location": location, "latitude": lat,
            "longitude": lng, "category": category, **extra}
    return post(client, "/complaint/new", data, content_type="multipart/form-data")


def make_officer(department, email="officer@civic.local"):
    admin = new_client()
    staff_login(admin)
    post(admin, "/admin/users/new", {"name": "Officer One", "email": email, "password": "officer1",
                                     "role": "officer", "department": department})


class AITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ai = CivicAI()

    def test_category_accuracy_on_unseen_sentences(self):
        result = evaluate(self.ai)
        self.assertGreaterEqual(result["accuracy"], 0.85, result["wrong"])

    def test_kannada_and_transliterated_text(self):
        self.assertEqual(self.ai.classify("ಬೀದಿ ದೀಪ ಉರಿಯುತ್ತಿಲ್ಲ ರಾತ್ರಿ ಕತ್ತಲೆ")["category"], "Streetlight")
        self.assertEqual(self.ai.classify("kasa tegeyuttilla kasa rashi bidde")["category"], "Garbage")

    def test_priority_rules(self):
        self.assertEqual(self.ai.priority("Open manhole near the school gate")["priority"], "High")
        self.assertEqual(self.ai.priority("Request to paint the park wall")["priority"], "Low")
        self.assertEqual(self.ai.priority("Request to paint the park wall", support_count=3)["priority"], "Medium")

    def test_unknown_text_is_other_and_low(self):
        r = self.ai.classify("I enjoy pizza and cricket matches")
        self.assertEqual(r["category"], "Other")
        self.assertTrue(r["uncertain"])
        self.assertEqual(self.ai.priority("I enjoy pizza and cricket matches")["priority"], "Low")

    def test_duplicate_detection(self):
        cands = [
            dict(id=1, title="Big pothole near bus stand", description="Deep pothole, bikes skid", location="Haveri bus stand",
                 latitude=14.7951, longitude=75.4043, category="Road Damage", status="Pending"),
            dict(id=2, title="Garbage not collected", description="bins overflowing", location="Haveri bus stand",
                 latitude=14.7952, longitude=75.4044, category="Garbage", status="Pending"),
            dict(id=3, title="Pothole on main road", description="large pothole", location="Hubballi Station Road",
                 latitude=15.3647, longitude=75.124, category="Road Damage", status="Pending"),
        ]
        same = self.ai.duplicates("Road hole near bus stand", "A big hole on the road, two wheelers are falling",
                                  "Haveri bus stand", 14.79515, 75.40435, "Road Damage", cands)
        self.assertEqual([d["id"] for d in same], [1])
        self.assertEqual(same[0]["level"], "likely")
        far = self.ai.duplicates("Pothole", "Big pothole bikes skid", "Somewhere in Mysuru", 12.30, 76.65,
                                 "Road Damage", cands)
        self.assertEqual(far, [])

    def test_suspicion_flags(self):
        bad = self.ai.suspicion("x", "asdfgh qwrtp zzzzzzzz")
        self.assertTrue(bad["suspicious"])
        good = self.ai.suspicion("Pothole", "Large pothole on the road near the bus stand")
        self.assertFalse(good["suspicious"])
        self.assertTrue(self.ai.suspicion("Pothole", "Large pothole on the road near the bus stand", repeats_own=True)["suspicious"])


class CitizenFlowTests(unittest.TestCase):
    def setUp(self):
        reset_db()
        self.client = new_client()

    def test_register_login_and_file_complaint(self):
        r = register_and_login(self.client, "Asha", "asha@x.com")
        self.assertEqual(r.status_code, 302)
        r = file_complaint(self.client)
        self.assertEqual(r.status_code, 302)
        self.assertTrue(r.headers["Location"].endswith("/complaint/101/submitted"))
        row = db().execute("SELECT * FROM complaints WHERE id=101").fetchone()
        self.assertEqual(row["category"], "Road Damage")
        self.assertEqual(row["ai_category"], "Road Damage")
        self.assertEqual(row["priority"], "High")
        self.assertEqual(row["department"], "Roads & Infrastructure")
        self.assertEqual(row["status"], "Pending")
        logs = db().execute("SELECT COUNT(*) FROM status_log WHERE complaint_id=101").fetchone()[0]
        self.assertEqual(logs, 2)
        page = self.client.get("/complaint/101/submitted").get_data(as_text=True)
        self.assertIn("CMP-101", page)

    def test_manual_category_is_respected_and_ai_value_kept(self):
        register_and_login(self.client, "Asha", "asha@x.com")
        file_complaint(self.client, category="Other")
        row = db().execute("SELECT category, ai_category FROM complaints").fetchone()
        self.assertEqual(row["category"], "Other")
        self.assertEqual(row["ai_category"], "Road Damage")

    def test_public_tracking_hides_reporter(self):
        register_and_login(self.client, "Asha Kumar", "asha@x.com")
        file_complaint(self.client)
        anon = new_client()
        page = anon.get("/track?id=cmp-101").get_data(as_text=True)
        self.assertIn("CMP-101", page)
        self.assertNotIn("Asha Kumar", page)
        self.assertIn("No complaint found", anon.get("/track?id=999", follow_redirects=True).get_data(as_text=True))

    def test_validation_and_csrf(self):
        register_and_login(self.client, "Asha", "asha@x.com")
        r = file_complaint(self.client, title="", desc="")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(db().execute("SELECT COUNT(*) FROM complaints").fetchone()[0], 0)
        with self.client.session_transaction() as s:
            s["_csrf"] = "test-token"
        r = self.client.post("/complaint/new", data={"title": "x"})
        self.assertEqual(r.status_code, 400)

    def test_image_upload_checks_file_header(self):
        register_and_login(self.client, "Asha", "asha@x.com")
        post(self.client, "/complaint/new", {"title": "Pothole", "description": POTHOLE, "location": "Road",
                                             "image": (io.BytesIO(PNG), "photo.png")}, content_type="multipart/form-data")
        post(self.client, "/complaint/new", {"title": "Pothole2", "description": POTHOLE + " again", "location": "Road2",
                                             "image": (io.BytesIO(b"<?php echo 1; ?>"), "evil.png")}, content_type="multipart/form-data")
        rows = db().execute("SELECT image FROM complaints ORDER BY id").fetchall()
        self.assertTrue(rows[0]["image"].endswith(".png"))
        self.assertIsNone(rows[1]["image"])

    def test_citizen_cannot_open_staff_pages_or_others_complaints(self):
        register_and_login(self.client, "Asha", "asha@x.com")
        file_complaint(self.client)
        self.assertEqual(self.client.get("/admin").status_code, 302)
        other = new_client()
        register_and_login(other, "Ravi", "ravi@x.com")
        self.assertEqual(other.get("/complaint/101").status_code, 302)
        self.assertEqual(other.get("/complaint/101/submitted").status_code, 302)

    def test_login_rate_limit(self):
        for _ in range(5):
            post(self.client, "/login", {"email": "nobody@x.com", "password": "wrongpass"})
        page = post(self.client, "/login", {"email": "nobody@x.com", "password": "wrongpass"}).get_data(as_text=True)
        self.assertIn("Too many failed attempts", page)
        appmod.FAILED_LOGINS.clear()

    def test_kannada_interface(self):
        self.client.get("/set-language/kn")
        page = self.client.get("/").get_data(as_text=True)
        self.assertIn("ಮುಖಪುಟ", page)
        self.assertIn('lang="kn"', page)


class DuplicateAndSupportTests(unittest.TestCase):
    def setUp(self):
        reset_db()
        self.a, self.b = new_client(), new_client()
        register_and_login(self.a, "Asha", "asha@x.com")
        register_and_login(self.b, "Ravi", "ravi@x.com", phone="+919800000001")
        file_complaint(self.a)

    def test_second_report_is_linked_as_duplicate(self):
        file_complaint(self.b, title="Hole in road near bus stand", lat="14.79512", lng="75.40433",
                       desc="A big hole on the road near the bus stand, two wheelers are falling")
        row = db().execute("SELECT duplicate_of FROM complaints WHERE id=102").fetchone()
        self.assertEqual(row["duplicate_of"], 101)

    def test_analyze_api_returns_duplicates(self):
        with self.b.session_transaction() as s:
            s["_csrf"] = "test-token"
        r = self.b.post("/api/ai/analyze", headers={"X-CSRFToken": "test-token"}, json={
            "title": "Pothole", "description": POTHOLE, "location": "Hanagal Road, Haveri",
            "latitude": "14.7951", "longitude": "75.4043"})
        data = r.get_json()
        self.assertEqual(data["category"]["category"], "Road Damage")
        self.assertEqual(data["duplicates"][0]["id"], 101)

    def test_support_adds_weight_notifies_and_cannot_repeat(self):
        r = post(self.b, "/complaint/101/support")
        self.assertEqual(r.status_code, 302)
        self.assertEqual(db().execute("SELECT support_count FROM complaints WHERE id=101").fetchone()[0], 1)
        n = db().execute("SELECT COUNT(*) FROM notifications WHERE user_id=2 AND complaint_id=101").fetchone()[0]
        self.assertGreaterEqual(n, 1)
        post(self.b, "/complaint/101/support")
        self.assertEqual(db().execute("SELECT support_count FROM complaints WHERE id=101").fetchone()[0], 1)
        post(self.a, "/complaint/101/support")  # owner cannot support own complaint
        self.assertEqual(db().execute("SELECT support_count FROM complaints WHERE id=101").fetchone()[0], 1)

    def test_hotspot_appears_after_three_nearby_complaints(self):
        file_complaint(self.b, title="Another pothole", desc="Pothole in the road, vehicles damaged", lat="14.7953", lng="75.4046")
        file_complaint(self.a, title="Third pothole", desc="Road has a deep pothole near the circle", lat="14.7949", lng="75.4041")
        data = self.a.get("/api/map-data").get_json()
        self.assertEqual(len(data["complaints"]), 3)
        self.assertEqual(len(data["hotspots"]), 1)
        self.assertEqual(data["hotspots"][0]["count"], 3)


class StaffTests(unittest.TestCase):
    def setUp(self):
        reset_db()
        self.citizen = new_client()
        register_and_login(self.citizen, "Asha", "asha@x.com", phone="+919800000002")
        file_complaint(self.citizen)
        self.admin = new_client()
        staff_login(self.admin)

    def test_admin_dashboard_analytics_and_export(self):
        for url in ("/admin", "/admin?status=Pending&priority=High&q=CMP-101", "/admin/analytics",
                    "/admin/users", "/admin/ai", "/complaint/101"):
            self.assertEqual(self.admin.get(url).status_code, 200, url)
        csv_text = self.admin.get("/admin/export.csv").get_data(as_text=True)
        self.assertIn("Complaint ID", csv_text)
        self.assertIn("CMP-101", csv_text)

    def test_status_update_notifies_citizen_and_sms(self):
        r = post(self.admin, "/complaint/101/update", {"status": "Resolved", "priority": "High", "category": "Road Damage",
                                                      "department": "Roads & Infrastructure", "admin_remark": "Pothole filled"})
        self.assertEqual(r.status_code, 302)
        row = db().execute("SELECT status, resolved_at, category_confirmed FROM complaints WHERE id=101").fetchone()
        self.assertEqual(row["status"], "Resolved")
        self.assertIsNotNone(row["resolved_at"])
        self.assertEqual(row["category_confirmed"], 1)
        note = db().execute("SELECT message FROM notifications WHERE user_id=2 ORDER BY id DESC").fetchone()
        self.assertIn("Resolved", note["message"])
        self.assertIn("Pothole filled", note["message"])
        sms = db().execute("SELECT body FROM sms_log WHERE direction='out' AND phone='+919800000002'").fetchone()
        self.assertIsNotNone(sms)
        self.assertEqual(self.citizen.get("/api/notifications/count").get_json()["unread"], 1)

    def test_feedback_only_after_resolved_and_only_once(self):
        post(self.citizen, "/complaint/101/feedback", {"rating": "5"})
        self.assertIsNone(db().execute("SELECT feedback_rating FROM complaints WHERE id=101").fetchone()[0])
        post(self.admin, "/complaint/101/update", {"status": "Resolved", "priority": "High", "category": "Road Damage",
                                                  "department": "Roads & Infrastructure"})
        post(self.citizen, "/complaint/101/feedback", {"rating": "4", "feedback_text": "Quick"})
        post(self.citizen, "/complaint/101/feedback", {"rating": "1"})
        self.assertEqual(db().execute("SELECT feedback_rating FROM complaints WHERE id=101").fetchone()[0], 4)

    def test_officer_sees_only_own_department_and_is_auto_assigned(self):
        make_officer("Roads & Infrastructure", "roads@civic.local")
        make_officer("Sanitation & Waste Management", "waste@civic.local")
        file_complaint(self.citizen, title="Pothole 2", desc=POTHOLE + " again", location="Elsewhere", lat="", lng="")
        file_complaint(self.citizen, title="Garbage", desc="Garbage has not been collected for a week and bins are overflowing",
                       location="Market", lat="", lng="")
        roads_officer = db().execute("SELECT id FROM users WHERE email='roads@civic.local'").fetchone()[0]
        self.assertEqual(db().execute("SELECT assigned_to FROM complaints WHERE id=102").fetchone()[0], roads_officer)
        officer = new_client()
        staff_login(officer, "roads@civic.local", "officer1")
        page = officer.get("/admin").get_data(as_text=True)
        self.assertIn("CMP-101", page)
        self.assertNotIn("CMP-103", page)
        self.assertEqual(officer.get("/complaint/103").status_code, 403)
        self.assertEqual(officer.get("/admin/users").status_code, 302)
        self.assertEqual(officer.get("/admin/ai").status_code, 302)

    def test_merge_duplicate_moves_reporter_to_original(self):
        other = new_client()
        register_and_login(other, "Ravi", "ravi@x.com")
        file_complaint(other, title="Hole near bus stand", desc="A big hole on the road near the bus stand", lat="14.79512", lng="75.40433")
        r = post(self.admin, "/complaint/102/merge", {"target_id": "101"})
        self.assertEqual(r.status_code, 302)
        merged = db().execute("SELECT status, duplicate_of FROM complaints WHERE id=102").fetchone()
        self.assertEqual((merged["status"], merged["duplicate_of"]), ("Rejected", 101))
        self.assertEqual(db().execute("SELECT support_count FROM complaints WHERE id=101").fetchone()[0], 1)
        post(self.admin, "/complaint/101/update", {"status": "In Progress", "priority": "High", "category": "Road Damage",
                                                  "department": "Roads & Infrastructure"})
        ravi_notes = db().execute("SELECT message FROM notifications WHERE user_id=3").fetchall()
        self.assertTrue(any("In Progress" in n["message"] for n in ravi_notes))

    def test_category_correction_teaches_the_ai(self):
        post(self.admin, "/complaint/101/update", {"status": "Verified", "priority": "High", "category": "Public Infrastructure",
                                                  "department": "Roads & Infrastructure"})
        self.assertEqual(appmod.AI.extra_count, 1)

    def test_user_management(self):
        make_officer("Water Supply", "water@civic.local")
        uid = db().execute("SELECT id FROM users WHERE email='water@civic.local'").fetchone()[0]
        post(self.admin, f"/admin/users/{uid}/update", {"role": "officer", "department": "Water Supply"})  # inactive
        self.assertEqual(db().execute("SELECT is_active FROM users WHERE id=?", (uid,)).fetchone()[0], 0)
        blocked = new_client()
        r = staff_login(blocked, "water@civic.local", "officer1")
        self.assertEqual(r.status_code, 200)  # stays on the login page
        post(self.admin, "/admin/users/1/update", {"role": "citizen", "is_active": "1"})
        self.assertEqual(db().execute("SELECT role FROM users WHERE id=1").fetchone()[0], "admin")


class SmsTests(unittest.TestCase):
    def setUp(self):
        reset_db()
        self.client = new_client()

    def test_sms_report_status_and_help(self):
        r = post(self.client, "/sms-simulator", {"phone": "+919811112222",
                                                 "body": "REPORT Open manhole near the school gate, children may fall @ Station Road Hubballi"})
        self.assertEqual(r.status_code, 302)
        row = db().execute("SELECT * FROM complaints WHERE id=101").fetchone()
        self.assertEqual((row["source"], row["category"], row["priority"]), ("sms", "Drainage", "High"))
        self.assertEqual(row["location"], "Station Road Hubballi")
        chat = self.client.get("/sms-simulator?phone=%2B919811112222").get_data(as_text=True)
        self.assertIn("CMP-101 registered", chat)
        reply = services.handle_sms(db(), appmod.AI, "+919811112222", "STATUS 101")
        self.assertIn("Pending", reply)
        self.assertIn("REPORT", services.handle_sms(db(), appmod.AI, "+919811112222", "HELP"))

    def test_gateway_webhook_returns_xml(self):
        r = self.client.post("/api/sms/incoming", data={"From": "+919833334444", "Body": "STATUS 555"})
        self.assertEqual(r.status_code, 200)
        self.assertIn("<Response><Message>", r.get_data(as_text=True))
        self.assertIn("xml", r.mimetype)


class PageSmokeTests(unittest.TestCase):
    def test_every_public_page_renders(self):
        reset_db()
        c = new_client()
        for url in ("/", "/track", "/map", "/login", "/register", "/sms-simulator", "/api/map-data"):
            self.assertEqual(c.get(url).status_code, 200, url)
        self.assertEqual(c.get("/does-not-exist").status_code, 404)
        register_and_login(c, "Asha", "asha@x.com")
        for url in ("/dashboard", "/complaint/new", "/notifications"):
            self.assertEqual(c.get(url).status_code, 200, url)


class PasswordResetTests(unittest.TestCase):
    """Forgot-password flow. The code is captured by replacing the mailer, as a real inbox would show it."""

    def setUp(self):
        reset_db()
        appmod.RESET_REQUESTS.clear()
        self.client = new_client()
        register_and_login(self.client, "Asha", "asha@x.com")
        post(self.client, "/logout")
        self.sent = []
        self._orig = appmod.mailer.send_email
        appmod.mailer.send_email = lambda to, subj, body: (self.sent.append((to, body)), "demo")[1]

    def tearDown(self):
        appmod.mailer.send_email = self._orig

    def request_code(self, email="asha@x.com"):
        return post(self.client, "/forgot-password", {"email": email})

    def code_from_mail(self):
        m = re.search(r"code is: (\d{6})", self.sent[-1][1])
        return m.group(1)

    def reset(self, code, password="newpass1", confirm=None, email="asha@x.com"):
        return post(self.client, "/reset-password", {"email": email, "code": code, "password": password,
                                                    "confirm": password if confirm is None else confirm})

    def test_full_reset_changes_password(self):
        self.request_code()
        self.assertEqual(len(self.sent), 1)
        code = self.code_from_mail()
        r = self.reset(code)
        self.assertEqual(r.status_code, 302)
        self.assertEqual(post(new_client(), "/login", {"email": "asha@x.com", "password": "secret1"}).status_code, 200)
        self.assertEqual(post(new_client(), "/login", {"email": "asha@x.com", "password": "newpass1"}).status_code, 302)

    def test_code_cannot_be_reused(self):
        self.request_code()
        code = self.code_from_mail()
        self.reset(code)
        r = self.reset(code, password="another1")
        self.assertIn("invalid or has expired", r.get_data(as_text=True))

    def test_wrong_codes_lock_after_five_tries(self):
        self.request_code()
        code = self.code_from_mail()
        wrong = "000000" if code != "000000" else "111111"
        for _ in range(5):
            self.reset(wrong)
        r = self.reset(code)
        self.assertIn("invalid or has expired", r.get_data(as_text=True))
        # Old password still works, because the locked code never changed anything (302 = logged in).
        self.assertEqual(post(new_client(), "/login", {"email": "asha@x.com", "password": "secret1"}).status_code, 302)

    def test_expired_code_rejected(self):
        self.request_code()
        code = self.code_from_mail()
        conn = db()
        conn.execute("UPDATE password_resets SET expires_at=0")
        conn.commit()
        conn.close()
        self.assertIn("invalid or has expired", self.reset(code).get_data(as_text=True))

    def test_password_mismatch_and_short_password(self):
        self.request_code()
        code = self.code_from_mail()
        self.assertIn("must match", self.reset(code, confirm="different").get_data(as_text=True))
        self.assertIn("at least 6", self.reset(code, password="abc", confirm="abc").get_data(as_text=True))

    def test_unknown_email_gives_same_answer_and_sends_nothing(self):
        r = self.request_code("nobody@x.com")
        self.assertEqual(r.status_code, 302)
        self.assertEqual(self.sent, [])
        self.assertEqual(db().execute("SELECT COUNT(*) FROM password_resets").fetchone()[0], 0)

    def test_resend_cooldown(self):
        self.request_code()
        self.request_code()
        self.assertEqual(len(self.sent), 1)

    def test_login_page_links_to_reset(self):
        self.assertIn("/forgot-password", new_client().get("/login").get_data(as_text=True))


class ProfileTests(unittest.TestCase):
    def setUp(self):
        reset_db()
        self.client = new_client()
        register_and_login(self.client, "Asha Kumar", "asha@x.com", phone="+919800000002")

    def test_profile_shows_card_details(self):
        page = self.client.get("/profile").get_data(as_text=True)
        self.assertIn("asha@x.com", page)
        self.assertIn("+919800000002", page)
        self.assertIn("Citizen", page)
        self.assertIn("Log out", page)

    def test_profile_requires_login(self):
        self.assertEqual(new_client().get("/profile").status_code, 302)

    def test_update_name_and_mobile(self):
        post(self.client, "/profile/details", {"name": "Asha K", "phone": "+91 98000 00099"})
        row = db().execute("SELECT name, phone FROM users WHERE email='asha@x.com'").fetchone()
        self.assertEqual((row["name"], row["phone"]), ("Asha K", "+919800000099"))

    def test_invalid_mobile_and_empty_name_rejected(self):
        post(self.client, "/profile/details", {"name": "Asha", "phone": "12345"})
        self.assertEqual(db().execute("SELECT phone FROM users WHERE email='asha@x.com'").fetchone()[0], "+919800000002")
        post(self.client, "/profile/details", {"name": "   ", "phone": ""})
        self.assertEqual(db().execute("SELECT name FROM users WHERE email='asha@x.com'").fetchone()[0], "Asha Kumar")

    def test_duplicate_mobile_rejected(self):
        other = new_client()
        register_and_login(other, "Ravi", "ravi@x.com", phone="+919800000003")
        post(self.client, "/profile/details", {"name": "Asha", "phone": "+919800000003"})
        self.assertIsNone(db().execute("SELECT 1 FROM users WHERE email='asha@x.com' AND phone='+919800000003'").fetchone())

    def test_change_password(self):
        post(self.client, "/profile/password", {"current": "wrong", "password": "newpass1", "confirm": "newpass1"})
        self.assertEqual(post(new_client(), "/login", {"email": "asha@x.com", "password": "secret1"}).status_code, 302)
        post(self.client, "/profile/password", {"current": "secret1", "password": "newpass1", "confirm": "newpass1"})
        self.assertEqual(post(new_client(), "/login", {"email": "asha@x.com", "password": "newpass1"}).status_code, 302)

    def test_logout_from_profile(self):
        post(self.client, "/logout")
        self.assertEqual(self.client.get("/profile").status_code, 302)


class RememberMeTests(unittest.TestCase):
    def setUp(self):
        reset_db()

    def login_cookie(self, remember):
        c = new_client()
        register_and_login(c, "Asha", "asha@x.com")
        post(c, "/logout")
        data = {"email": "asha@x.com", "password": "secret1"}
        if remember:
            data["remember"] = "1"
        r = post(new_client(), "/login", data)
        return r.headers.get("Set-Cookie", "")

    def test_remember_me_sets_long_lived_cookie(self):
        self.assertIn("Expires=", self.login_cookie(remember=True))

    def test_without_remember_cookie_ends_with_browser(self):
        self.assertNotIn("Expires=", self.login_cookie(remember=False))


class CitizenUpdatesTests(unittest.TestCase):
    """Messages on a complaint, Complaints near me, CSV download and the install files."""

    def setUp(self):
        reset_db()
        make_officer("Roads & Infrastructure", "roads@civic.local")
        self.citizen = new_client()
        register_and_login(self.citizen, "Asha", "asha@x.com")
        file_complaint(self.citizen)  # auto-routed to the roads officer
        self.officer = new_client()
        staff_login(self.officer, "roads@civic.local", "officer1")
        self.other = new_client()
        register_and_login(self.other, "Ravi", "ravi@x.com")

    def notes_for(self, uid):
        return [n["message"] for n in db().execute("SELECT message FROM notifications WHERE user_id=?", (uid,)).fetchall()]

    def test_citizen_message_reaches_assigned_officer(self):
        post(self.citizen, "/complaint/101/comment", {"body": "Water is leaking here too"})
        officer_id = db().execute("SELECT id FROM users WHERE email='roads@civic.local'").fetchone()[0]
        self.assertTrue(any("new message from the citizen" in m for m in self.notes_for(officer_id)))
        page = self.officer.get("/complaint/101").get_data(as_text=True)
        self.assertIn("Water is leaking here too", page)

    def test_officer_reply_reaches_citizen(self):
        post(self.officer, "/complaint/101/comment", {"body": "Team will visit on Monday"})
        citizen_id = db().execute("SELECT id FROM users WHERE email='asha@x.com'").fetchone()[0]
        self.assertTrue(any("new message from the officer" in m for m in self.notes_for(citizen_id)))
        self.assertIn("Team will visit on Monday", self.citizen.get("/complaint/101").get_data(as_text=True))

    def test_other_citizen_cannot_message_or_read(self):
        r = post(self.other, "/complaint/101/comment", {"body": "hello"})
        self.assertEqual(r.status_code, 403)
        self.assertEqual(db().execute("SELECT COUNT(*) FROM complaint_comments").fetchone()[0], 0)
        self.assertEqual(self.other.get("/complaint/101").status_code, 302)

    def test_empty_message_rejected(self):
        post(self.citizen, "/complaint/101/comment", {"body": "   "})
        self.assertEqual(db().execute("SELECT COUNT(*) FROM complaint_comments").fetchone()[0], 0)

    def test_near_me_returns_close_open_complaints_only(self):
        close = self.citizen.get("/api/nearby?lat=14.7951&lng=75.4043&radius=1000").get_json()
        self.assertEqual(len(close["items"]), 1)
        self.assertEqual(close["items"][0]["code"], "CMP-101")
        self.assertNotIn("reporter", close["items"][0])
        far = self.citizen.get("/api/nearby?lat=12.97&lng=77.59&radius=1000").get_json()
        self.assertEqual(far["items"], [])
        self.assertEqual(self.citizen.get("/api/nearby?lat=abc&lng=1").status_code, 400)
        self.assertEqual(self.citizen.get("/near-me").status_code, 200)

    def test_resolved_complaints_are_not_listed_nearby(self):
        post(self.officer, "/complaint/101/update", {"status": "Resolved", "priority": "High", "category": "Road Damage",
                                                    "department": "Roads & Infrastructure"})
        self.assertEqual(self.citizen.get("/api/nearby?lat=14.7951&lng=75.4043").get_json()["items"], [])

    def test_download_my_complaints_csv(self):
        r = self.citizen.get("/profile/complaints.csv")
        self.assertEqual(r.status_code, 200)
        self.assertIn("text/csv", r.mimetype)
        body = r.get_data(as_text=True)
        self.assertIn("CMP-101", body)
        self.assertNotIn("Ravi", body)
        self.assertNotIn("CMP-101", self.other.get("/profile/complaints.csv").get_data(as_text=True))

    def test_install_files_served(self):
        self.assertEqual(self.citizen.get("/static/manifest.webmanifest").status_code, 200)
        self.assertEqual(self.citizen.get("/sw.js").status_code, 200)
        self.assertEqual(self.citizen.get("/static/icons/icon-192.png").status_code, 200)


class DialectTests(unittest.TestCase):
    """The SQL translation used when running on Supabase/PostgreSQL (no database needed)."""

    def test_insert_returns_id_except_supporters(self):
        import dbcompat
        self.assertTrue(dbcompat.translate("INSERT INTO complaints (title) VALUES (?)")[1])
        self.assertFalse(dbcompat.translate("INSERT INTO supporters (complaint_id, user_id) VALUES (?,?)")[1])

    def test_insert_or_ignore_becomes_on_conflict(self):
        import dbcompat
        sql, _ = dbcompat.translate("INSERT OR IGNORE INTO supporters (complaint_id, user_id, created_at) VALUES (?,?,?)")
        self.assertEqual(sql, "INSERT INTO supporters (complaint_id, user_id, created_at) VALUES (?,?,?) ON CONFLICT DO NOTHING")

    def test_like_becomes_ilike(self):
        import dbcompat
        self.assertEqual(dbcompat.translate("SELECT 1 FROM complaints WHERE title LIKE ?")[0],
                         "SELECT 1 FROM complaints WHERE title ILIKE ?")

    def test_analytics_runs_on_sqlite(self):
        conn = dbm.connect(":memory:")
        dbm.SCHEMA and conn.executescript(dbm.SCHEMA)
        services.analytics(conn, ("", []))
        conn.close()


if __name__ == "__main__":
    unittest.main()
