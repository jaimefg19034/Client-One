"""Tenant-scoped dated opening-hours overrides.

Kept separate from the core operational store so the calendar schema can evolve
without coupling scheduling migrations to call/request persistence.
"""
from __future__ import annotations

import json
import re
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterator


def validate_daily_intervals(value: Any) -> list[dict[str, str]]:
    if not isinstance(value, list):
        raise ValueError("intervals must be a list")
    result: list[dict[str, str]] = []
    previous_end = -1
    for interval in value:
        if not isinstance(interval, dict) or set(interval) != {"start", "end"}:
            raise ValueError("each interval must contain only start and end")
        start, end = interval["start"], interval["end"]
        if not isinstance(start, str) or not isinstance(end, str):
            raise ValueError("interval times must be HH:MM strings")
        if not re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", start) or not re.fullmatch(
            r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", end
        ):
            raise ValueError("interval times must use strict 24-hour HH:MM")
        start_min = int(start[:2]) * 60 + int(start[3:])
        end_min = int(end[:2]) * 60 + int(end[3:])
        if start_min >= end_min or start_min < previous_end:
            raise ValueError("intervals must be ordered, non-overlapping and within one day")
        previous_end = end_min
        result.append({"start": start, "end": end})
    return result


def _iso_date(value: str | date) -> str:
    if isinstance(value, datetime):
        raise ValueError("exception date must be a calendar date")
    try:
        parsed = value if isinstance(value, date) else date.fromisoformat(value)
    except (TypeError, ValueError) as exc:
        raise ValueError("exception date must use YYYY-MM-DD") from exc
    return parsed.isoformat()


class CalendarExceptionStore:
    def __init__(self, database_path: str | Path):
        self.database_path = str(database_path)
        if self.database_path != ":memory:":
            Path(self.database_path).parent.mkdir(parents=True, exist_ok=True)
        self.initialize()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self.database_path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        try:
            yield db
            db.commit()
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()

    def initialize(self) -> None:
        with self._connect() as db:
            db.execute(
                """CREATE TABLE IF NOT EXISTS calendar_exceptions (
                    tenant_id TEXT NOT NULL,
                    exception_date TEXT NOT NULL,
                    intervals_json TEXT NOT NULL,
                    label TEXT,
                    created_by TEXT NOT NULL,
                    updated_by TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (tenant_id, exception_date),
                    FOREIGN KEY (tenant_id) REFERENCES organizations(id) ON DELETE CASCADE
                )"""
            )
            db.execute(
                """CREATE INDEX IF NOT EXISTS idx_calendar_exceptions_tenant_date
                   ON calendar_exceptions(tenant_id, exception_date)"""
            )

    @staticmethod
    def _serialize(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "date": row["exception_date"],
            "intervals": json.loads(row["intervals_json"]),
            "label": row["label"],
            "created_by": row["created_by"],
            "updated_by": row["updated_by"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
            "is_closed": json.loads(row["intervals_json"]) == [],
        }

    def upsert(
        self, tenant_id: str, exception_date: str | date, *,
        intervals: Any, label: str | None, actor_user_id: str,
    ) -> dict[str, Any]:
        day = _iso_date(exception_date)
        normalized = validate_daily_intervals(intervals)
        if label is not None:
            if not isinstance(label, str):
                raise ValueError("label must be text")
            label = label.strip() or None
            if label is not None and len(label) > 160:
                raise ValueError("label must be at most 160 characters")
        if not actor_user_id or len(actor_user_id) > 64:
            raise ValueError("invalid actor")
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT 1 FROM organizations WHERE id=?", (tenant_id,)).fetchone() is None:
                raise LookupError("organization not found")
            db.execute(
                """INSERT INTO calendar_exceptions(
                    tenant_id,exception_date,intervals_json,label,created_by,updated_by,
                    created_at,updated_at
                ) VALUES(?,?,?,?,?,?,?,?)
                ON CONFLICT(tenant_id,exception_date) DO UPDATE SET
                    intervals_json=excluded.intervals_json,
                    label=excluded.label,
                    updated_by=excluded.updated_by,
                    updated_at=excluded.updated_at""",
                (
                    tenant_id, day, json.dumps(normalized, ensure_ascii=False), label,
                    actor_user_id, actor_user_id, now, now,
                ),
            )
            row = db.execute(
                "SELECT * FROM calendar_exceptions WHERE tenant_id=? AND exception_date=?",
                (tenant_id, day),
            ).fetchone()
        return self._serialize(row)

    def list_for_range(
        self, tenant_id: str, date_from: str | date, date_to: str | date,
    ) -> list[dict[str, Any]]:
        start, end = _iso_date(date_from), _iso_date(date_to)
        if end < start or (date.fromisoformat(end) - date.fromisoformat(start)).days > 30:
            raise ValueError("date range must be between 1 and 31 calendar days")
        with self._connect() as db:
            if db.execute("SELECT 1 FROM organizations WHERE id=?", (tenant_id,)).fetchone() is None:
                raise LookupError("organization not found")
            rows = db.execute(
                """SELECT * FROM calendar_exceptions
                   WHERE tenant_id=? AND exception_date BETWEEN ? AND ?
                   ORDER BY exception_date""",
                (tenant_id, start, end),
            ).fetchall()
        return [self._serialize(row) for row in rows]

    def get_occupied_intervals(
        self, tenant_id: str, range_start: datetime, range_end: datetime,
        *, resource_id: str | None = None,
    ) -> list[tuple[datetime, datetime]]:
        """Return occupied intervals tenant-wide or for one resource (including legacy unassigned bookings)."""
        for value in (range_start, range_end):
            if value.tzinfo is None or value.utcoffset() is None:
                raise ValueError("availability boundaries must be timezone-aware")
        start = range_start.astimezone(timezone.utc).isoformat()
        end = range_end.astimezone(timezone.utc).isoformat()
        if end <= start:
            raise ValueError("availability end must be after start")
        with self._connect() as db:
            if db.execute("SELECT 1 FROM organizations WHERE id=?", (tenant_id,)).fetchone() is None:
                raise LookupError("organization not found")
            sql = """SELECT starts_at,ends_at,buffer_before_minutes,buffer_after_minutes
                     FROM appointments
                     WHERE tenant_id=? AND status='scheduled'
                       AND starts_at < ? AND ends_at > ?"""
            params: tuple[Any, ...] = (
                tenant_id,
                (range_end.astimezone(timezone.utc) + timedelta(minutes=240)).isoformat(),
                (range_start.astimezone(timezone.utc) - timedelta(minutes=240)).isoformat(),
            )
            if resource_id is not None:
                # A legacy unassigned booking blocks every resource; an assigned
                # booking blocks only its own resource calendar.
                sql += " AND (resource_id=? OR resource_id IS NULL)"
                params += (resource_id,)
            sql += " ORDER BY starts_at"
            rows = db.execute(sql, params).fetchall()
        return [
            (
                datetime.fromisoformat(row["starts_at"])
                - timedelta(minutes=row["buffer_before_minutes"]),
                datetime.fromisoformat(row["ends_at"])
                + timedelta(minutes=row["buffer_after_minutes"]),
            )
            for row in rows
        ]

    def delete(self, tenant_id: str, exception_date: str | date) -> None:
        day = _iso_date(exception_date)
        with self._connect() as db:
            cursor = db.execute(
                "DELETE FROM calendar_exceptions WHERE tenant_id=? AND exception_date=?",
                (tenant_id, day),
            )
            if cursor.rowcount == 0:
                raise LookupError("calendar exception not found")
