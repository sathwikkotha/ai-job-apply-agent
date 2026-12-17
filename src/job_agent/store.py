"""Dual-backend (PostgreSQL for Render/Neon + SQLite for local) persistence store."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import psycopg


class SeenJobStore:
    def __init__(self, db_path: Path = Path("data/seen_jobs.db"), database_url: str = ""):
        dsn = database_url.strip()
        if dsn.startswith("postgres://"):
            dsn = "postgresql://" + dsn.removeprefix("postgres://")
        self.is_postgres = bool(dsn)
        if self.is_postgres:
            self._conn: Any = psycopg.connect(dsn, autocommit=False)
        else:
            db_path.parent.mkdir(parents=True, exist_ok=True)
            self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._init_schema()

    def _ph(self, count: int = 1) -> str:
        tok = "%s" if self.is_postgres else "?"
        return ", ".join([tok] * count)

    def _sql(self, query: str) -> str:
        return query.replace("?", "%s") if self.is_postgres else query

    def _init_schema(self) -> None:
        id_col = "BIGSERIAL PRIMARY KEY" if self.is_postgres else "INTEGER PRIMARY KEY AUTOINCREMENT"
        stmts = [
            """
            CREATE TABLE IF NOT EXISTS seen_jobs (
                uid TEXT PRIMARY KEY,
                source TEXT NOT NULL,
                title TEXT NOT NULL,
                company TEXT NOT NULL,
                fit_score INTEGER NOT NULL,
                reason TEXT NOT NULL DEFAULT '',
                seen_at TEXT NOT NULL
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS app_settings (
                key TEXT PRIMARY KEY,
                value_json TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """,
            """
            CREATE TABLE IF NOT EXISTS pipeline_runs (
                run_id TEXT PRIMARY KEY,
                started_at TEXT NOT NULL,
                finished_at TEXT NOT NULL,
                date_ist TEXT NOT NULL,
                trigger_kind TEXT NOT NULL,
                status TEXT NOT NULL,
                stats_json TEXT NOT NULL,
                digest_html TEXT NOT NULL DEFAULT '',
                digest_md TEXT NOT NULL DEFAULT '',
                error_text TEXT NOT NULL DEFAULT ''
            )
            """,
            f"""
            CREATE TABLE IF NOT EXISTS run_items (
                id {id_col},
                run_id TEXT NOT NULL,
                uid TEXT NOT NULL,
                category TEXT NOT NULL,
                source TEXT NOT NULL,
                title TEXT NOT NULL,
                company TEXT NOT NULL,
                location TEXT NOT NULL,
                url TEXT NOT NULL,
                apply_url TEXT NOT NULL,
                fit_score INTEGER NOT NULL,
                target_email TEXT NOT NULL DEFAULT '',
                reason TEXT NOT NULL DEFAULT '',
                draft_subject TEXT NOT NULL DEFAULT '',
                draft_body TEXT NOT NULL DEFAULT '',
                career_form_blurb TEXT NOT NULL DEFAULT '',
                draft_created INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            )
            """,
            "CREATE INDEX IF NOT EXISTS idx_run_items_run_id ON run_items(run_id)",
        ]
        cur = self._conn.cursor()
        for stmt in stmts:
            cur.execute(stmt)
        if not self.is_postgres:
            cols = {r[1] for r in cur.execute("PRAGMA table_info(seen_jobs)").fetchall()}
            if "reason" not in cols:
                cur.execute("ALTER TABLE seen_jobs ADD COLUMN reason TEXT NOT NULL DEFAULT ''")
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()

    def has_seen(self, uid: str) -> bool:
        cur = self._conn.cursor()
        cur.execute(self._sql("SELECT 1 FROM seen_jobs WHERE uid = ?"), (uid,))
        return cur.fetchone() is not None

    def load_seen_uids(self) -> set[str]:
        cur = self._conn.cursor()
        cur.execute("SELECT uid FROM seen_jobs")
        return {str(row[0]) for row in cur.fetchall()}

    def mark_seen(self, uid: str, source: str, title: str, company: str, fit_score: int, reason: str = "") -> None:
        now_iso = datetime.now(timezone.utc).isoformat()
        cur = self._conn.cursor()
        if self.is_postgres:
            cur.execute(
                """
                INSERT INTO seen_jobs (uid, source, title, company, fit_score, reason, seen_at)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (uid) DO UPDATE SET
                    fit_score = EXCLUDED.fit_score,
                    reason = EXCLUDED.reason,
                    seen_at = EXCLUDED.seen_at
                """,
                (uid, source, title, company, fit_score, reason, now_iso),
            )
        else:
            cur.execute(
                """
                INSERT OR REPLACE INTO seen_jobs (uid, source, title, company, fit_score, reason, seen_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (uid, source, title, company, fit_score, reason, now_iso),
            )
        self._conn.commit()

    def get_setting(self, key: str, default: Any = None) -> Any:
        cur = self._conn.cursor()
        cur.execute(self._sql("SELECT value_json FROM app_settings WHERE key = ?"), (key,))
        row = cur.fetchone()
        if not row:
            return default
        try:
            return json.loads(row[0])
        except ValueError:
            return default

    def set_setting(self, key: str, value: Any) -> None:
        now_iso = datetime.now(timezone.utc).isoformat()
        payload = json.dumps(value)
        cur = self._conn.cursor()
        if self.is_postgres:
            cur.execute(
                """
                INSERT INTO app_settings (key, value_json, updated_at)
                VALUES (%s, %s, %s)
                ON CONFLICT (key) DO UPDATE SET
                    value_json = EXCLUDED.value_json,
                    updated_at = EXCLUDED.updated_at
                """,
                (key, payload, now_iso),
            )
        else:
            cur.execute(
                "INSERT OR REPLACE INTO app_settings (key, value_json, updated_at) VALUES (?, ?, ?)",
                (key, payload, now_iso),
            )
        self._conn.commit()

    def get_all_settings(self) -> dict[str, Any]:
        cur = self._conn.cursor()
        cur.execute("SELECT key, value_json FROM app_settings")
        out: dict[str, Any] = {}
        for k, raw in cur.fetchall():
            try:
                out[str(k)] = json.loads(raw)
            except ValueError:
                continue
        return out

    def save_run(
        self,
        run_id: str,
        started_at: str,
        finished_at: str,
        date_ist: str,
        trigger_kind: str,
        status: str,
        stats: dict[str, Any],
        digest_html: str = "",
        digest_md: str = "",
        error_text: str = "",
    ) -> None:
        stats_json = json.dumps(stats)
        cur = self._conn.cursor()
        if self.is_postgres:
            cur.execute(
                """
                INSERT INTO pipeline_runs (
                    run_id, started_at, finished_at, date_ist, trigger_kind,
                    status, stats_json, digest_html, digest_md, error_text
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (run_id) DO UPDATE SET
                    finished_at = EXCLUDED.finished_at,
                    status = EXCLUDED.status,
                    stats_json = EXCLUDED.stats_json,
                    digest_html = EXCLUDED.digest_html,
                    digest_md = EXCLUDED.digest_md,
                    error_text = EXCLUDED.error_text
                """,
                (
                    run_id,
                    started_at,
                    finished_at,
                    date_ist,
                    trigger_kind,
                    status,
                    stats_json,
                    digest_html,
                    digest_md,
                    error_text,
                ),
            )
        else:
            cur.execute(
                """
                INSERT OR REPLACE INTO pipeline_runs (
                    run_id, started_at, finished_at, date_ist, trigger_kind,
                    status, stats_json, digest_html, digest_md, error_text
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    started_at,
                    finished_at,
                    date_ist,
                    trigger_kind,
                    status,
                    stats_json,
                    digest_html,
                    digest_md,
                    error_text,
                ),
            )
        self._conn.commit()

    def save_run_items(self, run_id: str, items: list[dict[str, Any]]) -> None:
        now_iso = datetime.now(timezone.utc).isoformat()
        cur = self._conn.cursor()
        cur.execute(self._sql("DELETE FROM run_items WHERE run_id = ?"), (run_id,))
        for item in items:
            cur.execute(
                self._sql(
                    """
                    INSERT INTO run_items (
                        run_id, uid, category, source, title, company, location, url, apply_url,
                        fit_score, target_email, reason, draft_subject, draft_body,
                        career_form_blurb, draft_created, created_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """
                ),
                (
                    run_id,
                    str(item.get("uid") or ""),
                    str(item.get("category") or ""),
                    str(item.get("source") or ""),
                    str(item.get("title") or ""),
                    str(item.get("company") or ""),
                    str(item.get("location") or ""),
                    str(item.get("url") or ""),
                    str(item.get("apply_url") or ""),
                    int(item.get("fit_score") or 0),
                    str(item.get("target_email") or ""),
                    str(item.get("reason") or ""),
                    str(item.get("draft_subject") or ""),
                    str(item.get("draft_body") or ""),
                    str(item.get("career_form_blurb") or ""),
                    1 if item.get("draft_created") else 0,
                    now_iso,
                ),
            )
        self._conn.commit()

    def list_runs(self, limit: int = 20) -> list[dict[str, Any]]:
        cur = self._conn.cursor()
        cur.execute(
            self._sql(
                """
                SELECT run_id, started_at, finished_at, date_ist, trigger_kind, status, stats_json, error_text
                FROM pipeline_runs
                ORDER BY started_at DESC
                LIMIT ?
                """
            ),
            (limit,),
        )
        out: list[dict[str, Any]] = []
        for row in cur.fetchall():
            out.append(
                {
                    "run_id": row[0],
                    "started_at": row[1],
                    "finished_at": row[2],
                    "date_ist": row[3],
                    "trigger_kind": row[4],
                    "status": row[5],
                    "stats": json.loads(row[6]) if row[6] else {},
                    "error_text": row[7] or "",
                }
            )
        return out

    def get_run(self, run_id: str) -> dict[str, Any] | None:
        cur = self._conn.cursor()
        cur.execute(
            self._sql(
                """
                SELECT run_id, started_at, finished_at, date_ist, trigger_kind, status,
                       stats_json, digest_html, digest_md, error_text
                FROM pipeline_runs
                WHERE run_id = ?
                """
            ),
            (run_id,),
        )
        row = cur.fetchone()
        if not row:
            return None
        return {
            "run_id": row[0],
            "started_at": row[1],
            "finished_at": row[2],
            "date_ist": row[3],
            "trigger_kind": row[4],
            "status": row[5],
            "stats": json.loads(row[6]) if row[6] else {},
            "digest_html": row[7] or "",
            "digest_md": row[8] or "",
            "error_text": row[9] or "",
        }

    def get_latest_run(self) -> dict[str, Any] | None:
        runs = self.list_runs(limit=1)
        return self.get_run(runs[0]["run_id"]) if runs else None

    def list_run_items(self, run_id: str) -> list[dict[str, Any]]:
        cur = self._conn.cursor()
        cur.execute(
            self._sql(
                """
                SELECT uid, category, source, title, company, location, url, apply_url,
                       fit_score, target_email, reason, draft_subject, draft_body,
                       career_form_blurb, draft_created
                FROM run_items
                WHERE run_id = ?
                ORDER BY fit_score DESC, id ASC
                """
            ),
            (run_id,),
        )
        out: list[dict[str, Any]] = []
        for row in cur.fetchall():
            out.append(
                {
                    "uid": row[0],
                    "category": row[1],
                    "source": row[2],
                    "title": row[3],
                    "company": row[4],
                    "location": row[5],
                    "url": row[6],
                    "apply_url": row[7],
                    "fit_score": row[8],
                    "target_email": row[9],
                    "reason": row[10],
                    "draft_subject": row[11],
                    "draft_body": row[12],
                    "career_form_blurb": row[13],
                    "draft_created": bool(row[14]),
                }
            )
        return out

    def has_scheduled_run_for_date(self, date_ist: str) -> bool:
        cur = self._conn.cursor()
        cur.execute(
            self._sql(
                """
                SELECT 1 FROM pipeline_runs
                WHERE date_ist = ? AND trigger_kind = 'scheduled' AND status = 'completed'
                LIMIT 1
                """
            ),
            (date_ist,),
        )
        return cur.fetchone() is not None
