"""SQLite database layer: schema, connection helpers and first-run initialisation."""
import os
import sqlite3
from datetime import datetime

from flask import g
from werkzeug.security import generate_password_hash

import config
from dbcompat import PgConnection, psycopg

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    email TEXT UNIQUE NOT NULL,
    phone TEXT,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'citizen' CHECK (role IN ('citizen','officer','admin')),
    department TEXT,                       -- used by officers
    is_active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS complaints (
    id INTEGER PRIMARY KEY AUTOINCREMENT,  -- complaint ID, numbering starts at 101
    user_id INTEGER NOT NULL,
    title TEXT NOT NULL,
    description TEXT NOT NULL,
    category TEXT NOT NULL,
    location TEXT NOT NULL,
    district TEXT,
    latitude REAL,
    longitude REAL,
    image TEXT,
    source TEXT NOT NULL DEFAULT 'web',    -- web | sms
    language TEXT NOT NULL DEFAULT 'en',
    priority TEXT NOT NULL DEFAULT 'Low',
    status TEXT NOT NULL DEFAULT 'Pending',
    department TEXT,
    assigned_to INTEGER,                   -- officer user id
    admin_remark TEXT,
    ai_category TEXT,                      -- what the AI predicted
    ai_confidence REAL,
    suspicion_score REAL NOT NULL DEFAULT 0,
    suspicion_flags TEXT,
    duplicate_of INTEGER,                  -- complaint this one duplicates
    support_count INTEGER NOT NULL DEFAULT 0,
    category_confirmed INTEGER NOT NULL DEFAULT 0,  -- 1 once staff reviewed the category
    feedback_rating INTEGER,
    feedback_text TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    resolved_at TEXT,
    FOREIGN KEY (user_id) REFERENCES users(id),
    FOREIGN KEY (assigned_to) REFERENCES users(id),
    FOREIGN KEY (duplicate_of) REFERENCES complaints(id)
);

CREATE TABLE IF NOT EXISTS complaint_comments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    complaint_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    body TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (complaint_id) REFERENCES complaints(id),
    FOREIGN KEY (user_id) REFERENCES users(id)
);

CREATE TABLE IF NOT EXISTS password_resets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    code_hash TEXT NOT NULL,
    expires_at REAL NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 0,
    used INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users(id)
);

CREATE TABLE IF NOT EXISTS status_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    complaint_id INTEGER NOT NULL,
    status TEXT NOT NULL,
    note TEXT,
    changed_at TEXT NOT NULL,
    FOREIGN KEY (complaint_id) REFERENCES complaints(id)
);

CREATE TABLE IF NOT EXISTS supporters (
    complaint_id INTEGER NOT NULL,
    user_id INTEGER NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (complaint_id, user_id),
    FOREIGN KEY (complaint_id) REFERENCES complaints(id),
    FOREIGN KEY (user_id) REFERENCES users(id)
);

CREATE TABLE IF NOT EXISTS notifications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    complaint_id INTEGER,
    message TEXT NOT NULL,
    is_read INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users(id)
);

CREATE TABLE IF NOT EXISTS sms_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    direction TEXT NOT NULL,               -- in | out
    phone TEXT NOT NULL,
    body TEXT NOT NULL,
    complaint_id INTEGER,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_complaints_status ON complaints(status);
CREATE INDEX IF NOT EXISTS idx_complaints_user ON complaints(user_id);
CREATE INDEX IF NOT EXISTS idx_complaints_dept ON complaints(department);
CREATE INDEX IF NOT EXISTS idx_notifications_user ON notifications(user_id, is_read);
"""


IntegrityError = sqlite3.IntegrityError if psycopg is None else (sqlite3.IntegrityError, psycopg.IntegrityError)
# PostgreSQL version of the schema: auto-numbered ids and decimal numbers
PG_SCHEMA = SCHEMA.replace("INTEGER PRIMARY KEY AUTOINCREMENT", "BIGSERIAL PRIMARY KEY").replace(" REAL", " DOUBLE PRECISION")
TABLES = ("sms_log", "notifications", "supporters", "status_log", "password_resets",
          "complaint_comments", "complaints", "users")


def wipe(conn):
    """Delete all data (tests and seed_demo --reset). Complaint numbers start again at 101."""
    if getattr(conn, "is_pg", False):
        conn.execute("TRUNCATE " + ", ".join(TABLES) + " RESTART IDENTITY CASCADE")
    else:
        for table in TABLES:
            conn.execute(f"DELETE FROM {table}")
        conn.execute("DELETE FROM sqlite_sequence")
    conn.commit()


def connect(path=None):
    if config.DATABASE_URL and path is None:
        return PgConnection(config.DATABASE_URL)  # Render / Supabase
    conn = sqlite3.connect(path or config.DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def get_db():
    if "db" not in g:
        g.db = connect()
    return g.db


def close_db(_exc=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    """Create tables, start complaint IDs at 101 and add the default admin."""
    folder = os.path.dirname(config.DB_PATH)
    if folder and not config.DATABASE_URL:
        os.makedirs(folder, exist_ok=True)
    conn = connect()
    if getattr(conn, "is_pg", False):
        conn.executescript(PG_SCHEMA)
        # Next complaint number: 101 for a new database, otherwise one after the highest existing one.
        conn.execute("SELECT setval(pg_get_serial_sequence('complaints', 'id'), "
                     "GREATEST((SELECT COALESCE(MAX(id), 100) FROM complaints), 100) + 1, false)")
    else:
        conn.executescript(SCHEMA)
        if not conn.execute("SELECT 1 FROM sqlite_sequence WHERE name='complaints'").fetchone():
            conn.execute("INSERT INTO sqlite_sequence (name, seq) VALUES ('complaints', 100)")
    if not conn.execute("SELECT 1 FROM users WHERE email=?", (config.DEFAULT_ADMIN_EMAIL,)).fetchone():
        conn.execute(
            "INSERT INTO users (name, email, password_hash, role, created_at) VALUES (?,?,?,?,?)",
            ("Administrator", config.DEFAULT_ADMIN_EMAIL,
             generate_password_hash(config.DEFAULT_ADMIN_PASSWORD), "admin",
             datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
    conn.commit()
    conn.close()
