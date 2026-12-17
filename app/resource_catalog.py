"""Tenant-scoped schedulable resources (technicians, rooms, vehicles and capacity units).

This catalogue is deliberately separate from appointment assignment: it establishes
safe resource identity and service eligibility before resource-aware booking is enabled.
"""
from __future__ import annotations

import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

RESOURCE_KINDS = {"technician", "room", "vehicle", "equipment", "capacity"}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _id() -> str:
    return str(uuid.uuid4())


def _text(value: Any, field: str, limit: int, *, optional: bool = False) -> str | None:
    if value is None and optional:
        return None
    if not isinstance(value, str):
        raise ValueError(f"{field} must be text")
    value = value.strip()
    if not value and not optional:
        raise ValueError(f"{field} cannot be blank")
    if len(value) > limit:
        raise ValueError(f"{field} must be at most {limit} characters")
    return value or None


class ResourceCatalogStore:
    """Small SQLite adapter following the same tenant boundary as service catalogue."""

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
                """CREATE TABLE IF NOT EXISTS schedulable_resources (
                    id TEXT NOT NULL,
                    tenant_id TEXT NOT NULL,
                    name TEXT NOT NULL CHECK(length(trim(name)) BETWEEN 1 AND 120),
                    kind TEXT NOT NULL CHECK(kind IN
                        ('technician','room','vehicle','equipment','capacity')),
                    description TEXT,
                    active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0,1)),
                    created_by TEXT NOT NULL,
                    updated_by TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY(id, tenant_id),
                    FOREIGN KEY(tenant_id) REFERENCES organizations(id) ON DELETE CASCADE
                )"""
            )
            db.execute(
                """CREATE INDEX IF NOT EXISTS idx_schedulable_resources_tenant
                   ON schedulable_resources(tenant_id, active, kind, name)"""
            )
            db.execute(
                """CREATE TABLE IF NOT EXISTS service_resource_eligibility (
                    tenant_id TEXT NOT NULL,
                    service_id TEXT NOT NULL,
                    resource_id TEXT NOT NULL,
                    created_by TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    PRIMARY KEY(tenant_id, service_id, resource_id),
                    FOREIGN KEY(service_id, tenant_id)
                        REFERENCES service_catalog(id, tenant_id) ON DELETE CASCADE,
                    FOREIGN KEY(resource_id, tenant_id)
                        REFERENCES schedulable_resources(id, tenant_id) ON DELETE CASCADE
                )"""
            )
            db.execute(
                """CREATE INDEX IF NOT EXISTS idx_service_resource_resource
                   ON service_resource_eligibility(tenant_id, resource_id)"""
            )

    @staticmethod
    def _serialize(row: sqlite3.Row) -> dict[str, Any]:
        item = dict(row)
        item["active"] = bool(item["active"])
        return item

    def create(
        self, tenant_id: str, *, name: str, kind: str,
        description: str | None = None, actor_user_id: str,
    ) -> dict[str, Any]:
        clean_name = _text(name, "name", 120)
        clean_kind = _text(kind, "kind", 24)
        if clean_kind not in RESOURCE_KINDS:
            raise ValueError("unsupported resource kind")
        clean_description = _text(description, "description", 1000, optional=True)
        actor = _text(actor_user_id, "actor_user_id", 64)
        resource_id, now = _id(), _now()
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT 1 FROM organizations WHERE id=?", (tenant_id,)).fetchone() is None:
                raise LookupError("organization not found")
            db.execute(
                """INSERT INTO schedulable_resources(
                    id,tenant_id,name,kind,description,active,created_by,updated_by,
                    created_at,updated_at
                ) VALUES(?,?,?,?,?,1,?,?,?,?)""",
                (resource_id, tenant_id, clean_name, clean_kind, clean_description,
                 actor, actor, now, now),
            )
            row = db.execute(
                "SELECT * FROM schedulable_resources WHERE id=? AND tenant_id=?",
                (resource_id, tenant_id),
            ).fetchone()
        return self._serialize(row)

    def list(
        self, tenant_id: str, *, kind: str | None = None,
        active_only: bool = False,
    ) -> list[dict[str, Any]]:
        if kind is not None and kind not in RESOURCE_KINDS:
            raise ValueError("unsupported resource kind")
        clauses, params = ["tenant_id=?"], [tenant_id]
        if kind is not None:
            clauses.append("kind=?")
            params.append(kind)
        if active_only:
            clauses.append("active=1")
        with self._connect() as db:
            if db.execute("SELECT 1 FROM organizations WHERE id=?", (tenant_id,)).fetchone() is None:
                raise LookupError("organization not found")
            rows = db.execute(
                f"SELECT * FROM schedulable_resources WHERE {' AND '.join(clauses)} "
                "ORDER BY active DESC,kind,name COLLATE NOCASE,id", params,
            ).fetchall()
        return [self._serialize(row) for row in rows]

    def update(
        self, tenant_id: str, resource_id: str, *, actor_user_id: str,
        name: str | None = None, kind: str | None = None,
        description: str | None = None, active: bool | None = None,
    ) -> dict[str, Any]:
        changes: dict[str, Any] = {}
        if name is not None:
            changes["name"] = _text(name, "name", 120)
        if kind is not None:
            clean_kind = _text(kind, "kind", 24)
            if clean_kind not in RESOURCE_KINDS:
                raise ValueError("unsupported resource kind")
            changes["kind"] = clean_kind
        if description is not None:
            changes["description"] = _text(description, "description", 1000, optional=True)
        if active is not None:
            if not isinstance(active, bool):
                raise ValueError("active must be a boolean")
            changes["active"] = int(active)
        if not changes:
            return self.get(tenant_id, resource_id)
        changes["updated_by"] = _text(actor_user_id, "actor_user_id", 64)
        changes["updated_at"] = _now()
        assignments = ",".join(f"{key}=?" for key in changes)
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            cursor = db.execute(
                f"UPDATE schedulable_resources SET {assignments} WHERE id=? AND tenant_id=?",
                (*changes.values(), resource_id, tenant_id),
            )
            if cursor.rowcount == 0:
                raise LookupError("resource not found")
            row = db.execute(
                "SELECT * FROM schedulable_resources WHERE id=? AND tenant_id=?",
                (resource_id, tenant_id),
            ).fetchone()
        return self._serialize(row)

    def get(self, tenant_id: str, resource_id: str, *, active_only: bool = False) -> dict[str, Any]:
        with self._connect() as db:
            row = db.execute(
                "SELECT * FROM schedulable_resources WHERE id=? AND tenant_id=?",
                (resource_id, tenant_id),
            ).fetchone()
        if row is None or (active_only and not row["active"]):
            raise LookupError("resource not found")
        return self._serialize(row)

    def set_service_resources(
        self, tenant_id: str, service_id: str, resource_ids: list[str], *,
        actor_user_id: str,
    ) -> list[str]:
        if not isinstance(resource_ids, list) or len(resource_ids) > 100:
            raise ValueError("resource_ids must be a list of at most 100 items")
        if any(not isinstance(value, str) or not value.strip() for value in resource_ids):
            raise ValueError("resource_ids must contain non-empty strings")
        normalized = [value.strip() for value in resource_ids]
        if len(set(normalized)) != len(normalized):
            raise ValueError("resource_ids must be unique")
        actor = _text(actor_user_id, "actor_user_id", 64)
        now = _now()
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            service = db.execute(
                "SELECT 1 FROM service_catalog WHERE id=? AND tenant_id=?",
                (service_id, tenant_id),
            ).fetchone()
            if service is None:
                raise LookupError("service not found")
            if normalized:
                placeholders = ",".join("?" for _ in normalized)
                rows = db.execute(
                    f"SELECT id FROM schedulable_resources WHERE tenant_id=? "
                    f"AND active=1 AND id IN ({placeholders})",
                    (tenant_id, *normalized),
                ).fetchall()
                if {row["id"] for row in rows} != set(normalized):
                    raise LookupError("one or more active resources not found")
            db.execute(
                "DELETE FROM service_resource_eligibility WHERE tenant_id=? AND service_id=?",
                (tenant_id, service_id),
            )
            db.executemany(
                """INSERT INTO service_resource_eligibility(
                    tenant_id,service_id,resource_id,created_by,created_at
                ) VALUES(?,?,?,?,?)""",
                [(tenant_id, service_id, resource_id, actor, now) for resource_id in normalized],
            )
        return normalized

    def eligible_for_service(
        self, tenant_id: str, service_id: str, *, active_only: bool = True,
    ) -> list[dict[str, Any]]:
        with self._connect() as db:
            service = db.execute(
                "SELECT 1 FROM service_catalog WHERE id=? AND tenant_id=?",
                (service_id, tenant_id),
            ).fetchone()
            if service is None:
                raise LookupError("service not found")
            assigned = db.execute(
                """SELECT COUNT(*) AS total FROM service_resource_eligibility
                   WHERE tenant_id=? AND service_id=?""",
                (tenant_id, service_id),
            ).fetchone()["total"]
            # No explicit mapping means the service is not resource-restricted yet:
            # every active tenant resource remains eligible for backwards compatibility.
            if assigned:
                sql = """SELECT r.* FROM schedulable_resources r
                         JOIN service_resource_eligibility e
                           ON e.resource_id=r.id AND e.tenant_id=r.tenant_id
                         WHERE e.tenant_id=? AND e.service_id=?"""
                params: tuple[Any, ...] = (tenant_id, service_id)
            else:
                sql = "SELECT r.* FROM schedulable_resources r WHERE r.tenant_id=? AND r.kind='technician'"
                params = (tenant_id,)
            if active_only:
                sql += " AND r.active=1"
            sql += " ORDER BY r.kind,r.name COLLATE NOCASE,r.id"
            rows = db.execute(sql, params).fetchall()
        return [self._serialize(row) for row in rows]
