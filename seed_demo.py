"""Fill the database with demo users and complaints so every screen has something to show.

    python seed_demo.py          # add demo data (only if no complaints exist yet)
    python seed_demo.py --reset  # delete ALL data first, then add demo data

Demo logins (password for all: demo123):  citizen1@demo.local ... citizen4@demo.local,
roads@demo.local, waste@demo.local, water@demo.local, power@demo.local, drain@demo.local ...
"""
import random
import sys
from datetime import datetime, timedelta

from werkzeug.security import generate_password_hash

import config
import database as dbm
import services
from ai import CivicAI

PLACES = {
    "Haveri": (14.7951, 75.4043, "Haveri"), "Hubballi": (15.3647, 75.1240, "Dharwad"),
    "Ranebennur": (14.6190, 75.6210, "Haveri"), "Dharwad": (15.4589, 75.0078, "Dharwad"),
    "Bengaluru": (12.9716, 77.5946, "Bengaluru Urban"),
}
# (title, description, place, spot, category)
CASES = [
    ("Big pothole on Hanagal Road", "Deep pothole near the bus stand, bikes are falling and accidents happen", "Haveri", "Hanagal Road, Haveri bus stand", None),
    ("Hole in road near bus stand", "A big hole on the road near the bus stand, two wheelers are skidding", "Haveri", "Haveri bus stand", None),
    ("Pothole near Haveri circle", "Road is badly damaged with pothole, vehicles are damaged daily", "Haveri", "Haveri circle", None),
    ("Garbage not collected", "Garbage has not been collected for a week, bins overflowing and bad smell", "Haveri", "Market Road, Haveri", None),
    ("Street light not working", "Street light is off for many days, the lane is dark at night and unsafe", "Haveri", "Gandhi Nagar, Haveri", None),
    ("Water supply stopped", "No water supply in our area for three days, tap is dry", "Ranebennur", "Ward 5, Ranebennur", None),
    ("Open manhole near school", "Open manhole near the school gate, children may fall in. Dangerous", "Hubballi", "Station Road, Hubballi", None),
    ("Drain blocked and overflowing", "Sewage drain is blocked and dirty water is flowing on the road, mosquitoes", "Hubballi", "Keshwapur, Hubballi", None),
    ("Garbage dump on roadside", "People dump rubbish on the roadside, it is stinking and dogs spread it", "Hubballi", "Gokul Road, Hubballi", None),
    ("Broken footpath", "Footpath tiles are broken near the park, elderly people trip and fall", "Dharwad", "Jubilee Circle, Dharwad", "Public Infrastructure"),
    ("Pipeline leakage", "Water pipeline is leaking since morning, lot of drinking water is wasted", "Dharwad", "Vidyagiri, Dharwad", None),
    ("Streetlight flickering", "Street lamp keeps flickering and goes off at night near the temple", "Dharwad", "Saptapur, Dharwad", None),
    ("Pothole on ring road", "Large potholes on the ring road, heavy traffic and accidents", "Bengaluru", "Outer Ring Road, Bengaluru", None),
    ("Garbage piling up", "Garbage not cleared for days near the apartment, bad smell and flies", "Bengaluru", "HSR Layout, Bengaluru", None),
    ("Broken road after pipe work", "Road dug for pipe work and not repaired, big pit, vehicles stuck", "Bengaluru", "Indiranagar, Bengaluru", None),
    ("Street light pole fallen", "Electric pole fell near the school and live wire hanging, dangerous", "Ranebennur", "Bus stand road, Ranebennur", None),
    ("Public toilet not cleaned", "Public toilet near the market is dirty and has no water", "Ranebennur", "Market, Ranebennur", "Public Infrastructure"),
    ("Park bench broken", "Benches in the children's park are broken and the gate is damaged", "Haveri", "Town park, Haveri", "Public Infrastructure"),
    ("Water tank overflow", "Overhead tank is overflowing every morning, water is wasted on the street", "Hubballi", "Vidya Nagar, Hubballi", None),
    ("Overflowing sewer", "Sewer line is overflowing near houses, smell and disease risk", "Dharwad", "Hosayallapur, Dharwad", None),
]


def jitter(v, spread=0.0006):
    return round(v + random.uniform(-spread, spread), 6)


def main():
    random.seed(7)
    if "--reset" in sys.argv:
        conn = dbm.connect()
        for t in ("sms_log", "notifications", "supporters", "status_log", "password_resets", "complaint_comments", "complaints", "users"):
            conn.execute(f"DELETE FROM {t}")
        conn.execute("DELETE FROM sqlite_sequence")
        conn.commit(); conn.close()
    dbm.init_db()
    db = dbm.connect()
    if db.execute("SELECT COUNT(*) FROM complaints").fetchone()[0]:
        print("Complaints already exist. Use  python seed_demo.py --reset  to start fresh.")
        return
    ai = CivicAI(); services.train_ai(db, ai)
    pw = generate_password_hash("demo123")
    now = services.now_str()

    def add_user(name, email, role="citizen", dept=None, phone=None):
        row = db.execute("SELECT id FROM users WHERE email=?", (email,)).fetchone()
        if row:
            return row["id"]
        return db.execute("INSERT INTO users (name,email,password_hash,phone,role,department,is_active,created_at) VALUES (?,?,?,?,?,?,1,?)",
                          (name, email, pw, phone, role, dept, now)).lastrowid

    citizens = [add_user(n, f"citizen{i}@demo.local", phone=f"+9198000000{i:02d}")
                for i, n in enumerate(["Asha Patil", "Ravi Kumar", "Meena Hegde", "Suresh Naik"], 1)]
    for email, dept in (("roads@demo.local", "Roads & Infrastructure"), ("waste@demo.local", "Sanitation & Waste Management"),
                        ("water@demo.local", "Water Supply"), ("power@demo.local", "Electricity & Street Lighting"),
                        ("drain@demo.local", "Drainage & Sewerage"), ("admin-office@demo.local", "General Administration")):
        if dept in config.DEPARTMENTS:
            add_user(dept.split(" ")[0] + " Officer", email, "officer", dept)
    db.commit()

    ids = []
    for i, (title, desc, place, spot, cat) in enumerate(CASES):
        lat, lng, district = PLACES[place]
        cid, _ = services.create_complaint(db, ai, user_id=citizens[i % 4], title=title, description=desc,
                                           category=cat or "auto", location=spot, district=district,
                                           lat=jitter(lat), lng=jitter(lng))
        ids.append(cid)
    # Spread dates over 3 weeks, move some through the workflow, add ratings and supporters.
    today = datetime.now()
    for n, cid in enumerate(ids):
        created = today - timedelta(days=random.randint(0, 20), hours=random.randint(0, 20))
        status = ["Pending", "Pending", "Verified", "In Progress", "Resolved", "Resolved"][n % 6]
        resolved = created + timedelta(hours=random.randint(20, 150)) if status == "Resolved" else None
        rating = random.choice([3, 4, 4, 5, 5]) if status == "Resolved" else None
        db.execute("UPDATE complaints SET created_at=?, updated_at=?, status=?, resolved_at=?, feedback_rating=?, category_confirmed=? WHERE id=?",
                   (created.strftime("%Y-%m-%d %H:%M:%S"), created.strftime("%Y-%m-%d %H:%M:%S"), status,
                    resolved.strftime("%Y-%m-%d %H:%M:%S") if resolved else None, rating, 1 if status != "Pending" else 0, cid))
        db.execute("UPDATE status_log SET changed_at=? WHERE complaint_id=?", (created.strftime("%Y-%m-%d %H:%M:%S"), cid))
        if status != "Pending":
            services.log_status(db, cid, status, "Updated by department officer.")
    for cid in ids[:6]:
        owner = db.execute("SELECT user_id FROM complaints WHERE id=?", (cid,)).fetchone()[0]
        for u in citizens:
            if u != owner and random.random() < 0.5:
                try:
                    db.execute("INSERT INTO supporters (complaint_id,user_id,created_at) VALUES (?,?,?)", (cid, u, now))
                    db.execute("UPDATE complaints SET support_count=support_count+1 WHERE id=?", (cid,))
                except Exception:
                    pass
    db.commit()
    print(f"Added {len(citizens)} citizens, officers and {len(ids)} complaints.")
    print("Logins (password demo123): citizen1@demo.local, roads@demo.local ...   Admin: admin@civic.local / admin123")


if __name__ == "__main__":
    main()
