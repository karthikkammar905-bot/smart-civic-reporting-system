"""Central settings and constants for the Smart Civic Reporting System."""
import os
import secrets

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
INSTANCE_DIR = os.path.join(BASE_DIR, "instance")
UPLOAD_DIR = os.path.join(BASE_DIR, "static", "uploads")
DB_PATH = os.environ.get("CIVIC_DB", os.path.join(INSTANCE_DIR, "civic_reports.db"))

ALLOWED_EXT = {"png", "jpg", "jpeg", "gif", "webp"}
MAX_UPLOAD_MB = 5
PAGE_SIZE = 15


# Default administrator (created on first run). Change the password!
DEFAULT_ADMIN_EMAIL = "admin@civic.local"
DEFAULT_ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "admin123")

CATEGORIES = ["Road Damage", "Garbage", "Streetlight", "Water Supply",
              "Drainage", "Public Infrastructure", "Other"]

STATUSES = ["Pending", "Verified", "In Progress", "Resolved", "Rejected"]
FLOW = ["Pending", "Verified", "In Progress", "Resolved"]  # steps shown in the tracker

DEPARTMENTS = ["Roads & Infrastructure", "Sanitation & Waste Management",
               "Electricity & Street Lighting", "Water Supply",
               "Drainage & Sewerage", "General Administration"]

CATEGORY_DEPARTMENT = {
    "Road Damage": "Roads & Infrastructure",
    "Garbage": "Sanitation & Waste Management",
    "Streetlight": "Electricity & Street Lighting",
    "Water Supply": "Water Supply",
    "Drainage": "Drainage & Sewerage",
    "Public Infrastructure": "Roads & Infrastructure",
    "Other": "General Administration",
}

PRIORITIES = ["High", "Medium", "Low"]
ROLES = ["citizen", "officer", "admin"]

DISTRICTS = [
    "Bagalkot", "Ballari", "Belagavi", "Bengaluru Rural", "Bengaluru Urban", "Bidar",
    "Chamarajanagar", "Chikkaballapur", "Chikkamagaluru", "Chitradurga",
    "Dakshina Kannada", "Davanagere", "Dharwad", "Gadag", "Hassan", "Haveri",
    "Kalaburagi", "Kodagu", "Kolar", "Koppal", "Mandya", "Mysuru", "Raichur",
    "Ramanagara", "Shivamogga", "Tumakuru", "Udupi", "Uttara Kannada",
    "Vijayanagara", "Vijayapura", "Yadgir",
]

# AI thresholds
DUPLICATE_LIKELY = 0.75
DUPLICATE_POSSIBLE = 0.55
SUSPICIOUS_AT = 0.5
MIN_CATEGORY_CONFIDENCE = 0.35


def load_secret_key():
    """Use SECRET_KEY from the environment, else create one and keep it in instance/."""
    env = os.environ.get("SECRET_KEY")
    if env:
        return env
    os.makedirs(INSTANCE_DIR, exist_ok=True)
    path = os.path.join(INSTANCE_DIR, "secret_key")
    if os.path.exists(path):
        with open(path) as fh:
            return fh.read().strip()
    key = secrets.token_hex(32)
    with open(path, "w") as fh:
        fh.write(key)
    return key


# ---- Hosting (set these on Render; leave empty on your laptop to use SQLite and local photos)
DATABASE_URL = os.environ.get("DATABASE_URL", "")           # Supabase PostgreSQL connection string
SUPABASE_URL = os.environ.get("SUPABASE_URL", "").rstrip("/")  # e.g. https://xxxx.supabase.co
SUPABASE_KEY = os.environ.get("SUPABASE_KEY", "")           # service_role key (keep secret)
SUPABASE_BUCKET = os.environ.get("SUPABASE_BUCKET", "complaint-photos")
