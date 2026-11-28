"""The watcher's memory: a SQLite database (watcher.db) of sources, meetings, items and documents."""
from __future__ import annotations

import sqlite3
import time
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS sources (
    id          TEXT PRIMARY KEY,          -- region id for tier 1, e.g. 'wm'
    tier        INTEGER NOT NULL,
    body        TEXT NOT NULL,
    adapter     TEXT NOT NULL,
    mode        TEXT NOT NULL,             -- full | titles_only | skip
    last_ok     TEXT,                      -- last time anything was fetched successfully
    last_error  TEXT
);
CREATE TABLE IF NOT EXISTS committees (
    source_id   TEXT NOT NULL,
    id          TEXT NOT NULL,
    title       TEXT NOT NULL,
    PRIMARY KEY (source_id, id)
);
CREATE TABLE IF NOT EXISTS meetings (
    source_id    TEXT NOT NULL,
    id           TEXT NOT NULL,
    committee_id TEXT NOT NULL,
    date         TEXT NOT NULL,
    status       TEXT,
    url          TEXT,
    first_seen   TEXT NOT NULL,
    last_checked TEXT NOT NULL,
    PRIMARY KEY (source_id, id)
);
CREATE TABLE IF NOT EXISTS items (
    source_id   TEXT NOT NULL,
    meeting_id  TEXT NOT NULL,
    number      TEXT,
    title       TEXT NOT NULL,
    restricted  INTEGER NOT NULL DEFAULT 0,
    first_seen  TEXT NOT NULL,
    decision    TEXT DEFAULT '',
    PRIMARY KEY (source_id, meeting_id, title)
);
CREATE TABLE IF NOT EXISTS documents (
    url          TEXT PRIMARY KEY,
    source_id    TEXT NOT NULL,
    meeting_id   TEXT NOT NULL,
    item_title   TEXT,
    title        TEXT,
    kind         TEXT,                     -- agenda | minutes | decisions | report
    restricted   INTEGER NOT NULL DEFAULT 0,
    status       TEXT NOT NULL,            -- listed | fetched | blocked | failed | restricted | skipped
    sha256       TEXT,
    pages        INTEGER,
    text_status  TEXT,                     -- text | ocr | no_text | not_pdf
    text_path    TEXT,
    first_seen   TEXT NOT NULL,
    fetched      TEXT,
    changed      TEXT,                     -- last time the content hash changed
    error        TEXT
);
CREATE TABLE IF NOT EXISTS runs (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    job         TEXT NOT NULL,
    started     TEXT NOT NULL,
    finished    TEXT,
    requests    INTEGER,
    new_meetings INTEGER,
    new_docs    INTEGER,
    changed_docs INTEGER,
    errors      INTEGER,
    notes       TEXT
);
CREATE INDEX IF NOT EXISTS documents_meeting ON documents (source_id, meeting_id);
CREATE INDEX IF NOT EXISTS meetings_date ON meetings (date);
"""


def now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def connect(path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(str(path), timeout=60)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")      # lets one job read while another writes
    conn.execute("PRAGMA busy_timeout=60000")
    conn.executescript(SCHEMA)
    cols = {r[1] for r in conn.execute("PRAGMA table_info(items)")}
    if "decision" not in cols:   # databases made before decisions were stored
        conn.execute("ALTER TABLE items ADD COLUMN decision TEXT DEFAULT ''")
    return conn
