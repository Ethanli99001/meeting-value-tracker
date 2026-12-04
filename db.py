"""
SQLite database layer.

Two tables:
  meetings  - what the user typed in (title, attendees, notes, ...)
  analyses  - what the AI produced for a meeting (score, verdict, reasons, decisions, action items, tips)

One meeting can have several analyses (if the user clicks "Re-analyze"); the page shows the latest one.
The database is a single file (meetings.db) so data survives refreshes and server restarts.
"""
import json
import os
import sqlite3

DB_PATH = os.environ.get("DB_PATH", os.path.join(os.path.dirname(__file__), "meetings.db"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS meetings (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    title         TEXT    NOT NULL,
    date          TEXT,
    duration_min  INTEGER NOT NULL,
    attendees     INTEGER NOT NULL,
    needed        INTEGER NOT NULL,
    hourly_rate   REAL    NOT NULL,
    goal          TEXT,
    had_agenda    INTEGER NOT NULL DEFAULT 0,
    notes         TEXT    NOT NULL,
    created_at    TEXT    NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS analyses (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    meeting_id    INTEGER NOT NULL REFERENCES meetings(id) ON DELETE CASCADE,
    score         INTEGER NOT NULL,
    verdict       TEXT    NOT NULL,
    summary       TEXT,
    reasons       TEXT,   -- JSON list of strings
    decisions     TEXT,   -- JSON list of strings
    action_items  TEXT,   -- JSON list of {task, owner, due}
    tips          TEXT,   -- JSON list of strings
    could_be_async INTEGER NOT NULL DEFAULT 0,
    model         TEXT,
    created_at    TEXT    NOT NULL DEFAULT (datetime('now'))
);
"""

JSON_FIELDS = ("reasons", "decisions", "action_items", "tips")


def connect():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    with connect() as conn:
        conn.executescript(SCHEMA)


def insert_meeting(m):
    with connect() as conn:
        cur = conn.execute(
            """INSERT INTO meetings (title, date, duration_min, attendees, needed, hourly_rate, goal, had_agenda, notes)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (m["title"], m["date"], m["duration_min"], m["attendees"], m["needed"],
             m["hourly_rate"], m["goal"], int(m["had_agenda"]), m["notes"]),
        )
        return cur.lastrowid


def insert_analysis(meeting_id, a):
    with connect() as conn:
        conn.execute(
            """INSERT INTO analyses (meeting_id, score, verdict, summary, reasons, decisions, action_items, tips, could_be_async, model)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (meeting_id, a["score"], a["verdict"], a["summary"],
             json.dumps(a["reasons"]), json.dumps(a["decisions"]),
             json.dumps(a["action_items"]), json.dumps(a["tips"]),
             int(a["could_be_async"]), a["model"]),
        )


def _row_to_meeting(row):
    m = dict(row)
    m["had_agenda"] = bool(m["had_agenda"])
    m["cost"] = round(m["attendees"] * m["duration_min"] / 60 * m["hourly_rate"], 2)
    m["person_hours"] = round(m["attendees"] * m["duration_min"] / 60, 1)
    return m


def _row_to_analysis(row):
    if row is None:
        return None
    a = dict(row)
    for f in JSON_FIELDS:
        a[f] = json.loads(a[f] or "[]")
    a["could_be_async"] = bool(a["could_be_async"])
    return a


LATEST_ANALYSIS = "SELECT * FROM analyses WHERE meeting_id = ? ORDER BY id DESC LIMIT 1"


def list_meetings():
    with connect() as conn:
        rows = conn.execute("SELECT * FROM meetings ORDER BY date DESC, id DESC").fetchall()
        result = []
        for r in rows:
            m = _row_to_meeting(r)
            m["analysis"] = _row_to_analysis(conn.execute(LATEST_ANALYSIS, (r["id"],)).fetchone())
            result.append(m)
        return result


def get_meeting(meeting_id):
    with connect() as conn:
        row = conn.execute("SELECT * FROM meetings WHERE id = ?", (meeting_id,)).fetchone()
        if row is None:
            return None
        m = _row_to_meeting(row)
        m["analysis"] = _row_to_analysis(conn.execute(LATEST_ANALYSIS, (meeting_id,)).fetchone())
        # Every analysis ever run for this meeting (newest first), so the page can show the history.
        m["analyses"] = [_row_to_analysis(r) for r in conn.execute(
            "SELECT * FROM analyses WHERE meeting_id = ? ORDER BY id DESC", (meeting_id,)).fetchall()]
        m["analysis_count"] = len(m["analyses"])
        return m


def delete_meeting(meeting_id):
    with connect() as conn:
        cur = conn.execute("DELETE FROM meetings WHERE id = ?", (meeting_id,))
        return cur.rowcount > 0
