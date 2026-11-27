from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import List

from radar_afp.models import Incident, ScanRun


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS scan_runs (
    run_id TEXT PRIMARY KEY,
    source_id TEXT NOT NULL,
    afp TEXT NOT NULL,
    source_url TEXT NOT NULL,
    started_at TEXT NOT NULL,
    finished_at TEXT NOT NULL,
    outcome TEXT NOT NULL,
    http_status INTEGER,
    screenshot_path TEXT,
    is_local_test INTEGER NOT NULL DEFAULT 0,
    incidents_count INTEGER NOT NULL DEFAULT 0,
    error_category TEXT,
    error_detail TEXT,
    notes TEXT
);

CREATE TABLE IF NOT EXISTS incidents (
    incident_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    afp TEXT NOT NULL,
    detected_at TEXT NOT NULL,
    published_at TEXT,
    maintenance_start TEXT,
    maintenance_end TEXT,
    affected_services_json TEXT NOT NULL,
    raw_text TEXT NOT NULL,
    source_url TEXT NOT NULL,
    screenshot_path TEXT,
    traspasos_impact TEXT NOT NULL,
    risk_level TEXT NOT NULL,
    status TEXT NOT NULL,
    confidence REAL NOT NULL,
    detection_source TEXT NOT NULL,
    matched_keywords_json TEXT NOT NULL,
    is_local_test INTEGER NOT NULL DEFAULT 0,
    FOREIGN KEY (run_id) REFERENCES scan_runs(run_id)
);
"""


class SQLiteStorage:
    def __init__(self, db_path: Path | str) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.executescript(SCHEMA_SQL)

    def save_scan_run(self, run: ScanRun) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO scan_runs (
                    run_id, source_id, afp, source_url, started_at, finished_at,
                    outcome, http_status, screenshot_path, is_local_test,
                    incidents_count, error_category, error_detail, notes
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run.run_id,
                    run.source_id,
                    run.afp,
                    run.source_url,
                    run.started_at,
                    run.finished_at,
                    run.outcome,
                    run.http_status,
                    run.screenshot_path,
                    int(run.is_local_test),
                    run.incidents_count,
                    run.error_category,
                    run.error_detail,
                    run.notes,
                ),
            )

    def save_incidents(self, incidents: List[Incident]) -> None:
        if not incidents:
            return
        with self._connect() as conn:
            for inc in incidents:
                conn.execute(
                    """
                    INSERT OR REPLACE INTO incidents (
                        incident_id, run_id, afp, detected_at, published_at,
                        maintenance_start, maintenance_end, affected_services_json,
                        raw_text, source_url, screenshot_path, traspasos_impact,
                        risk_level, status, confidence, detection_source,
                        matched_keywords_json, is_local_test
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        inc.incident_id,
                        inc.run_id,
                        inc.afp,
                        inc.detected_at,
                        inc.published_at,
                        inc.maintenance_start,
                        inc.maintenance_end,
                        json.dumps(inc.affected_services, ensure_ascii=False),
                        inc.raw_text,
                        inc.source_url,
                        inc.screenshot_path,
                        inc.traspasos_impact,
                        inc.risk_level,
                        inc.status,
                        inc.confidence,
                        inc.detection_source,
                        json.dumps(inc.matched_keywords, ensure_ascii=False),
                        int(inc.is_local_test),
                    ),
                )

    def list_recent_runs(self, limit: int = 20) -> List[dict]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM scan_runs ORDER BY started_at DESC LIMIT ?", (limit,)
            ).fetchall()
            return [dict(r) for r in rows]

    def list_recent_incidents(self, limit: int = 50) -> List[dict]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM incidents ORDER BY detected_at DESC LIMIT ?", (limit,)
            ).fetchall()
            result = []
            for r in rows:
                d = dict(r)
                d["affected_services"] = json.loads(d.pop("affected_services_json"))
                d["matched_keywords"] = json.loads(d.pop("matched_keywords_json"))
                result.append(d)
            return result
