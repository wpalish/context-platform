from __future__ import annotations

import json
import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).parent.parent / "context.db"


def get_connection() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def _add_column_if_missing(conn, table: str, column: str, definition: str) -> None:
    """Bring an existing database forward without dropping stored projects."""
    existing = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}
    if column not in existing:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")


def init_db() -> None:
    conn = get_connection()
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS projects (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            lat REAL NOT NULL,
            lon REAL NOT NULL,
            area_m2 REAL NOT NULL,
            floors INTEGER NOT NULL DEFAULT 4,
            budget REAL NOT NULL,
            service_life_years INTEGER NOT NULL
        )
        """
    )
    _add_column_if_missing(conn, "projects", "floors", "INTEGER NOT NULL DEFAULT 4")
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS climate_cache (
            project_id INTEGER PRIMARY KEY,
            payload TEXT NOT NULL,
            fetched_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    conn.commit()
    conn.close()


def insert_project(data: dict) -> int:
    conn = get_connection()
    cur = conn.execute(
        """
        INSERT INTO projects (name, lat, lon, area_m2, floors, budget, service_life_years)
        VALUES (:name, :lat, :lon, :area_m2, :floors, :budget, :service_life_years)
        """,
        data,
    )
    conn.commit()
    project_id = cur.lastrowid
    conn.close()
    return project_id


def get_project(project_id: int) -> dict | None:
    conn = get_connection()
    row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
    conn.close()
    return dict(row) if row else None


def list_projects() -> list[dict]:
    conn = get_connection()
    rows = conn.execute("SELECT * FROM projects ORDER BY id DESC").fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_cached_climate(project_id: int) -> dict | None:
    conn = get_connection()
    row = conn.execute(
        "SELECT payload FROM climate_cache WHERE project_id = ?", (project_id,)
    ).fetchone()
    conn.close()
    return json.loads(row["payload"]) if row else None


def save_climate(project_id: int, payload: dict) -> None:
    conn = get_connection()
    conn.execute(
        "INSERT OR REPLACE INTO climate_cache (project_id, payload) VALUES (?, ?)",
        (project_id, json.dumps(payload)),
    )
    conn.commit()
    conn.close()
