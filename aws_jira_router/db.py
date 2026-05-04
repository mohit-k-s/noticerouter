from __future__ import annotations

import sqlite3
from threading import RLock
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from aws_jira_router.events import HealthEvent


@dataclass(frozen=True)
class JiraMapping:
    jira_issue_key: str


class RouterStore:
    def __init__(self, path: str | Path):
        self.path = str(path)
        self.conn = sqlite3.connect(self.path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.lock = RLock()
        self._init_schema()

    def close(self) -> None:
        with self.lock:
            self.conn.close()

    def _init_schema(self) -> None:
        with self.lock:
            self.conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS events (
                  dedupe_key TEXT PRIMARY KEY,
                  event_arn TEXT NOT NULL,
                  account_id TEXT,
                  resource_id TEXT,
                  service TEXT,
                  category TEXT,
                  actionability TEXT,
                  region TEXT,
                  event_type_code TEXT,
                  description TEXT,
                  start_time TEXT,
                  end_time TEXT,
                  first_seen_at TEXT NOT NULL,
                  last_seen_at TEXT NOT NULL,
                  ignored INTEGER NOT NULL DEFAULT 0,
                  ignore_reason TEXT
                );

                CREATE TABLE IF NOT EXISTS jira_mappings (
                  dedupe_key TEXT PRIMARY KEY,
                  jira_issue_key TEXT NOT NULL,
                  created_at TEXT NOT NULL,
                  updated_at TEXT NOT NULL
                );
                """
            )
            self.conn.commit()

    def record_event(self, event: HealthEvent, ignored: bool, reason: str) -> None:
        now = _now()
        with self.lock:
            self.conn.execute(
                """
                INSERT INTO events (
                  dedupe_key, event_arn, account_id, resource_id, service, category,
                  actionability, region, event_type_code, description, start_time,
                  end_time, first_seen_at, last_seen_at, ignored, ignore_reason
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(dedupe_key) DO UPDATE SET
                  last_seen_at = excluded.last_seen_at,
                  description = excluded.description,
                  start_time = excluded.start_time,
                  end_time = excluded.end_time,
                  ignored = excluded.ignored,
                  ignore_reason = excluded.ignore_reason
                """,
                (
                    event.dedupe_key,
                    event.event_arn,
                    event.account_id,
                    event.resource_id,
                    event.service,
                    event.category,
                    event.actionability,
                    event.region,
                    event.event_type_code,
                    event.description,
                    _iso(event.start_time),
                    _iso(event.end_time),
                    now,
                    now,
                    1 if ignored else 0,
                    reason,
                ),
            )
            self.conn.commit()

    def get_mapping(self, dedupe_key: str) -> JiraMapping | None:
        with self.lock:
            row = self.conn.execute(
                "SELECT jira_issue_key FROM jira_mappings WHERE dedupe_key = ?",
                (dedupe_key,),
            ).fetchone()
        if row is None:
            return None
        return JiraMapping(jira_issue_key=str(row["jira_issue_key"]))

    def save_mapping(self, dedupe_key: str, jira_issue_key: str) -> None:
        now = _now()
        with self.lock:
            self.conn.execute(
                """
                INSERT INTO jira_mappings (dedupe_key, jira_issue_key, created_at, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(dedupe_key) DO UPDATE SET
                  jira_issue_key = excluded.jira_issue_key,
                  updated_at = excluded.updated_at
                """,
                (dedupe_key, jira_issue_key, now, now),
            )
            self.conn.commit()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None
