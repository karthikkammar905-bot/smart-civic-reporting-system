"""One set of SQL that works on SQLite (your laptop) and PostgreSQL / Supabase (Render).

The app writes SQLite-style SQL with ? placeholders and reads rows by column name.
This module makes the few PostgreSQL differences automatically.
"""
import re
import sqlite3

try:
    import psycopg
except ImportError:  # only needed when DATABASE_URL is set (Render / Supabase)
    psycopg = None

_INSERT = re.compile(r"^\s*INSERT\s+(?:OR\s+IGNORE\s+)?INTO\s+(\w+)", re.IGNORECASE)
_INSERT_OR_IGNORE = re.compile(r"^\s*INSERT\s+OR\s+IGNORE\s+INTO", re.IGNORECASE)
_LIKE = re.compile(r"\bLIKE\b", re.IGNORECASE)
NO_ID_TABLES = {"supporters"}  # tables without an id column


def translate(sql):
    """Return (postgres_sql, returns_new_id) for one statement written in SQLite style."""
    text = sql
    match = _INSERT.match(text)
    returns_id = bool(match) and match.group(1).lower() not in NO_ID_TABLES
    if _INSERT_OR_IGNORE.match(text):
        text = _INSERT_OR_IGNORE.sub("INSERT INTO", text, count=1).rstrip().rstrip(";")
        text += " ON CONFLICT DO NOTHING"
    text = _LIKE.sub("ILIKE", text)  # SQLite LIKE ignores case for ASCII; PostgreSQL needs ILIKE
    return text, returns_id


class Row:
    """Like sqlite3.Row: read a column by name (row["name"]) or by position (row[0])."""
    __slots__ = ("_keys", "_vals")

    def __init__(self, keys, vals):
        self._keys = keys
        self._vals = vals

    def __getitem__(self, key):
        if isinstance(key, (int, slice)):
            return self._vals[key]
        try:
            return self._vals[self._keys.index(key)]
        except ValueError:
            raise KeyError(key)

    def keys(self):
        return list(self._keys)

    def __iter__(self):
        return iter(self._vals)

    def __len__(self):
        return len(self._vals)


class Cursor:
    def __init__(self, cur):
        self._cur = cur
        self.lastrowid = None

    @property
    def rowcount(self):
        return self._cur.rowcount

    def _keys(self):
        return [d.name for d in self._cur.description] if self._cur.description else []

    def fetchone(self):
        row = self._cur.fetchone()
        return None if row is None else Row(self._keys(), row)

    def fetchall(self):
        keys = self._keys()
        return [Row(keys, r) for r in self._cur.fetchall()]

    def __iter__(self):
        keys = self._keys()
        for r in self._cur:
            yield Row(keys, r)


class PgConnection:
    """Wraps a psycopg connection so the rest of the app can use it like sqlite3."""
    is_pg = True

    def __init__(self, url):
        if psycopg is None:
            raise RuntimeError("DATABASE_URL is set but psycopg is not installed (pip install -r requirements.txt)")
        self._conn = psycopg.connect(url)

    def execute(self, sql, params=None):
        text, returns_id = translate(sql)
        if params:
            # psycopg writes placeholders as %s, so a literal % in the SQL must be doubled.
            text = text.replace("%", "%%").replace("?", "%s")
            params = tuple(params)
        else:
            params = None
        cur = self._conn.cursor()
        if returns_id:
            cur.execute(text.rstrip().rstrip(";") + " RETURNING id", params)
            cursor = Cursor(cur)
            cursor.lastrowid = cur.fetchone()[0]
            return cursor
        cur.execute(text, params)
        return Cursor(cur)

    def executescript(self, script):
        for statement in script.split(";"):
            if statement.strip():
                self._conn.execute(statement)

    def commit(self):
        self._conn.commit()

    def rollback(self):
        self._conn.rollback()

    def close(self):
        self._conn.close()
