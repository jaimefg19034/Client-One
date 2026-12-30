"""Tenant-scoped service catalogue used by scheduling and voice intake.

Definitions are soft-deactivated rather than deleted so historical appointments
can retain a stable service reference and audit trail.
"""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator
import uuid


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _id() -> str:
    return str(uuid.uuid4())


def _clean_text(value: Any, field: str, maximum: int, *, required: bool = True) -> str | None:
    if value is None and not required:
        return None
    if not isinstance(value, str):
        raise ValueError(f"{field} must be text")
    value = value.strip()
    if required and not value:
        raise ValueError(f"{field} cannot be blank")
    if len(value) > maximum:
        raise ValueError(f"{field} must be at most {maximum} characters")
    return value or None


def _integer(value: Any, field: str, minimum: int, maximum: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not minimum <= value <= maximum:
        raise ValueError(f"{field} must be between {minimum} and {maximum}")
    return value


class ServiceCatalogStore:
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
                """CREATE TABLE IF NOT EXISTS service_catalog (
                    id TEXT NOT NULL,
                    tenant_id TEXT NOT NULL,
                    name TEXT NOT NULL CHECK(length(trim(name)) BETWEEN 1 AND 120),
                    description TEXT,
                    duration_minutes INTEGER NOT NULL CHECK(duration_minutes BETWEEN 5 AND 720),
                    buffer_before_minutes INTEGER NOT NULL DEFAULT 0
                        CHECK(buffer_before_minutes BETWEEN 0 AND 240),
                    buffer_after_minutes INTEGER NOT NULL DEFAULT 0
                        CHECK(buffer_after_minutes BETWEEN 0 AND 240),
                    active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0,1)),
                    created_by TEXT NOT NULL,
                    updated_by TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (id, tenant_id),
                    FOREIGN KEY (tenant_id) REFERENCES organizations(id) ON DELETE CASCADE
                )"""
            )
            db.execute(
                """CREATE INDEX IF NOT EXISTS idx_service_catalog_tenant_active
                   ON service_catalog(tenant_id, active, name)"""
            )

            # Additive snapshot columns keep existing databases compatible.
            # Appointment buffers are snapshotted at booking time so later edits
            # to a service definition cannot rewrite an existing commitment.
            appointment_columns = {
                row["name"] for row in db.execute("PRAGMA table_info(appointments)")
            }
            if appointment_columns:
                additions = {
                    "service_id": "TEXT",
                    "duration_minutes": "INTEGER",
                    "buffer_before_minutes": "INTEGER NOT NULL DEFAULT 0",
                    "buffer_after_minutes": "INTEGER NOT NULL DEFAULT 0",
                }
                for column, declaration in additions.items():
                    if column not in appointment_columns:
                        db.execute(
                            f"ALTER TABLE appointments ADD COLUMN {column} {declaration}"
                        )
                db.execute(
                    """CREATE INDEX IF NOT EXISTS idx_appointments_tenant_service
                       ON appointments(tenant_id, service_id, status)"""
                )

    @staticmethod
    def _serialize(row: sqlite3.Row) -> dict[str, Any]:
        item = dict(row)
        item["active"] = bool(item["active"])
        return item

    def create(
        self, tenant_id: str, *, name: str, description: str | None,
        duration_minutes: int, buffer_before_minutes: int = 0,
        buffer_after_minutes: int = 0, actor_user_id: str,
    ) -> dict[str, Any]:
        clean_name = _clean_text(name, "name", 120)
        clean_description = _clean_text(description, "description", 1000, required=False)
        duration = _integer(duration_minutes, "duration_minutes", 5, 720)
        before = _integer(buffer_before_minutes, "buffer_before_minutes", 0, 240)
        after = _integer(buffer_after_minutes, "buffer_after_minutes", 0, 240)
        actor = _clean_text(actor_user_id, "actor_user_id", 64)
        service_id, now = _id(), _now()
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT 1 FROM organizations WHERE id=?", (tenant_id,)).fetchone() is None:
                raise LookupError("organization not found")
            db.execute(
                """INSERT INTO service_catalog(
                    id,tenant_id,name,description,duration_minutes,buffer_before_minutes,
                    buffer_after_minutes,active,created_by,updated_by,created_at,updated_at
                ) VALUES(?,?,?,?,?,?,?,1,?,?,?,?)""",
                (service_id, tenant_id, clean_name, clean_description, duration,
                 before, after, actor, actor, now, now),
            )
            row = db.execute(
                "SELECT * FROM service_catalog WHERE id=? AND tenant_id=?",
                (service_id, tenant_id),
            ).fetchone()
        return self._serialize(row)

    def list(self, tenant_id: str, *, active_only: bool = False) -> list[dict[str, Any]]:
        with self._connect() as db:
            if db.execute("SELECT 1 FROM organizations WHERE id=?", (tenant_id,)).fetchone() is None:
                raise LookupError("organization not found")
            sql = "SELECT * FROM service_catalog WHERE tenant_id=?"
            params: list[Any] = [tenant_id]
            if active_only:
                sql += " AND active=1"
            sql += " ORDER BY active DESC,name COLLATE NOCASE,id"
            rows = db.execute(sql, params).fetchall()
        return [self._serialize(row) for row in rows]

    def get(self, tenant_id: str, service_id: str, *, active_only: bool = False) -> dict[str, Any]:
        with self._connect() as db:
            row = db.execute(
                "SELECT * FROM service_catalog WHERE id=? AND tenant_id=?",
                (service_id, tenant_id),
            ).fetchone()
        if row is None or (active_only and not row["active"]):
            raise LookupError("service not found")
        return self._serialize(row)

    def update(
        self, tenant_id: str, service_id: str, *, actor_user_id: str,
        name: str | None = None, description: str | None = None,
        duration_minutes: int | None = None,
        buffer_before_minutes: int | None = None,
        buffer_after_minutes: int | None = None,
        active: bool | None = None,
    ) -> dict[str, Any]:
        changes: dict[str, Any] = {}
        if name is not None:
            changes["name"] = _clean_text(name, "name", 120)
        if description is not None:
            changes["description"] = _clean_text(description, "description", 1000, required=False)
        if duration_minutes is not None:
            changes["duration_minutes"] = _integer(duration_minutes, "duration_minutes", 5, 720)
        if buffer_before_minutes is not None:
            changes["buffer_before_minutes"] = _integer(buffer_before_minutes, "buffer_before_minutes", 0, 240)
        if buffer_after_minutes is not None:
            changes["buffer_after_minutes"] = _integer(buffer_after_minutes, "buffer_after_minutes", 0, 240)
        if active is not None:
            if not isinstance(active, bool):
                raise ValueError("active must be a boolean")
            changes["active"] = int(active)
        actor = _clean_text(actor_user_id, "actor_user_id", 64)
        if not changes:
            return self.get(tenant_id, service_id)
        changes["updated_by"] = actor
        changes["updated_at"] = _now()
        assignments = ",".join(f"{key}=?" for key in changes)
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            cursor = db.execute(
                f"UPDATE service_catalog SET {assignments} WHERE id=? AND tenant_id=?",
                (*changes.values(), service_id, tenant_id),
            )
            if cursor.rowcount == 0:
                raise LookupError("service not found")
            row = db.execute(
                "SELECT * FROM service_catalog WHERE id=? AND tenant_id=?",
                (service_id, tenant_id),
            ).fetchone()
        return self._serialize(row)
