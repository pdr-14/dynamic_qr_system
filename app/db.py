"""SQLite storage using the standard-library sqlite3 module (WAL mode)."""
import sqlite3

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS links (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    slug        TEXT    NOT NULL UNIQUE COLLATE NOCASE,
    target_url  TEXT    NOT NULL,
    title       TEXT    NOT NULL DEFAULT '',
    active      INTEGER NOT NULL DEFAULT 1,
    qr_style    TEXT    NOT NULL DEFAULT '{}',
    clicks      INTEGER NOT NULL DEFAULT 0,
    created_at  TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    updated_at  TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

CREATE TABLE IF NOT EXISTS clicks (
    id        INTEGER PRIMARY KEY,
    link_id   INTEGER NOT NULL REFERENCES links(id) ON DELETE CASCADE,
    ts        TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    referrer  TEXT    NOT NULL DEFAULT '',
    device    TEXT    NOT NULL DEFAULT '',
    browser   TEXT    NOT NULL DEFAULT '',
    os        TEXT    NOT NULL DEFAULT '',
    ip        TEXT
);

CREATE INDEX IF NOT EXISTS idx_clicks_link_ts ON clicks(link_id, ts);
CREATE INDEX IF NOT EXISTS idx_clicks_ts ON clicks(ts);

CREATE TABLE IF NOT EXISTS files (
    id          TEXT    PRIMARY KEY,
    name        TEXT    NOT NULL,
    mime        TEXT    NOT NULL,
    size        INTEGER NOT NULL,
    created_at  TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now'))
);

CREATE TABLE IF NOT EXISTS api_keys (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    name          TEXT    NOT NULL,
    prefix        TEXT    NOT NULL,
    key_hash      TEXT    NOT NULL UNIQUE,
    created_at    TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    last_used_at  TEXT
);

CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(config.DB_PATH, timeout=10, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 5000")
    return conn


def init() -> None:
    conn = connect()
    try:
        conn.execute("PRAGMA journal_mode = WAL")
        conn.execute("PRAGMA synchronous = NORMAL")
        conn.executescript(SCHEMA)
        _migrate(conn)
        conn.commit()
    finally:
        conn.close()


def _migrate(conn: sqlite3.Connection) -> None:
    """Small additive migrations for databases created by older versions."""
    columns = {row["name"] for row in conn.execute("PRAGMA table_info(links)")}
    if "kind" not in columns:
        # 'qr' = dynamic QR code, 'link' = plain short link
        conn.execute("ALTER TABLE links ADD COLUMN kind TEXT NOT NULL DEFAULT 'qr'")
    if "file_id" not in columns:
        # set when the link serves an uploaded file instead of redirecting
        conn.execute("ALTER TABLE links ADD COLUMN file_id TEXT")
    if "tags" not in columns:
        # stored as ",menu,offers," so a tag can be matched exactly with instr()
        conn.execute("ALTER TABLE links ADD COLUMN tags TEXT NOT NULL DEFAULT ''")
    if "type" not in columns:
        # url | file | page | vcard | wifi | phone | sms | email (see content.py)
        conn.execute("ALTER TABLE links ADD COLUMN type TEXT NOT NULL DEFAULT 'url'")
        conn.execute("UPDATE links SET type = 'file' WHERE file_id IS NOT NULL")
    if "content" not in columns:
        conn.execute("ALTER TABLE links ADD COLUMN content TEXT NOT NULL DEFAULT '{}'")
    if "expires_at" not in columns:
        conn.execute("ALTER TABLE links ADD COLUMN expires_at TEXT")
    if "password_hash" not in columns:
        conn.execute("ALTER TABLE links ADD COLUMN password_hash TEXT")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_links_kind ON links(kind)")


def get_setting(key: str) -> str | None:
    conn = connect()
    try:
        row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        return row["value"] if row else None
    except sqlite3.OperationalError:  # table not created yet
        return None
    finally:
        conn.close()


def set_setting(key: str, value: str | None) -> None:
    """Store a setting; None deletes it."""
    conn = connect()
    try:
        if value is None:
            conn.execute("DELETE FROM settings WHERE key = ?", (key,))
        else:
            conn.execute(
                "INSERT INTO settings (key, value) VALUES (?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, value),
            )
        conn.commit()
    finally:
        conn.close()


def get_db():
    """FastAPI dependency: one connection per request, committed on success."""
    conn = connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
