import json
import sqlite3
import threading
import time

from config import DB_PATH

_lock = threading.Lock()


def init_db(db_path: str = DB_PATH):
    conn = sqlite3.connect(db_path)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            run_label TEXT NOT NULL,
            topic TEXT NOT NULL,
            sim_time TEXT,
            wall_time REAL NOT NULL,
            payload TEXT NOT NULL
        )
    """)
    conn.execute("CREATE INDEX IF NOT EXISTS idx_run_topic ON events(run_label, topic)")
    conn.commit()
    conn.close()


def log_event(run_label: str, topic: str, payload: dict, db_path: str = DB_PATH):
    sim_time = payload.get("sim_time")
    with _lock:
        conn = sqlite3.connect(db_path)
        conn.execute(
            "INSERT INTO events (run_label, topic, sim_time, wall_time, payload) VALUES (?, ?, ?, ?, ?)",
            (run_label, topic, sim_time, time.time(), json.dumps(payload)),
        )
        conn.commit()
        conn.close()


def fetch_events(run_label: str, topic: str, db_path: str = DB_PATH) -> list[dict]:
    conn = sqlite3.connect(db_path)
    rows = conn.execute(
        "SELECT payload FROM events WHERE run_label = ? AND topic = ? ORDER BY id",
        (run_label, topic),
    ).fetchall()
    conn.close()
    return [json.loads(r[0]) for r in rows]


def last_committed_action(zone_actuator: str, db_path: str = DB_PATH) -> dict | None:
    """Used by safety_validator to enforce MAX_SETPOINT_STEP_C against the last committed value."""
    conn = sqlite3.connect(db_path)
    row = conn.execute(
        """SELECT payload FROM events
           WHERE topic LIKE '%actions/committed%' AND payload LIKE ?
           ORDER BY id DESC LIMIT 1""",
        (f'%{zone_actuator}%',),
    ).fetchone()
    conn.close()
    return json.loads(row[0]) if row else None
