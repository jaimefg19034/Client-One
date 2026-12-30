"""Tenant-scoped persistence for Client One.

SQLite is a zero-cost local-development adapter, not the intended production database.
All business queries require an explicit tenant_id. Private tenant routes resolve the
caller from a server-side session and verify membership and role before data access.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import re
import secrets
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterator
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from urllib.parse import urlsplit


class NotFoundError(LookupError):
    """Raised when a record does not exist inside the requested tenant."""


class ConflictError(ValueError):
    """Raised when a state transition or idempotency constraint conflicts."""


class AuthenticationError(ValueError):
    """Raised when credentials or a session are invalid."""


MAX_AGENT_REQUESTS_PER_CALL = 10

WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")


def validate_opening_hours(value: Any) -> dict[str, list[dict[str, str]]]:
    """Validate weekly local opening intervals; timezone conversion happens at scheduling time."""
    if not isinstance(value, dict) or set(value) != set(WEEKDAYS):
        raise ValueError("opening_hours must contain exactly the seven weekday keys")
    normalized: dict[str, list[dict[str, str]]] = {}
    for day in WEEKDAYS:
        intervals = value[day]
        if not isinstance(intervals, list):
            raise ValueError(f"opening_hours.{day} must be a list")
        clean: list[dict[str, str]] = []
        previous_end = -1
        for interval in intervals:
            if not isinstance(interval, dict) or set(interval) != {"start", "end"}:
                raise ValueError(f"opening_hours.{day} intervals require start and end")
            start, end = interval["start"], interval["end"]
            if not isinstance(start, str) or not isinstance(end, str):
                raise ValueError("opening hours must use HH:MM strings")
            if not re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", start) or not re.fullmatch(
                r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", end
            ):
                raise ValueError("opening hours must use strict 24-hour HH:MM")
            start_min = int(start[:2]) * 60 + int(start[3:])
            end_min = int(end[:2]) * 60 + int(end[3:])
            if start_min >= end_min:
                raise ValueError("opening interval start must be before end")
            if start_min < previous_end:
                raise ValueError("opening intervals must be sorted and non-overlapping")
            previous_end = end_min
            clean.append({"start": start, "end": end})
        normalized[day] = clean
    return normalized


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _id() -> str:
    return str(uuid.uuid4())


class ClientOneStore:
    def __init__(self, database_path: str | Path):
        self.database_path = str(database_path)
        if self.database_path != ":memory:":
            Path(self.database_path).parent.mkdir(parents=True, exist_ok=True)
        self.initialize()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.database_path, timeout=10)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def initialize(self) -> None:
        with self._connect() as db:
            db.executescript(
                """
                CREATE TABLE IF NOT EXISTS organizations (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL CHECK(length(trim(name)) BETWEEN 1 AND 160),
                    slug TEXT NOT NULL UNIQUE CHECK(length(trim(slug)) BETWEEN 1 AND 80),
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS users (
                    id TEXT PRIMARY KEY,
                    email TEXT NOT NULL UNIQUE,
                    password_hash TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS memberships (
                    user_id TEXT NOT NULL,
                    tenant_id TEXT NOT NULL,
                    role TEXT NOT NULL CHECK(role IN ('owner','admin','operator','viewer')),
                    created_at TEXT NOT NULL,
                    PRIMARY KEY (user_id, tenant_id),
                    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
                    FOREIGN KEY (tenant_id) REFERENCES organizations(id) ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS idx_memberships_tenant
                    ON memberships(tenant_id, user_id);

                CREATE TABLE IF NOT EXISTS auth_sessions (
                    id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    token_hash TEXT NOT NULL UNIQUE,
                    created_at TEXT NOT NULL,
                    expires_at TEXT NOT NULL,
                    revoked_at TEXT,
                    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS idx_auth_sessions_user
                    ON auth_sessions(user_id, expires_at);

                CREATE TABLE IF NOT EXISTS account_action_tokens (
                    id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    purpose TEXT NOT NULL CHECK(purpose IN ('email_verification','password_reset')),
                    token_hash TEXT NOT NULL UNIQUE,
                    created_at TEXT NOT NULL,
                    expires_at TEXT NOT NULL,
                    consumed_at TEXT,
                    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS idx_account_action_tokens_user
                    ON account_action_tokens(user_id, purpose, expires_at);
                CREATE TABLE IF NOT EXISTS auth_rate_limit_buckets (
                    bucket_hash TEXT PRIMARY KEY,
                    window_started_at TEXT NOT NULL,
                    attempts INTEGER NOT NULL CHECK(attempts >= 0),
                    blocked_until TEXT,
                    updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_auth_rate_limit_updated
                    ON auth_rate_limit_buckets(updated_at);

                CREATE TABLE IF NOT EXISTS business_profiles (
                    tenant_id TEXT PRIMARY KEY,
                    sector TEXT NOT NULL DEFAULT 'general',
                    language TEXT NOT NULL DEFAULT 'es-ES',
                    timezone TEXT NOT NULL DEFAULT 'Europe/Madrid',
                    tone TEXT NOT NULL DEFAULT 'profesional y cercano',
                    assistant_name TEXT NOT NULL DEFAULT 'Alex',
                    greeting TEXT NOT NULL DEFAULT '',
                    special_instructions TEXT NOT NULL DEFAULT '',
                    after_hours_message TEXT NOT NULL DEFAULT '',
                    public_phone TEXT,
                    public_address TEXT NOT NULL DEFAULT '',
                    public_email TEXT NOT NULL DEFAULT '',
                    website TEXT NOT NULL DEFAULT '',
                    service_area TEXT NOT NULL DEFAULT '',
                    opening_hours_json TEXT NOT NULL DEFAULT '{}',
                    services_json TEXT NOT NULL DEFAULT '[]',
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY (tenant_id) REFERENCES organizations(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS contacts (
                    id TEXT NOT NULL,
                    tenant_id TEXT NOT NULL,
                    display_name TEXT,
                    phone TEXT,
                    email TEXT,
                    created_at TEXT NOT NULL,
                    PRIMARY KEY (id, tenant_id),
                    FOREIGN KEY (tenant_id) REFERENCES organizations(id) ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS idx_contacts_tenant_phone
                    ON contacts(tenant_id, phone);

                -- WhatsApp numbers are bound to exactly one tenant only after
                -- an administrator completes the provider-side verification.
                CREATE TABLE IF NOT EXISTS whatsapp_phone_bindings (
                    phone_number_id TEXT PRIMARY KEY,
                    tenant_id TEXT NOT NULL,
                    display_phone_number TEXT,
                    status TEXT NOT NULL DEFAULT 'active'
                        CHECK(status IN ('active','disabled')),
                    verified_at TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY (tenant_id) REFERENCES organizations(id) ON DELETE CASCADE,
                    UNIQUE (phone_number_id, tenant_id)
                );
                CREATE INDEX IF NOT EXISTS idx_whatsapp_bindings_tenant
                    ON whatsapp_phone_bindings(tenant_id, status);

                CREATE TABLE IF NOT EXISTS whatsapp_conversations (
                    id TEXT NOT NULL,
                    tenant_id TEXT NOT NULL,
                    phone_number_id TEXT NOT NULL,
                    contact_id TEXT,
                    customer_wa_id TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'open'
                        CHECK(status IN ('open','closed')),
                    last_message_at TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (id, tenant_id),
                    UNIQUE (tenant_id, phone_number_id, customer_wa_id),
                    FOREIGN KEY (tenant_id) REFERENCES organizations(id) ON DELETE CASCADE,
                    FOREIGN KEY (phone_number_id) REFERENCES whatsapp_phone_bindings(phone_number_id),
                    FOREIGN KEY (contact_id, tenant_id) REFERENCES contacts(id, tenant_id)
                );
                CREATE INDEX IF NOT EXISTS idx_whatsapp_conversations_inbox
                    ON whatsapp_conversations(tenant_id, status, last_message_at DESC);

                CREATE TABLE IF NOT EXISTS whatsapp_messages (
                    id TEXT NOT NULL,
                    tenant_id TEXT NOT NULL,
                    conversation_id TEXT NOT NULL,
                    provider_message_id TEXT NOT NULL,
                    direction TEXT NOT NULL CHECK(direction IN ('inbound','outbound')),
                    message_type TEXT NOT NULL,
                    text_body TEXT,
                    media_id TEXT,
                    media_mime_type TEXT,
                    media_filename TEXT,
                    delivery_status TEXT NOT NULL DEFAULT 'received'
                        CHECK(delivery_status IN ('received','queued','sent','delivered','read','failed')),
                    provider_timestamp INTEGER NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (id, tenant_id),
                    UNIQUE (tenant_id, provider_message_id),
                    FOREIGN KEY (conversation_id, tenant_id)
                        REFERENCES whatsapp_conversations(id, tenant_id) ON DELETE CASCADE,
                    CHECK(length(provider_message_id) BETWEEN 1 AND 256),
                    CHECK(text_body IS NULL OR length(text_body) <= 4096),
                    CHECK(media_id IS NULL OR length(media_id) <= 256),
                    CHECK(media_filename IS NULL OR length(media_filename) <= 255)
                );
                CREATE INDEX IF NOT EXISTS idx_whatsapp_messages_conversation
                    ON whatsapp_messages(tenant_id, conversation_id, provider_timestamp, created_at);

                CREATE TABLE IF NOT EXISTS whatsapp_webhook_events (
                    id TEXT PRIMARY KEY,
                    tenant_id TEXT NOT NULL,
                    phone_number_id TEXT NOT NULL,
                    event_key TEXT NOT NULL,
                    event_type TEXT NOT NULL CHECK(event_type IN ('message','status')),
                    provider_message_id TEXT NOT NULL,
                    processing_status TEXT NOT NULL DEFAULT 'processed'
                        CHECK(processing_status IN ('processed','ignored')),
                    received_at TEXT NOT NULL,
                    UNIQUE (tenant_id, event_key),
                    FOREIGN KEY (tenant_id) REFERENCES organizations(id) ON DELETE CASCADE,
                    FOREIGN KEY (phone_number_id) REFERENCES whatsapp_phone_bindings(phone_number_id)
                );
                CREATE INDEX IF NOT EXISTS idx_whatsapp_webhook_received
                    ON whatsapp_webhook_events(received_at);

                CREATE TRIGGER IF NOT EXISTS trg_whatsapp_conversation_binding_insert
                BEFORE INSERT ON whatsapp_conversations
                WHEN NOT EXISTS (
                    SELECT 1 FROM whatsapp_phone_bindings
                    WHERE phone_number_id=NEW.phone_number_id
                      AND tenant_id=NEW.tenant_id
                )
                BEGIN
                    SELECT RAISE(ABORT, 'WhatsApp phone binding must belong to same tenant');
                END;

                CREATE TRIGGER IF NOT EXISTS trg_whatsapp_conversation_binding_update
                BEFORE UPDATE OF phone_number_id, tenant_id ON whatsapp_conversations
                WHEN NOT EXISTS (
                    SELECT 1 FROM whatsapp_phone_bindings
                    WHERE phone_number_id=NEW.phone_number_id
                      AND tenant_id=NEW.tenant_id
                )
                BEGIN
                    SELECT RAISE(ABORT, 'WhatsApp phone binding must belong to same tenant');
                END;

                CREATE TRIGGER IF NOT EXISTS trg_whatsapp_event_binding_insert
                BEFORE INSERT ON whatsapp_webhook_events
                WHEN NOT EXISTS (
                    SELECT 1 FROM whatsapp_phone_bindings
                    WHERE phone_number_id=NEW.phone_number_id
                      AND tenant_id=NEW.tenant_id
                )
                BEGIN
                    SELECT RAISE(ABORT, 'WhatsApp event binding must belong to same tenant');
                END;

                CREATE TABLE IF NOT EXISTS calls (
                    id TEXT NOT NULL,
                    tenant_id TEXT NOT NULL,
                    livekit_room_id TEXT,
                    started_at TEXT NOT NULL,
                    ended_at TEXT,
                    outcome TEXT NOT NULL DEFAULT 'in_progress'
                        CHECK(outcome IN ('in_progress','completed','missed','failed')),
                    summary TEXT,
                    created_at TEXT NOT NULL,
                    PRIMARY KEY (id, tenant_id),
                    UNIQUE (tenant_id, livekit_room_id),
                    FOREIGN KEY (tenant_id) REFERENCES organizations(id) ON DELETE CASCADE
                );

                -- A LiveKit room name is globally unique in this application.
                -- The mapping is created by the trusted backend before dispatch.
                CREATE TABLE IF NOT EXISTS livekit_room_bindings (
                    room_name TEXT PRIMARY KEY,
                    tenant_id TEXT NOT NULL,
                    call_id TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE (tenant_id, call_id),
                    FOREIGN KEY (call_id, tenant_id)
                        REFERENCES calls(id, tenant_id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS livekit_webhook_events (
                    event_id TEXT PRIMARY KEY,
                    event_type TEXT NOT NULL,
                    room_name TEXT,
                    processing_status TEXT NOT NULL
                        CHECK(processing_status IN ('processed','unknown_room','ignored')),
                    received_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_livekit_webhook_received
                    ON livekit_webhook_events(received_at);

                -- Short-lived replay protection for signed agent-to-API requests.
                CREATE TABLE IF NOT EXISTS agent_api_nonces (
                    nonce TEXT PRIMARY KEY,
                    expires_at TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_agent_api_nonces_expiry
                    ON agent_api_nonces(expires_at);

                CREATE TABLE IF NOT EXISTS service_requests (
                    id TEXT NOT NULL,
                    tenant_id TEXT NOT NULL,
                    contact_id TEXT,
                    call_id TEXT,
                    idempotency_key TEXT,
                    category TEXT NOT NULL,
                    description TEXT NOT NULL,
                    urgency TEXT NOT NULL DEFAULT 'normal'
                        CHECK(urgency IN ('low','normal','high','emergency')),
                    status TEXT NOT NULL DEFAULT 'new'
                        CHECK(status IN ('new','in_progress','waiting','resolved','cancelled')),
                    preferred_contact_time TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (id, tenant_id),
                    UNIQUE (tenant_id, idempotency_key),
                    FOREIGN KEY (tenant_id) REFERENCES organizations(id) ON DELETE CASCADE,
                    FOREIGN KEY (contact_id, tenant_id)
                        REFERENCES contacts(id, tenant_id),
                    FOREIGN KEY (call_id, tenant_id)
                        REFERENCES calls(id, tenant_id)
                );
                CREATE INDEX IF NOT EXISTS idx_requests_tenant_status_created
                    ON service_requests(tenant_id, status, created_at DESC);

                CREATE TABLE IF NOT EXISTS appointments (
                    id TEXT NOT NULL,
                    tenant_id TEXT NOT NULL,
                    contact_id TEXT,
                    call_id TEXT,
                    idempotency_key TEXT,
                    service_name TEXT NOT NULL,
                    service_id TEXT,
                    resource_id TEXT,
                    duration_minutes INTEGER,
                    buffer_before_minutes INTEGER NOT NULL DEFAULT 0,
                    buffer_after_minutes INTEGER NOT NULL DEFAULT 0,
                    notes TEXT,
                    starts_at TEXT NOT NULL,
                    ends_at TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'scheduled'
                        CHECK(status IN ('scheduled','cancelled','completed')),
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (id, tenant_id),
                    UNIQUE (tenant_id, idempotency_key),
                    FOREIGN KEY (tenant_id) REFERENCES organizations(id) ON DELETE CASCADE,
                    FOREIGN KEY (contact_id, tenant_id)
                        REFERENCES contacts(id, tenant_id),
                    FOREIGN KEY (call_id, tenant_id)
                        REFERENCES calls(id, tenant_id),
                    CHECK(ends_at > starts_at)
                );
                CREATE INDEX IF NOT EXISTS idx_appointments_tenant_start
                    ON appointments(tenant_id, status, starts_at);

                -- Transactional outbox: integrations consume events only after a
                -- business transaction has committed. Payloads intentionally avoid PII.
                CREATE TABLE IF NOT EXISTS livekit_tool_events (
                id TEXT PRIMARY KEY,
                tenant_id TEXT NOT NULL,
                call_id TEXT NOT NULL,
                tool_name TEXT NOT NULL,
                outcome TEXT NOT NULL,
                summary_json TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL,
                FOREIGN KEY (call_id, tenant_id) REFERENCES calls(id, tenant_id)
                    ON DELETE CASCADE
            );
            CREATE INDEX IF NOT EXISTS idx_livekit_tool_events_call
                ON livekit_tool_events(tenant_id, call_id, created_at);
            CREATE TABLE IF NOT EXISTS automation_events (
                    id TEXT NOT NULL,
                    tenant_id TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    idempotency_key TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending'
                        CHECK(status IN ('pending','processing','delivered','failed')),
                    attempts INTEGER NOT NULL DEFAULT 0 CHECK(attempts >= 0),
                    last_error TEXT,
                    delivery_ref TEXT,
                    locked_at TEXT,
                    available_at TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (id, tenant_id),
                    UNIQUE (tenant_id, idempotency_key),
                    FOREIGN KEY (tenant_id) REFERENCES organizations(id) ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS idx_automation_events_pending
                    ON automation_events(status, created_at);
                """
            )
            user_columns = {row["name"] for row in db.execute("PRAGMA table_info(users)").fetchall()}
            if "email_verified_at" not in user_columns:
                db.execute("ALTER TABLE users ADD COLUMN email_verified_at TEXT")
            profile_columns = {row["name"] for row in db.execute("PRAGMA table_info(business_profiles)").fetchall()}
            profile_migrations = {
                "assistant_name": "TEXT NOT NULL DEFAULT 'Alex'",
                "greeting": "TEXT NOT NULL DEFAULT ''",
                "special_instructions": "TEXT NOT NULL DEFAULT ''",
                "after_hours_message": "TEXT NOT NULL DEFAULT ''",
                "public_address": "TEXT NOT NULL DEFAULT ''",
                "public_email": "TEXT NOT NULL DEFAULT ''",
                "website": "TEXT NOT NULL DEFAULT ''",
                "service_area": "TEXT NOT NULL DEFAULT ''",
            }
            for column, definition in profile_migrations.items():
                if column not in profile_columns:
                    db.execute(f"ALTER TABLE business_profiles ADD COLUMN {column} {definition}")
            contact_columns = {row["name"] for row in db.execute("PRAGMA table_info(contacts)").fetchall()}
            if "source" not in contact_columns:
                db.execute("ALTER TABLE contacts ADD COLUMN source TEXT NOT NULL DEFAULT 'manual'")
            call_columns = {row["name"] for row in db.execute("PRAGMA table_info(calls)").fetchall()}
            call_migrations = {
                "agent_job_id": "TEXT",
                "agent_job_status": "TEXT",
                "agent_job_state_updated_at": "INTEGER",
                "agent_context_json": "TEXT",
                "agent_context_updated_at": "TEXT",
                "agent_results_json": "TEXT",
                "contact_id": "TEXT",
            }
            for column, definition in call_migrations.items():
                if column not in call_columns:
                    db.execute(f"ALTER TABLE calls ADD COLUMN {column} {definition}")
            db.execute(
                """CREATE TRIGGER IF NOT EXISTS trg_calls_contact_tenant_insert
                   BEFORE INSERT ON calls
                   WHEN NEW.contact_id IS NOT NULL
                     AND NOT EXISTS (
                       SELECT 1 FROM contacts
                       WHERE id=NEW.contact_id AND tenant_id=NEW.tenant_id
                     )
                   BEGIN
                     SELECT RAISE(ABORT, 'call contact must belong to same tenant');
                   END"""
            )
            db.execute(
                """CREATE TRIGGER IF NOT EXISTS trg_calls_contact_tenant_update
                   BEFORE UPDATE OF contact_id, tenant_id ON calls
                   WHEN NEW.contact_id IS NOT NULL
                     AND NOT EXISTS (
                       SELECT 1 FROM contacts
                       WHERE id=NEW.contact_id AND tenant_id=NEW.tenant_id
                     )
                   BEGIN
                     SELECT RAISE(ABORT, 'call contact must belong to same tenant');
                   END"""
            )
            db.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_calls_agent_job_id ON calls(agent_job_id) WHERE agent_job_id IS NOT NULL")
            appointment_columns = {row["name"] for row in db.execute("PRAGMA table_info(appointments)").fetchall()}
            if "resource_id" not in appointment_columns:
                db.execute("ALTER TABLE appointments ADD COLUMN resource_id TEXT")
            db.execute("CREATE INDEX IF NOT EXISTS idx_appointments_resource_start ON appointments(tenant_id, resource_id, status, starts_at)")

    @staticmethod
    def _hash_password(password: str, salt: bytes | None = None) -> str:
        if not isinstance(password, str) or not 12 <= len(password) <= 1024:
            raise ValueError("password must contain between 12 and 1024 characters")
        import base64
        salt = salt or secrets.token_bytes(16)
        digest = hashlib.scrypt(
            password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1, dklen=64
        )
        return "scrypt$16384$8$1$" + base64.urlsafe_b64encode(salt).decode() + "$" + base64.urlsafe_b64encode(digest).decode()

    @staticmethod
    def _verify_password(password: str, encoded: str) -> bool:
        try:
            import base64
            algorithm, n, r, p, salt_b64, digest_b64 = encoded.split("$")
            if algorithm != "scrypt":
                return False
            salt = base64.urlsafe_b64decode(salt_b64.encode())
            expected = base64.urlsafe_b64decode(digest_b64.encode())
            actual = hashlib.scrypt(
                password.encode("utf-8"), salt=salt,
                n=int(n), r=int(r), p=int(p), dklen=len(expected)
            )
            return hmac.compare_digest(actual, expected)
        except (ValueError, TypeError):
            return False

    def register_owner(
        self, *, company_name: str, slug: str, email: str, password: str
    ) -> dict[str, Any]:
        if not all(isinstance(value, str) for value in (company_name, slug, email)):
            raise ValueError("company name, slug and email must be text")
        clean_name = company_name.strip()
        clean_slug = slug.strip().lower()
        clean_email = email.strip().casefold()

        # Keep values inside the database's declared limits and reject ambiguous
        # identifiers before hashing a password or opening a write transaction.
        if not 1 <= len(clean_name) <= 160:
            raise ValueError("company name must contain between 1 and 160 characters")
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", clean_slug) or len(clean_slug) > 80:
            raise ValueError("slug must use lowercase letters, numbers and single hyphens")
        email_pattern = (
            r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@"
            r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
            r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)+"
        )
        if (
            len(clean_email) > 320
            or not re.fullmatch(email_pattern, clean_email)
            or ".." in clean_email
        ):
            raise ValueError("a valid email address is required")
        password_hash = self._hash_password(password)
        tenant_id, user_id, session_id = _id(), _id(), _id()
        now = datetime.now(timezone.utc)
        now_text = now.isoformat()
        token = secrets.token_urlsafe(32)
        token_hash = hashlib.sha256(token.encode()).hexdigest()
        expires = (now + timedelta(hours=12)).isoformat()
        try:
            with self._connect() as db:
                db.execute(
                    "INSERT INTO organizations(id,name,slug,created_at) VALUES(?,?,?,?)",
                    (tenant_id, clean_name, clean_slug, now_text),
                )
                db.execute(
                    "INSERT INTO business_profiles(tenant_id,updated_at) VALUES(?,?)",
                    (tenant_id, now_text),
                )
                db.execute(
                    "INSERT INTO users(id,email,password_hash,created_at) VALUES(?,?,?,?)",
                    (user_id, clean_email, password_hash, now_text),
                )
                db.execute(
                    "INSERT INTO memberships(user_id,tenant_id,role,created_at) VALUES(?,?,?,?)",
                    (user_id, tenant_id, "owner", now_text),
                )
                db.execute(
                    """INSERT INTO auth_sessions(
                        id,user_id,token_hash,created_at,expires_at
                    ) VALUES(?,?,?,?,?)""",
                    (session_id, user_id, token_hash, now_text, expires),
                )
        except sqlite3.IntegrityError as exc:
            raise ConflictError("email or company slug is already registered") from exc
        return {
            "access_token": token,
            "token_type": "bearer",
            "expires_at": expires,
            "user": {"id": user_id, "email": clean_email},
            "organization": {"id": tenant_id, "name": clean_name, "slug": clean_slug},
            "role": "owner",
        }

    def login(self, *, email: str, password: str) -> dict[str, Any]:
        # Keep unknown-account and wrong-password paths close in cost to reduce
        # account enumeration through response timing. Never pass unbounded input
        # to scrypt, even before public login endpoints are enabled.
        clean_email = email.strip().casefold() if isinstance(email, str) else ""
        valid_input = (
            isinstance(email, str) and 1 <= len(clean_email) <= 320
            and isinstance(password, str) and 12 <= len(password) <= 1024
        )
        with self._connect() as db:
            user = db.execute(
                "SELECT id,email,password_hash FROM users WHERE email=?",
                (clean_email if len(clean_email) <= 320 else "",),
            ).fetchone()
        dummy_hash = (
            "scrypt$16384$8$1$Q2xpZW50T25lTG9naW5EdW1teVNhbHQ="
            "$3oRgPPaegM5rp8kw2uwGOLmhIyDLZf0-SbC9-K_AzBsWbdNC61BP5pAC2xt1W_nu"
            "BhJnjzU5ML02SKwsJBnU2A=="
        )
        candidate = password if isinstance(password, str) and len(password) <= 1024 else "not-a-real-password"
        password_ok = self._verify_password(
            candidate, user["password_hash"] if user is not None else dummy_hash
        )
        if user is None or not valid_input or not password_ok:
            raise AuthenticationError("invalid email or password")
        now = datetime.now(timezone.utc)
        token = secrets.token_urlsafe(32)
        expires = (now + timedelta(hours=12)).isoformat()
        with self._connect() as db:
            db.execute(
                """INSERT INTO auth_sessions(
                    id,user_id,token_hash,created_at,expires_at
                ) VALUES(?,?,?,?,?)""",
                (_id(), user["id"], hashlib.sha256(token.encode()).hexdigest(),
                 now.isoformat(), expires),
            )
            memberships = db.execute(
                """SELECT o.id,o.name,o.slug,m.role
                   FROM memberships m JOIN organizations o ON o.id=m.tenant_id
                   WHERE m.user_id=? ORDER BY o.name""",
                (user["id"],),
            ).fetchall()
        return {
            "access_token": token,
            "token_type": "bearer",
            "expires_at": expires,
            "user": {"id": user["id"], "email": user["email"]},
            "organizations": [dict(row) for row in memberships],
        }

    def change_password(
        self, *, user_id: str, current_access_token: str,
        current_password: str, new_password: str,
    ) -> dict[str, Any]:
        """Verify the current password, rotate the current session and revoke all others."""
        new_hash = self._hash_password(new_password)
        if not isinstance(current_access_token, str) or not 1 <= len(current_access_token) <= 256:
            raise AuthenticationError("invalid or expired session")
        if not isinstance(current_password, str) or not 1 <= len(current_password) <= 1024:
            raise AuthenticationError("current password is incorrect")
        current_hash = hashlib.sha256(current_access_token.encode()).hexdigest()
        new_token = secrets.token_urlsafe(32)
        new_token_hash = hashlib.sha256(new_token.encode()).hexdigest()
        now = datetime.now(timezone.utc)
        now_text = now.isoformat()
        expires = (now + timedelta(hours=12)).isoformat()
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                """SELECT u.password_hash,s.id AS session_id
                   FROM users u JOIN auth_sessions s ON s.user_id=u.id
                   WHERE u.id=? AND s.token_hash=? AND s.revoked_at IS NULL AND s.expires_at>?""",
                (user_id, current_hash, now_text),
            ).fetchone()
            if row is None or not self._verify_password(current_password, row["password_hash"]):
                raise AuthenticationError("current password is incorrect")
            db.execute("UPDATE users SET password_hash=? WHERE id=?", (new_hash, user_id))
            db.execute(
                "UPDATE auth_sessions SET revoked_at=? WHERE user_id=? AND revoked_at IS NULL",
                (now_text, user_id),
            )
            db.execute(
                """INSERT INTO auth_sessions(id,user_id,token_hash,created_at,expires_at)
                   VALUES(?,?,?,?,?)""",
                (_id(), user_id, new_token_hash, now_text, expires),
            )
        return {"access_token": new_token, "token_type": "bearer", "expires_at": expires}

    def issue_email_verification_token(
        self, user_id: str, *, ttl_minutes: int = 30
    ) -> str:
        """Create a one-time email verification token; only its hash is persisted."""
        if not isinstance(user_id, str) or not user_id.strip():
            raise ValueError("user_id is required")
        if not 5 <= ttl_minutes <= 1440:
            raise ValueError("verification token lifetime must be between 5 and 1440 minutes")
        token = secrets.token_urlsafe(32)
        now = datetime.now(timezone.utc)
        now_text = now.isoformat()
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            user = db.execute("SELECT id FROM users WHERE id=?", (user_id,)).fetchone()
            if user is None:
                raise NotFoundError("user not found")
            db.execute(
                """DELETE FROM account_action_tokens
                   WHERE user_id=? AND purpose='email_verification' AND consumed_at IS NULL""",
                (user_id,),
            )
            db.execute(
                """INSERT INTO account_action_tokens(
                    id,user_id,purpose,token_hash,created_at,expires_at
                ) VALUES(?,?,'email_verification',?,?,?)""",
                (
                    _id(), user_id, hashlib.sha256(token.encode()).hexdigest(),
                    now_text, (now + timedelta(minutes=ttl_minutes)).isoformat(),
                ),
            )
        return token

    def consume_email_verification_token(self, token: str) -> dict[str, Any]:
        """Consume a valid verification token once and mark the account verified."""
        if not isinstance(token, str) or not 20 <= len(token) <= 256:
            raise AuthenticationError("invalid or expired verification token")
        token_hash = hashlib.sha256(token.encode()).hexdigest()
        now = datetime.now(timezone.utc)
        now_text = now.isoformat()
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                """SELECT t.id,t.user_id,u.email
                   FROM account_action_tokens t
                   JOIN users u ON u.id=t.user_id
                   WHERE t.token_hash=? AND t.purpose='email_verification'
                     AND t.consumed_at IS NULL AND t.expires_at>?""",
                (token_hash, now_text),
            ).fetchone()
            if row is None:
                raise AuthenticationError("invalid or expired verification token")
            db.execute(
                "UPDATE account_action_tokens SET consumed_at=? WHERE id=? AND consumed_at IS NULL",
                (now_text, row["id"]),
            )
            db.execute(
                "UPDATE users SET email_verified_at=COALESCE(email_verified_at,?) WHERE id=?",
                (now_text, row["user_id"]),
            )
        return {"user_id": row["user_id"], "email": row["email"], "email_verified_at": now_text}

    def issue_password_reset_token(
        self, email: str, *, ttl_minutes: int = 30
    ) -> str | None:
        """Issue a one-time reset token; unknown addresses return None without disclosure."""
        if not isinstance(email, str) or not 1 <= len(email.strip()) <= 320:
            return None
        if not 5 <= ttl_minutes <= 120:
            raise ValueError("password reset token lifetime must be between 5 and 120 minutes")
        clean_email = email.strip().casefold()
        token = secrets.token_urlsafe(32)
        now = datetime.now(timezone.utc)
        now_text = now.isoformat()
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            user = db.execute("SELECT id FROM users WHERE email=?", (clean_email,)).fetchone()
            if user is None:
                return None
            db.execute(
                """DELETE FROM account_action_tokens
                   WHERE user_id=? AND purpose='password_reset' AND consumed_at IS NULL""",
                (user["id"],),
            )
            db.execute(
                """INSERT INTO account_action_tokens(
                    id,user_id,purpose,token_hash,created_at,expires_at
                ) VALUES(?,?,'password_reset',?,?,?)""",
                (
                    _id(), user["id"], hashlib.sha256(token.encode()).hexdigest(),
                    now_text, (now + timedelta(minutes=ttl_minutes)).isoformat(),
                ),
            )
        return token

    def consume_password_reset_token(self, token: str, new_password: str) -> None:
        """Atomically change a password, consume the token and revoke every session."""
        password_hash = self._hash_password(new_password)
        if not isinstance(token, str) or not 20 <= len(token) <= 256:
            raise AuthenticationError("invalid or expired password reset token")
        token_hash = hashlib.sha256(token.encode()).hexdigest()
        now_text = _now()
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                """SELECT id,user_id FROM account_action_tokens
                   WHERE token_hash=? AND purpose='password_reset'
                     AND consumed_at IS NULL AND expires_at>?""",
                (token_hash, now_text),
            ).fetchone()
            if row is None:
                raise AuthenticationError("invalid or expired password reset token")
            db.execute(
                "UPDATE users SET password_hash=? WHERE id=?",
                (password_hash, row["user_id"]),
            )
            db.execute(
                "UPDATE account_action_tokens SET consumed_at=? WHERE id=? AND consumed_at IS NULL",
                (now_text, row["id"]),
            )
            db.execute(
                """UPDATE auth_sessions SET revoked_at=?
                   WHERE user_id=? AND revoked_at IS NULL""",
                (now_text, row["user_id"]),
            )
            db.execute(
                """UPDATE account_action_tokens SET consumed_at=?
                   WHERE user_id=? AND purpose='password_reset' AND consumed_at IS NULL""",
                (now_text, row["user_id"]),
            )

    def consume_auth_rate_limit(
        self, bucket_key: str, *, limit: int = 5,
        window_seconds: int = 900, block_seconds: int = 900,
    ) -> dict[str, Any]:
        """Atomically consume a privacy-preserving fixed-window auth rate limit."""
        if not isinstance(bucket_key, str) or not 1 <= len(bucket_key) <= 512:
            raise ValueError("rate-limit bucket key must contain 1 to 512 characters")
        if not 1 <= limit <= 100 or not 1 <= window_seconds <= 86400:
            raise ValueError("invalid authentication rate-limit policy")
        if not 1 <= block_seconds <= 86400:
            raise ValueError("block_seconds must be between 1 and 86400")
        bucket_hash = hashlib.sha256(bucket_key.encode("utf-8")).hexdigest()
        now = datetime.now(timezone.utc)
        now_text = now.isoformat()
        window_start = now - timedelta(seconds=window_seconds)
        blocked_until = None
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                """SELECT window_started_at,attempts,blocked_until
                   FROM auth_rate_limit_buckets WHERE bucket_hash=?""",
                (bucket_hash,),
            ).fetchone()
            if row is None:
                attempts = 1
                started_at = now_text
                allowed = True
            else:
                existing_block = (
                    datetime.fromisoformat(row["blocked_until"])
                    if row["blocked_until"] else None
                )
                existing_start = datetime.fromisoformat(row["window_started_at"])
                if existing_block is not None and existing_block > now:
                    attempts = int(row["attempts"])
                    started_at = row["window_started_at"]
                    blocked_until = existing_block
                    allowed = False
                elif existing_start <= window_start or existing_block is not None:
                    attempts = 1
                    started_at = now_text
                    allowed = True
                else:
                    attempts = int(row["attempts"]) + 1
                    started_at = row["window_started_at"]
                    allowed = attempts <= limit
                    if not allowed:
                        blocked_until = now + timedelta(seconds=block_seconds)
            db.execute(
                """INSERT INTO auth_rate_limit_buckets(
                    bucket_hash,window_started_at,attempts,blocked_until,updated_at
                ) VALUES(?,?,?,?,?)
                ON CONFLICT(bucket_hash) DO UPDATE SET
                    window_started_at=excluded.window_started_at,
                    attempts=excluded.attempts,
                    blocked_until=excluded.blocked_until,
                    updated_at=excluded.updated_at""",
                (
                    bucket_hash, started_at, attempts,
                    blocked_until.isoformat() if blocked_until else None, now_text,
                ),
            )
        retry_after = (
            max(1, int((blocked_until - now).total_seconds() + 0.999))
            if blocked_until else 0
        )
        return {
            "allowed": allowed,
            "remaining": max(0, limit - attempts) if allowed else 0,
            "retry_after_seconds": retry_after,
        }

    def cleanup_auth_rate_limits(self, *, retention_hours: int = 48) -> int:
        """Remove old hashed rate-limit buckets to keep the local store bounded."""
        if not 1 <= retention_hours <= 720:
            raise ValueError("rate-limit retention must be between 1 and 720 hours")
        cutoff = (datetime.now(timezone.utc) - timedelta(hours=retention_hours)).isoformat()
        with self._connect() as db:
            cursor = db.execute(
                "DELETE FROM auth_rate_limit_buckets WHERE updated_at<?",
                (cutoff,),
            )
            return cursor.rowcount

    def cleanup_expired_account_tokens(self, *, retention_days: int = 7) -> int:
        """Remove expired/consumed one-time tokens after a short audit retention window."""
        if not 1 <= retention_days <= 90:
            raise ValueError("account token retention must be between 1 and 90 days")
        cutoff = (datetime.now(timezone.utc) - timedelta(days=retention_days)).isoformat()
        with self._connect() as db:
            cursor = db.execute(
                """DELETE FROM account_action_tokens
                   WHERE expires_at<? OR (consumed_at IS NOT NULL AND consumed_at<?)""",
                (cutoff, cutoff),
            )
            return cursor.rowcount

    def authenticate(self, access_token: str) -> dict[str, Any]:
        if not access_token or len(access_token) > 256:
            raise AuthenticationError("invalid or expired session")
        token_hash = hashlib.sha256(access_token.encode()).hexdigest()
        now = _now()
        with self._connect() as db:
            session = db.execute(
                """SELECT u.id AS user_id,u.email,s.id AS session_id
                   FROM auth_sessions s JOIN users u ON u.id=s.user_id
                   WHERE s.token_hash=? AND s.revoked_at IS NULL AND s.expires_at>?""",
                (token_hash, now),
            ).fetchone()
            if session is None:
                raise AuthenticationError("invalid or expired session")
            memberships = db.execute(
                """SELECT o.id,o.name,o.slug,m.role
                   FROM memberships m JOIN organizations o ON o.id=m.tenant_id
                   WHERE m.user_id=? ORDER BY o.name""",
                (session["user_id"],),
            ).fetchall()
        return {
            "user": {"id": session["user_id"], "email": session["email"]},
            "session_id": session["session_id"],
            "organizations": [dict(row) for row in memberships],
        }

    def get_membership(self, user_id: str, tenant_id: str) -> dict[str, Any]:
        """Return a user's role in one tenant without trusting caller-supplied roles."""
        with self._connect() as db:
            row = db.execute(
                """SELECT o.id,o.name,o.slug,m.role
                   FROM memberships m
                   JOIN organizations o ON o.id=m.tenant_id
                   WHERE m.user_id=? AND m.tenant_id=?""",
                (user_id, tenant_id),
            ).fetchone()
        if row is None:
            # Deliberately do not reveal whether another tenant exists.
            raise NotFoundError("organization not found")
        return dict(row)

    def revoke_session(self, access_token: str) -> None:
        token_hash = hashlib.sha256(access_token.encode()).hexdigest()
        with self._connect() as db:
            cursor = db.execute(
                """UPDATE auth_sessions SET revoked_at=?
                   WHERE token_hash=? AND revoked_at IS NULL""",
                (_now(), token_hash),
            )
            if cursor.rowcount == 0:
                raise AuthenticationError("session not found or already revoked")

    def cleanup_expired_sessions(self, *, retention_days: int = 30) -> int:
        """Prune long-expired or long-revoked sessions without touching active tokens."""
        if retention_days < 1:
            raise ValueError("retention_days must be at least one")
        cutoff = (datetime.now(timezone.utc) - timedelta(days=retention_days)).isoformat()
        with self._connect() as db:
            cursor = db.execute(
                """DELETE FROM auth_sessions
                   WHERE expires_at < ?
                      OR (revoked_at IS NOT NULL AND revoked_at < ?)""",
                (cutoff, cutoff),
            )
            return cursor.rowcount

    def cleanup_expired_integration_records(self, *, webhook_retention_days: int = 90) -> dict[str, int]:
        """Bound webhook deduplication and HMAC nonce tables without storing payloads."""
        if webhook_retention_days < 1:
            raise ValueError("webhook_retention_days must be at least one")
        now = datetime.now(timezone.utc)
        webhook_cutoff = (now - timedelta(days=webhook_retention_days)).isoformat()
        now_text = now.isoformat()
        with self._connect() as db:
            webhook_cursor = db.execute(
                "DELETE FROM livekit_webhook_events WHERE received_at < ?",
                (webhook_cutoff,),
            )
            nonce_cursor = db.execute(
                "DELETE FROM agent_api_nonces WHERE expires_at < ?",
                (now_text,),
            )
        return {
            "webhook_events": webhook_cursor.rowcount,
            "agent_nonces": nonce_cursor.rowcount,
        }

    def ping(self) -> bool:
        with self._connect() as db:
            db.execute("SELECT 1").fetchone()
        return True

    def create_organization(self, name: str, slug: str) -> dict[str, Any]:
        clean_name, clean_slug = name.strip(), slug.strip().lower()
        if not clean_name or not clean_slug:
            raise ValueError("name and slug are required")
        tenant_id, now = _id(), _now()
        with self._connect() as db:
            db.execute(
                "INSERT INTO organizations(id,name,slug,created_at) VALUES(?,?,?,?)",
                (tenant_id, clean_name, clean_slug, now),
            )
            db.execute(
                """INSERT INTO business_profiles(tenant_id,updated_at)
                   VALUES(?,?)""",
                (tenant_id, now),
            )
        return {"id": tenant_id, "name": clean_name, "slug": clean_slug, "created_at": now}

    def get_organization(self, tenant_id: str) -> dict[str, Any]:
        with self._connect() as db:
            row = db.execute(
                "SELECT id,name,slug,created_at FROM organizations WHERE id=?",
                (tenant_id,),
            ).fetchone()
        if row is None:
            raise NotFoundError("organization not found")
        return dict(row)

    def update_profile(self, tenant_id: str, **fields: Any) -> dict[str, Any]:
        allowed = {"sector", "language", "timezone", "tone", "assistant_name",
                   "greeting", "special_instructions", "after_hours_message",
                   "public_phone", "public_address", "public_email", "website",
                   "service_area", "opening_hours", "services"}
        unknown = set(fields) - allowed
        if unknown:
            raise ValueError(f"unsupported profile fields: {', '.join(sorted(unknown))}")
        if not fields:
            return self.get_profile(tenant_id)
        values: dict[str, Any] = {}
        for key, value in fields.items():
            if key in {"assistant_name", "greeting", "special_instructions", "after_hours_message",
                       "public_phone", "public_address", "public_email", "website", "service_area"}:
                if value is not None and not isinstance(value, str):
                    raise ValueError(f"{key} must be text")
                if key == "public_phone":
                    value = value.strip() if value is not None else None
                    if value == "":
                        value = None
                else:
                    value = (value or "").strip()
                limits = {
                    "assistant_name": 40, "greeting": 240, "special_instructions": 1500,
                    "after_hours_message": 300, "public_phone": 40, "public_address": 240,
                    "public_email": 254, "website": 240, "service_area": 500,
                }
                if key == "assistant_name" and not value:
                    raise ValueError("assistant_name cannot be empty")
                if value is not None and len(value) > limits[key]:
                    raise ValueError(f"{key} exceeds {limits[key]} characters")
                if value is not None and any(ord(char) < 32 or ord(char) == 127 for char in value):
                    raise ValueError(f"{key} contains unsupported control characters")
                if key == "public_email" and value:
                    value = value.casefold()
                    if (
                        value.count("@") != 1 or any(char.isspace() for char in value)
                        or "." not in value.rsplit("@", 1)[-1]
                    ):
                        raise ValueError("public_email must be a valid email address")
                if key == "website" and value:
                    parsed_url = urlsplit(value)
                    if (
                        parsed_url.scheme.lower() != "https"
                        or not parsed_url.hostname
                        or parsed_url.username is not None
                        or parsed_url.password is not None
                        or any(char.isspace() for char in value)
                    ):
                        raise ValueError("website must be an HTTPS URL without embedded credentials")
            if key == "timezone":
                if not isinstance(value, str) or not value.strip():
                    raise ValueError("timezone must be a valid IANA timezone")
                value = value.strip()
                try:
                    ZoneInfo(value)
                except (ZoneInfoNotFoundError, ValueError) as exc:
                    raise ValueError("timezone must be a valid IANA timezone") from exc
            if key == "opening_hours":
                value = validate_opening_hours(value)
                values["opening_hours_json"] = json.dumps(value, ensure_ascii=False)
            elif key == "services":
                values["services_json"] = json.dumps(value, ensure_ascii=False)
            else:
                values[key] = value
        values["updated_at"] = _now()
        assignments = ", ".join(f"{key}=?" for key in values)
        with self._connect() as db:
            cursor = db.execute(
                f"UPDATE business_profiles SET {assignments} WHERE tenant_id=?",
                (*values.values(), tenant_id),
            )
            if cursor.rowcount == 0:
                raise NotFoundError("organization profile not found")
        return self.get_profile(tenant_id)

    def get_profile(self, tenant_id: str) -> dict[str, Any]:
        with self._connect() as db:
            row = db.execute(
                "SELECT * FROM business_profiles WHERE tenant_id=?",
                (tenant_id,),
            ).fetchone()
        if row is None:
            raise NotFoundError("organization profile not found")
        result = dict(row)
        result["opening_hours"] = json.loads(result.pop("opening_hours_json"))
        result["services"] = json.loads(result.pop("services_json"))
        return result

    @staticmethod
    def _normalize_contact_fields(
        *, display_name: str | None, phone: str | None, email: str | None,
    ) -> tuple[str | None, str | None, str | None]:
        """Normalize and bound contact data at the persistence boundary as well as the API."""
        values: list[str | None] = []
        limits = (("display_name", display_name, 160), ("phone", phone, 40), ("email", email, 254))
        for field, raw, maximum in limits:
            if raw is None:
                values.append(None)
                continue
            if not isinstance(raw, str):
                raise ValueError(f"{field} must be text")
            value = raw.strip()
            if not value:
                raise ValueError(f"{field} cannot be blank")
            if len(value) > maximum:
                raise ValueError(f"{field} exceeds {maximum} characters")
            if any(ord(char) < 32 or ord(char) == 127 for char in value):
                raise ValueError(f"{field} contains unsupported control characters")
            if field == "email":
                value = value.casefold()
                if value.count("@") != 1 or value.startswith("@") or value.endswith("@"):
                    raise ValueError("email must contain a valid local part and domain")
                local, domain = value.rsplit("@", 1)
                if "." not in domain or domain.startswith(".") or domain.endswith(".") or " " in value:
                    raise ValueError("email must contain a valid local part and domain")
            values.append(value)
        return values[0], values[1], values[2]

    def create_contact(
        self, tenant_id: str, *, display_name: str | None = None,
        phone: str | None = None, email: str | None = None
    ) -> dict[str, Any]:
        display_name, phone, email = self._normalize_contact_fields(
            display_name=display_name, phone=phone, email=email
        )
        contact_id, now = _id(), _now()
        with self._connect() as db:
            self._require_tenant(db, tenant_id)
            db.execute(
                """INSERT INTO contacts(id,tenant_id,display_name,phone,email,created_at)
                   VALUES(?,?,?,?,?,?)""",
                (contact_id, tenant_id, display_name, phone, email, now),
            )
        return {"id": contact_id, "tenant_id": tenant_id, "display_name": display_name,
                "phone": phone, "email": email, "created_at": now}

    def list_contacts(
        self, tenant_id: str, *, query: str | None = None, limit: int = 50
    ) -> list[dict[str, Any]]:
        if not 1 <= limit <= 100:
            raise ValueError("limit must be between 1 and 100")
        with self._connect() as db:
            self._require_tenant(db, tenant_id)
            if query and query.strip():
                term = "%" + query.strip().replace("%", "\\%").replace("_", "\\_") + "%"
                rows = db.execute(
                    """SELECT * FROM contacts WHERE tenant_id=?
                       AND (display_name LIKE ? ESCAPE '\\'
                            OR phone LIKE ? ESCAPE '\\'
                            OR email LIKE ? ESCAPE '\\')
                       ORDER BY created_at DESC LIMIT ?""",
                    (tenant_id, term, term, term, limit),
                ).fetchall()
            else:
                rows = db.execute(
                    """SELECT * FROM contacts WHERE tenant_id=?
                       ORDER BY created_at DESC LIMIT ?""",
                    (tenant_id, limit),
                ).fetchall()
        return [dict(row) for row in rows]

    def find_contacts_by_phone(self, tenant_id: str, phone: str) -> list[dict[str, Any]]:
        """Find exact phone matches after digit normalization, scoped to one tenant."""
        digits = "".join(char for char in phone if char.isdigit())
        if len(digits) < 7:
            raise ValueError("phone must contain at least 7 digits")
        with self._connect() as db:
            self._require_tenant(db, tenant_id)
            rows = db.execute(
                "SELECT * FROM contacts WHERE tenant_id=? AND phone IS NOT NULL",
                (tenant_id,),
            ).fetchall()
        return [
            dict(row) for row in rows
            if "".join(char for char in str(row["phone"]) if char.isdigit()) == digits
        ]

    def update_contact(
        self, tenant_id: str, contact_id: str, *,
        display_name: str | None = None, phone: str | None = None,
        email: str | None = None
    ) -> dict[str, Any]:
        display_name, phone, email = self._normalize_contact_fields(
            display_name=display_name, phone=phone, email=email
        )
        with self._connect() as db:
            row = db.execute(
                "SELECT * FROM contacts WHERE id=? AND tenant_id=?",
                (contact_id, tenant_id),
            ).fetchone()
            if row is None:
                raise NotFoundError("contact not found")
            db.execute(
                """UPDATE contacts SET display_name=?,phone=?,email=?
                   WHERE id=? AND tenant_id=?""",
                (
                    row["display_name"] if display_name is None else display_name,
                    row["phone"] if phone is None else phone,
                    row["email"] if email is None else email,
                    contact_id,
                    tenant_id,
                ),
            )
            updated = db.execute(
                "SELECT * FROM contacts WHERE id=? AND tenant_id=?",
                (contact_id, tenant_id),
            ).fetchone()
        return dict(updated)

    def anonymize_contact(self, tenant_id: str, contact_id: str) -> dict[str, Any]:
        """Remove direct contact identifiers while preserving operational references."""
        with self._connect() as db:
            cursor = db.execute(
                """UPDATE contacts
                   SET display_name='Contacto anonimizado',phone=NULL,email=NULL
                   WHERE id=? AND tenant_id=?""",
                (contact_id, tenant_id),
            )
            if cursor.rowcount == 0:
                exists = db.execute(
                    "SELECT 1 FROM contacts WHERE id=? AND tenant_id=?",
                    (contact_id, tenant_id),
                ).fetchone()
                if exists is None:
                    raise NotFoundError("contact not found")
            row = db.execute(
                "SELECT id,tenant_id,display_name,phone,email,created_at FROM contacts WHERE id=? AND tenant_id=?",
                (contact_id, tenant_id),
            ).fetchone()
        return dict(row)

    @staticmethod
    def _decode_call_row(row: Any) -> dict[str, Any]:
        item = dict(row)
        raw_results = item.pop("agent_results_json", None)
        item["agent_results"] = json.loads(raw_results) if raw_results else None
        raw_context = item.pop("agent_context_json", None)
        item["agent_context"] = json.loads(raw_context) if raw_context else None
        return item

    def create_livekit_contact(
        self,
        room_name: str,
        *,
        display_name: str,
        phone: str,
        email: str | None = None,
    ) -> dict[str, Any]:
        """Create a caller contact for the active room, safely deduplicating retries."""
        clean_name, clean_phone, clean_email = self._normalize_contact_fields(
            display_name=display_name, phone=phone, email=email
        )
        if not clean_name or not clean_phone:
            raise ValueError("display_name and phone are required")
        digits = "".join(char for char in clean_phone if char.isdigit())
        if not 7 <= len(digits) <= 20:
            raise ValueError("phone must contain between 7 and 20 digits")
        clean_room = room_name.strip()
        if not clean_room or len(clean_room) > 128:
            raise ValueError("invalid room name")
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            binding = db.execute(
                """SELECT b.tenant_id,b.call_id,c.outcome,c.contact_id
                   FROM livekit_room_bindings b
                   JOIN calls c ON c.id=b.call_id AND c.tenant_id=b.tenant_id
                   WHERE b.room_name=?""",
                (clean_room,),
            ).fetchone()
            if binding is None:
                raise NotFoundError("LiveKit room is not mapped")
            if binding["outcome"] != "in_progress":
                raise ConflictError("call is no longer active")
            if binding["contact_id"] is not None:
                current = db.execute(
                    """SELECT id,display_name,phone,email FROM contacts
                       WHERE id=? AND tenant_id=?""",
                    (binding["contact_id"], binding["tenant_id"]),
                ).fetchone()
                if current is None:
                    raise ConflictError("call contact link is inconsistent")
                current_digits = "".join(
                    char for char in str(current["phone"] or "") if char.isdigit()
                )
                if current_digits != digits:
                    raise ConflictError("call is already linked to another contact")
                db.execute(
                    """UPDATE contacts SET display_name=?,phone=?,email=COALESCE(?,email)
                       WHERE id=? AND tenant_id=?""",
                    (clean_name, clean_phone, clean_email, current["id"], binding["tenant_id"]),
                )
                updated = db.execute(
                    "SELECT id,display_name,phone,email FROM contacts WHERE id=? AND tenant_id=?",
                    (current["id"], binding["tenant_id"]),
                ).fetchone()
                return {"created": False, "linked": True, **dict(updated)}

            rows = db.execute(
                "SELECT id,display_name,phone,email FROM contacts WHERE tenant_id=? AND phone IS NOT NULL",
                (binding["tenant_id"],),
            ).fetchall()
            matches = [
                row for row in rows
                if "".join(char for char in str(row["phone"]) if char.isdigit()) == digits
            ]
            if len(matches) == 1:
                return {
                    "created": False,
                    "linked": False,
                    "requires_confirmation": True,
                    **dict(matches[0]),
                }
            if len(matches) > 1:
                return {"created": False, "linked": False, "ambiguous": True}

            contact_id, created_at = _id(), _now()
            db.execute(
                """INSERT INTO contacts(id,tenant_id,display_name,phone,email,created_at,source)
                   VALUES(?,?,?,?,?,?, 'voice_call')""",
                (contact_id, binding["tenant_id"], clean_name, clean_phone, clean_email, created_at),
            )
            db.execute(
                "UPDATE calls SET contact_id=? WHERE id=? AND tenant_id=?",
                (contact_id, binding["call_id"], binding["tenant_id"]),
            )
            db.execute(
                """UPDATE service_requests SET contact_id=?
                   WHERE tenant_id=? AND call_id=? AND contact_id IS NULL""",
                (contact_id, binding["tenant_id"], binding["call_id"]),
            )
            db.execute(
                """UPDATE appointments SET contact_id=?
                   WHERE tenant_id=? AND call_id=? AND contact_id IS NULL""",
                (contact_id, binding["tenant_id"], binding["call_id"]),
            )
            row = db.execute(
                "SELECT id,display_name,phone,email FROM contacts WHERE id=? AND tenant_id=?",
                (contact_id, binding["tenant_id"]),
            ).fetchone()
        return {"created": True, "linked": True, **dict(row)}

    def link_livekit_call_contact(
        self, room_name: str, contact_id: str
    ) -> dict[str, Any]:
        """Link a caller-confirmed tenant contact to the active room's call."""
        clean_room = room_name.strip()
        clean_contact = contact_id.strip()
        if not clean_room or len(clean_room) > 128:
            raise ValueError("invalid room name")
        if not clean_contact or len(clean_contact) > 128:
            raise ValueError("invalid contact id")
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            binding = db.execute(
                """SELECT b.tenant_id,b.call_id,c.outcome,c.contact_id
                   FROM livekit_room_bindings b
                   JOIN calls c ON c.id=b.call_id AND c.tenant_id=b.tenant_id
                   WHERE b.room_name=?""",
                (clean_room,),
            ).fetchone()
            if binding is None:
                raise NotFoundError("LiveKit room is not mapped")
            if binding["outcome"] != "in_progress":
                raise ConflictError("call is no longer active")
            contact = db.execute(
                """SELECT id,display_name,phone,email FROM contacts
                   WHERE id=? AND tenant_id=?""",
                (clean_contact, binding["tenant_id"]),
            ).fetchone()
            if contact is None:
                raise NotFoundError("contact not found")
            if binding["contact_id"] not in (None, clean_contact):
                raise ConflictError("call is already linked to another contact")
            db.execute(
                "UPDATE calls SET contact_id=? WHERE id=? AND tenant_id=?",
                (clean_contact, binding["call_id"], binding["tenant_id"]),
            )
            db.execute(
                """UPDATE service_requests SET contact_id=?
                   WHERE tenant_id=? AND call_id=? AND contact_id IS NULL""",
                (clean_contact, binding["tenant_id"], binding["call_id"]),
            )
            db.execute(
                """UPDATE appointments SET contact_id=?
                   WHERE tenant_id=? AND call_id=? AND contact_id IS NULL""",
                (clean_contact, binding["tenant_id"], binding["call_id"]),
            )
        return dict(contact)

    def record_livekit_call_report(
        self,
        room_name: str,
        *,
        job_id: str,
        summary: str | None,
        results: dict[str, Any] | None,
        started_at: str | None = None,
        ended_at: str | None = None,
    ) -> dict[str, Any]:
        """Persist a call report without creating or linking contacts from model output."""
        clean_room = room_name.strip()
        clean_job = job_id.strip()
        if not clean_room or len(clean_room) > 128:
            raise ValueError("invalid room name")
        if not clean_job or len(clean_job) > 160:
            raise ValueError("invalid agent job id")
        normalized_times: dict[str, datetime | None] = {}
        for field_name, raw_value in (("started_at", started_at), ("ended_at", ended_at)):
            if raw_value is None:
                normalized_times[field_name] = None
                continue
            if not isinstance(raw_value, str) or len(raw_value) > 40:
                raise ValueError(f"{field_name} must be an ISO-8601 timestamp")
            try:
                parsed_time = datetime.fromisoformat(raw_value.strip().replace("Z", "+00:00"))
            except ValueError as exc:
                raise ValueError(f"{field_name} must be an ISO-8601 timestamp") from exc
            if parsed_time.tzinfo is None or parsed_time.utcoffset() is None:
                raise ValueError(f"{field_name} must include a timezone")
            normalized_times[field_name] = parsed_time
        if (
            normalized_times["started_at"] is not None
            and normalized_times["ended_at"] is not None
            and normalized_times["ended_at"] < normalized_times["started_at"]
        ):
            raise ValueError("ended_at cannot be earlier than started_at")
        if summary is not None:
            if not isinstance(summary, str):
                raise ValueError("call summary must be text")
            summary = summary.strip()
            if len(summary) > 2000:
                raise ValueError("call summary exceeds 2000 characters")
            if any(ord(char) < 32 and char not in "\n\t" for char in summary) or "\x7f" in summary:
                raise ValueError("call summary contains unsupported control characters")
            summary = summary or None
        if results is not None and not isinstance(results, dict):
            raise ValueError("call results must be an object")
        results_json = (
            json.dumps(results, ensure_ascii=False, separators=(",", ":"))
            if results is not None else None
        )
        if results_json is not None and len(results_json.encode("utf-8")) > 16000:
            raise ValueError("call results exceed 16000 bytes")
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            binding = db.execute(
                "SELECT tenant_id,call_id FROM livekit_room_bindings WHERE room_name=?",
                (clean_room,),
            ).fetchone()
            if binding is None:
                raise NotFoundError("LiveKit room is not mapped")
            existing = db.execute(
                "SELECT agent_job_id,summary,agent_results_json,outcome FROM calls WHERE id=? AND tenant_id=?",
                (binding["call_id"], binding["tenant_id"]),
            ).fetchone()
            if existing is None:
                raise NotFoundError("call not found")
            if existing["agent_job_id"] is not None:
                if existing["agent_job_id"] != clean_job:
                    raise ConflictError("call already has a report from another agent job")
                if existing["summary"] != summary or existing["agent_results_json"] != results_json:
                    raise ConflictError("agent job report was reused with different data")
                return self._decode_call_row(db.execute(
                    "SELECT * FROM calls WHERE id=? AND tenant_id=?",
                    (binding["call_id"], binding["tenant_id"]),
                ).fetchone())
            db.execute(
                """UPDATE calls SET agent_job_id=?,summary=COALESCE(?,summary),
                   agent_results_json=?,
                   started_at=COALESCE(NULLIF(started_at,''),?),
                   ended_at=COALESCE(ended_at,?),
                   outcome=CASE WHEN outcome='in_progress' THEN 'completed' ELSE outcome END
                   WHERE id=? AND tenant_id=?""",
                (
                    clean_job, summary, results_json, started_at, ended_at,
                    binding["call_id"], binding["tenant_id"],
                ),
            )
            if existing["outcome"] == "in_progress":
                event_now = _now()
                db.execute(
                    """INSERT OR IGNORE INTO automation_events(
                        id,tenant_id,event_type,payload_json,idempotency_key,
                        status,attempts,created_at,updated_at
                    ) VALUES(?,?,?,?,?,'pending',0,?,?)""",
                    (
                        _id(), binding["tenant_id"], "call.completed",
                        json.dumps(
                            {"call_id": binding["call_id"], "outcome": "completed", "source": "agent_report"},
                            ensure_ascii=False, separators=(",", ":"),
                        ),
                        f"call.completed:{binding['call_id']}", event_now, event_now,
                    ),
                )
            row = db.execute(
                "SELECT * FROM calls WHERE id=? AND tenant_id=?",
                (binding["call_id"], binding["tenant_id"]),
            ).fetchone()
        return self._decode_call_row(row)

    def record_livekit_tool_event(
        self, room_name: str, *, tool_name: str, outcome: str,
        summary: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Record a minimal, PII-free audit event for agent tool outcomes, including failures."""
        allowed_tools = {
            "business_context", "contact_lookup", "contact_confirmation",
            "contact_capture", "availability_lookup", "service_request_create",
            "appointment_create",
        }
        allowed_outcomes = {
            "success", "not_found", "ambiguous", "no_availability",
            "error", "conflict", "invalid_input", "already_exists",
        }
        if tool_name not in allowed_tools or outcome not in allowed_outcomes:
            raise ValueError("unsupported agent tool audit event")
        safe_summary: dict[str, Any] = {}
        for key, value in (summary or {}).items():
            if key not in {"slots_returned", "contact_linked", "contact_created"}:
                continue
            if key == "slots_returned":
                if isinstance(value, int) and not isinstance(value, bool):
                    safe_summary[key] = max(0, min(value, 20))
            elif isinstance(value, bool):
                safe_summary[key] = value
        encoded = json.dumps(safe_summary, sort_keys=True, separators=(",", ":"))
        clean_room = room_name.strip()
        if not clean_room or len(clean_room) > 128:
            raise ValueError("invalid room name")
        now = _now()
        event_id = str(uuid.uuid4())
        with self._connect() as db:
            binding = db.execute(
                """SELECT b.tenant_id,b.call_id,c.outcome AS call_outcome
                   FROM livekit_room_bindings b
                   JOIN calls c ON c.id=b.call_id AND c.tenant_id=b.tenant_id
                   WHERE b.room_name=?""",
                (clean_room,),
            ).fetchone()
            if binding is None:
                raise NotFoundError("LiveKit room is not mapped")
            if binding["call_outcome"] != "in_progress":
                raise ConflictError("call is no longer active")
            db.execute(
                """INSERT INTO livekit_tool_events
                   (id,tenant_id,call_id,tool_name,outcome,summary_json,created_at)
                   VALUES (?,?,?,?,?,?,?)""",
                (event_id,binding["tenant_id"],binding["call_id"],tool_name,
                 outcome,encoded,now),
            )
        return {"id": event_id, "tool_name": tool_name, "outcome": outcome, "created_at": now}

    @staticmethod
    def _attach_call_activity(
        db: sqlite3.Connection, tenant_id: str, calls: list[dict[str, Any]]
    ) -> None:
        """Attach committed business actions to calls without exposing other tenant data."""
        call_ids = [str(call["id"]) for call in calls]
        if not call_ids:
            return
        placeholders = ",".join("?" for _ in call_ids)
        request_rows = db.execute(
            f"""SELECT id,call_id,'service_request' AS kind,category AS label,
                       description,status,urgency,created_at,NULL AS starts_at,
                       NULL AS ends_at
                FROM service_requests
                WHERE tenant_id=? AND call_id IN ({placeholders})""",
            (tenant_id, *call_ids),
        ).fetchall()
        tool_rows = db.execute(
            f"""SELECT id,call_id,'agent_tool' AS kind,tool_name AS label,
                       outcome AS status,summary_json AS description,created_at,
                       NULL AS starts_at,NULL AS ends_at
                FROM livekit_tool_events
                WHERE tenant_id=? AND call_id IN ({placeholders})""",
            (tenant_id, *call_ids),
        ).fetchall()
        appointment_rows = db.execute(
            f"""SELECT id,call_id,'appointment' AS kind,service_name AS label,
                       notes AS description,status,NULL AS urgency,created_at,
                       starts_at,ends_at
                FROM appointments
                WHERE tenant_id=? AND call_id IN ({placeholders})""",
            (tenant_id, *call_ids),
        ).fetchall()
        grouped: dict[str, list[dict[str, Any]]] = {call_id: [] for call_id in call_ids}
        for row in (*request_rows, *appointment_rows, *tool_rows):
            item = dict(row)
            if item.get("kind") == "agent_tool":
                try:
                    item["description"] = json.loads(item["description"] or "{}")
                except (TypeError, ValueError):
                    item["description"] = {}
            call_id = item.pop("call_id")
            grouped.setdefault(call_id, []).append(item)
        for call in calls:
            activity = grouped.get(str(call["id"]), [])
            activity.sort(key=lambda item: (item.get("created_at") or "", item["kind"], item["id"]))
            call["activity"] = activity

    def get_call(self, tenant_id: str, call_id: str) -> dict[str, Any]:
        with self._connect() as db:
            row = db.execute(
                """SELECT calls.*, contacts.display_name AS contact_name,
                          contacts.phone AS contact_phone
                   FROM calls
                   LEFT JOIN contacts
                     ON contacts.id=calls.contact_id AND contacts.tenant_id=calls.tenant_id
                   WHERE calls.id=? AND calls.tenant_id=?""",
                (call_id, tenant_id),
            ).fetchone()
            if row is None:
                raise NotFoundError("call not found")
            result = self._decode_call_row(row)
            self._attach_call_activity(db, tenant_id, [result])
        return result

    def list_calls(
        self, tenant_id: str, *, outcome: str | None = None, limit: int = 50
    ) -> list[dict[str, Any]]:
        if not 1 <= limit <= 100:
            raise ValueError("limit must be between 1 and 100")
        with self._connect() as db:
            self._require_tenant(db, tenant_id)
            base_query = """
                SELECT calls.*, contacts.display_name AS contact_name,
                       contacts.phone AS contact_phone
                FROM calls
                LEFT JOIN contacts
                  ON contacts.id=calls.contact_id AND contacts.tenant_id=calls.tenant_id
                WHERE calls.tenant_id=?
            """
            if outcome is not None:
                rows = db.execute(
                    base_query + " AND calls.outcome=? ORDER BY calls.started_at DESC LIMIT ?",
                    (tenant_id, outcome, limit),
                ).fetchall()
            else:
                rows = db.execute(
                    base_query + " ORDER BY calls.started_at DESC LIMIT ?",
                    (tenant_id, limit),
                ).fetchall()
            results = [self._decode_call_row(row) for row in rows]
            self._attach_call_activity(db, tenant_id, results)
        return results

    def create_call(
        self, tenant_id: str, *, livekit_room_id: str | None = None,
        started_at: str | None = None
    ) -> dict[str, Any]:
        if livekit_room_id is not None:
            livekit_room_id = livekit_room_id.strip()
            if not livekit_room_id or len(livekit_room_id) > 128:
                raise ValueError("livekit_room_id must contain 1 to 128 characters")
        call_id, now = _id(), _now()
        with self._connect() as db:
            self._require_tenant(db, tenant_id)
            db.execute(
                """INSERT INTO calls(id,tenant_id,livekit_room_id,started_at,created_at)
                   VALUES(?,?,?,?,?)""",
                (call_id, tenant_id, livekit_room_id, started_at or now, now),
            )
            if livekit_room_id is not None:
                db.execute(
                    """INSERT INTO livekit_room_bindings(
                        room_name,tenant_id,call_id,created_at
                    ) VALUES(?,?,?,?)""",
                    (livekit_room_id, tenant_id, call_id, now),
                )
        return {"id": call_id, "tenant_id": tenant_id,
                "livekit_room_id": livekit_room_id, "started_at": started_at or now,
                "outcome": "in_progress"}

    def create_livekit_call(
        self, tenant_id: str, *, room_name: str
    ) -> dict[str, Any]:
        """Create a call and its globally unique LiveKit room binding atomically."""
        clean_room = room_name.strip()
        if not clean_room or len(clean_room) > 128:
            raise ValueError("room_name must contain 1 to 128 characters")
        call_id, now = _id(), _now()
        with self._connect() as db:
            self._require_tenant(db, tenant_id)
            db.execute(
                """INSERT INTO calls(
                    id,tenant_id,livekit_room_id,started_at,created_at
                ) VALUES(?,?,?,?,?)""",
                (call_id, tenant_id, clean_room, now, now),
            )
            db.execute(
                """INSERT INTO livekit_room_bindings(
                    room_name,tenant_id,call_id,created_at
                ) VALUES(?,?,?,?)""",
                (clean_room, tenant_id, call_id, now),
            )
        return {
            "id": call_id,
            "tenant_id": tenant_id,
            "livekit_room_id": clean_room,
            "started_at": now,
            "outcome": "in_progress",
        }

    def get_livekit_call_context(self, room_name: str) -> dict[str, Any]:
        """Resolve the business context from a trusted server-side room binding."""
        clean_room = room_name.strip()
        with self._connect() as db:
            row = db.execute(
                """SELECT b.tenant_id,b.call_id,c.outcome,c.started_at,c.contact_id,
                          o.name AS organization_name,
                          p.sector,p.language,p.timezone,p.tone,p.public_phone,
                          p.public_address,p.public_email,p.website,p.service_area,
                          p.assistant_name,p.greeting,p.special_instructions,p.after_hours_message,
                          p.opening_hours_json,p.services_json
                   FROM livekit_room_bindings b
                   JOIN calls c ON c.id=b.call_id AND c.tenant_id=b.tenant_id
                   JOIN organizations o ON o.id=b.tenant_id
                   JOIN business_profiles p ON p.tenant_id=b.tenant_id
                   WHERE b.room_name=?""",
                (clean_room,),
            ).fetchone()
        if row is None:
            raise NotFoundError("LiveKit room is not mapped")
        result = dict(row)
        result["opening_hours"] = json.loads(result.pop("opening_hours_json"))
        result["services"] = json.loads(result.pop("services_json"))
        return result

    def save_livekit_context_snapshot(
        self, room_name: str, context: dict[str, Any]
    ) -> bool:
        """Persist the exact trusted business context last supplied to the agent."""
        clean_room = room_name.strip()
        if not clean_room or len(clean_room) > 128 or not isinstance(context, dict):
            raise ValueError("invalid LiveKit context snapshot")
        try:
            encoded = json.dumps(context, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        except (TypeError, ValueError) as exc:
            raise ValueError("agent context must be JSON serializable") from exc
        if len(encoded.encode("utf-8")) > 65536:
            # Observability must never make a valid context lookup fail.
            return False
        now = _now()
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            binding = db.execute(
                """SELECT b.tenant_id,b.call_id,c.outcome,c.agent_context_json
                   FROM livekit_room_bindings b
                   JOIN calls c ON c.id=b.call_id AND c.tenant_id=b.tenant_id
                   WHERE b.room_name=?""",
                (clean_room,),
            ).fetchone()
            if binding is None:
                raise NotFoundError("LiveKit room is not mapped")
            if binding["outcome"] != "in_progress":
                raise ConflictError("call is no longer active")
            if binding["agent_context_json"] == encoded:
                return True
            db.execute(
                """UPDATE calls
                   SET agent_context_json=?,agent_context_updated_at=?
                   WHERE id=? AND tenant_id=? AND outcome='in_progress'""",
                (encoded, now, binding["call_id"], binding["tenant_id"]),
            )
        return True

    def create_livekit_service_request(
        self,
        room_name: str,
        *,
        operation_id: str,
        category: str,
        description: str,
        urgency: str = "normal",
        preferred_contact_time: str | None = None,
    ) -> dict[str, Any]:
        """Create a request using tenant/call identity resolved from the room mapping."""
        clean_room = room_name.strip()
        clean_operation = operation_id.strip()
        clean_category = category.strip()
        clean_description = description.strip()
        if not clean_room or len(clean_room) > 128:
            raise ValueError("invalid room name")
        if not clean_operation or len(clean_operation) > 128:
            raise ValueError("operation_id must contain 1 to 128 characters")
        if not clean_category or len(clean_category) > 80:
            raise ValueError("category must contain 1 to 80 characters")
        if not clean_description or len(clean_description) > 2000:
            raise ValueError("description must contain 1 to 2000 characters")
        if urgency not in {"low", "normal", "high", "emergency"}:
            raise ValueError("invalid urgency")
        if preferred_contact_time is not None and len(preferred_contact_time) > 120:
            raise ValueError("preferred contact time is too long")

        idempotency_key = "agent:" + hashlib.sha256(
            f"{clean_room}:{clean_operation}".encode("utf-8")
        ).hexdigest()
        request_id, now = _id(), _now()
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            binding = db.execute(
                """SELECT b.tenant_id,b.call_id,c.outcome,c.contact_id
                   FROM livekit_room_bindings b
                   JOIN calls c ON c.id=b.call_id AND c.tenant_id=b.tenant_id
                   WHERE b.room_name=?""",
                (clean_room,),
            ).fetchone()
            if binding is None:
                raise NotFoundError("LiveKit room is not mapped")

            # A retry of an already committed operation remains safe even if
            # the call has since ended; only new operations require an active call.
            existing = db.execute(
                """SELECT * FROM service_requests
                   WHERE tenant_id=? AND idempotency_key=?""",
                (binding["tenant_id"], idempotency_key),
            ).fetchone()
            if existing is not None:
                expected = {
                    "contact_id": binding["contact_id"],
                    "call_id": binding["call_id"],
                    "category": clean_category,
                    "description": clean_description,
                    "urgency": urgency,
                    "preferred_contact_time": preferred_contact_time,
                }
                if any(existing[key] != value for key, value in expected.items()):
                    raise ConflictError("operation id was reused with different request data")
                replay = dict(existing)
                replay["_idempotent_replay"] = True
                return replay

            if binding["outcome"] != "in_progress":
                raise ConflictError("call is no longer active")
            request_count = db.execute(
                """SELECT COUNT(*) FROM service_requests
                   WHERE tenant_id=? AND call_id=?""",
                (binding["tenant_id"], binding["call_id"]),
            ).fetchone()[0]
            if request_count >= MAX_AGENT_REQUESTS_PER_CALL:
                raise ConflictError("call has reached its request creation limit")

            db.execute(
                """INSERT INTO service_requests(
                    id,tenant_id,contact_id,call_id,idempotency_key,category,description,
                    urgency,status,preferred_contact_time,created_at,updated_at
                ) VALUES(?,?,?,?,?,?,?,?,'new',?,?,?)""",
                (
                    request_id,
                    binding["tenant_id"],
                    binding["contact_id"],
                    binding["call_id"],
                    idempotency_key,
                    clean_category,
                    clean_description,
                    urgency,
                    preferred_contact_time,
                    now,
                    now,
                ),
            )
            db.execute(
                """INSERT INTO automation_events(
                    id,tenant_id,event_type,payload_json,idempotency_key,
                    status,attempts,created_at,updated_at
                ) VALUES(?,?,?,?,?,'pending',0,?,?)""",
                (
                    _id(),
                    binding["tenant_id"],
                    "service_request.created",
                    json.dumps(
                        {
                            "request_id": request_id,
                            "call_id": binding["call_id"],
                            "source": "livekit_agent",
                            "category": clean_category,
                            "urgency": urgency,
                        },
                        ensure_ascii=False,
                    ),
                    f"service_request.created:{request_id}",
                    now,
                    now,
                ),
            )
            row = db.execute(
                "SELECT * FROM service_requests WHERE id=? AND tenant_id=?",
                (request_id, binding["tenant_id"]),
            ).fetchone()
        result = dict(row)
        result["_idempotent_replay"] = False
        return result

    @staticmethod
    def _normalize_appointment_datetime(value: str | datetime, field_name: str) -> str:
        """Require an explicit timezone and persist appointment instants in UTC."""
        try:
            parsed = datetime.fromisoformat(value) if isinstance(value, str) else value
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{field_name} must be an ISO-8601 datetime") from exc
        if not isinstance(parsed, datetime) or parsed.tzinfo is None or parsed.utcoffset() is None:
            raise ValueError(f"{field_name} must include a UTC offset or timezone")
        return parsed.astimezone(timezone.utc).isoformat()


    @staticmethod
    def _validate_appointment_business_hours(
        db: sqlite3.Connection, tenant_id: str, starts_at: str, ends_at: str,
    ) -> None:
        """Enforce configured local opening hours and dated overrides in the booking transaction."""
        profile = db.execute(
            "SELECT timezone,opening_hours_json FROM business_profiles WHERE tenant_id=?",
            (tenant_id,),
        ).fetchone()
        if profile is None:
            raise NotFoundError("organization profile not found")
        opening_hours = json.loads(profile["opening_hours_json"])
        # Legacy tenants without a configured weekly schedule retain the old
        # manual-booking behaviour; availability APIs never offer slots for them.
        if not opening_hours:
            return
        opening_hours = validate_opening_hours(opening_hours)
        try:
            zone = ZoneInfo(profile["timezone"])
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ConflictError("business timezone is not configured correctly") from exc
        start_utc, end_utc = datetime.fromisoformat(starts_at), datetime.fromisoformat(ends_at)
        start_local, end_local = start_utc.astimezone(zone), end_utc.astimezone(zone)
        if start_local.date() != end_local.date():
            raise ConflictError("appointment must fit within one local business day")
        if start_local.utcoffset() != end_local.utcoffset():
            raise ConflictError("appointments cannot cross a daylight-saving transition")
        if any(value.second or value.microsecond for value in (start_local, end_local)):
            raise ConflictError("appointment times must use whole-minute precision")

        # The availability engine deliberately omits ambiguous wall times. Keep
        # booking consistent even if a caller manually supplies an explicit offset.
        for local_value, actual_utc in (
            (start_local.replace(tzinfo=None), start_utc),
            (end_local.replace(tzinfo=None), end_utc),
        ):
            possible_instants = set()
            for fold in (0, 1):
                candidate = local_value.replace(tzinfo=zone, fold=fold)
                possible_instants.add(candidate.astimezone(timezone.utc))
            if len(possible_instants) > 1:
                raise ConflictError("ambiguous daylight-saving times cannot be booked")

        exception = None
        has_exception_table = db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='calendar_exceptions'"
        ).fetchone()
        if has_exception_table:
            exception = db.execute(
                """SELECT intervals_json FROM calendar_exceptions
                   WHERE tenant_id=? AND exception_date=?""",
                (tenant_id, start_local.date().isoformat()),
            ).fetchone()
        if exception is not None:
            intervals = json.loads(exception["intervals_json"])
        else:
            weekday = WEEKDAYS[start_local.weekday()]
            intervals = opening_hours[weekday]
        start_minute = start_local.hour * 60 + start_local.minute
        end_minute = end_local.hour * 60 + end_local.minute
        if not any(
            start_minute >= int(item["start"][:2]) * 60 + int(item["start"][3:])
            and end_minute <= int(item["end"][:2]) * 60 + int(item["end"][3:])
            for item in intervals
        ):
            raise ConflictError("appointment is outside configured business opening hours")

    def create_appointment(
        self,
        tenant_id: str,
        *,
        service_name: str | None = None,
        service_id: str | None = None,
        starts_at: str | datetime,
        ends_at: str | datetime,
        contact_id: str | None = None,
        call_id: str | None = None,
        notes: str | None = None,
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        """Book an interval atomically; overlapping active appointments are rejected."""
        clean_service = service_name.strip() if isinstance(service_name, str) else None
        if clean_service is not None and (not clean_service or len(clean_service) > 160):
            raise ValueError("service_name must contain 1 to 160 characters")
        if service_id is not None and (not isinstance(service_id, str) or not service_id.strip() or len(service_id) > 64):
            raise ValueError("service_id must contain 1 to 64 characters")
        if service_id is None and clean_service is None:
            raise ValueError("service_id or service_name is required")
        if notes is not None and len(notes) > 2000:
            raise ValueError("notes must not exceed 2000 characters")
        if idempotency_key is not None:
            idempotency_key = idempotency_key.strip()
            if not idempotency_key or len(idempotency_key) > 128:
                raise ValueError("idempotency_key must contain 1 to 128 characters")
        start = self._normalize_appointment_datetime(starts_at, "starts_at")
        end = self._normalize_appointment_datetime(ends_at, "ends_at")
        start_dt = datetime.fromisoformat(start)
        end_dt = datetime.fromisoformat(end)
        duration = (end_dt - start_dt).total_seconds()
        if duration <= 0 or duration > 12 * 60 * 60:
            raise ValueError("appointment duration must be greater than zero and at most 12 hours")
        now, appointment_id = _now(), _id()

        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            self._require_tenant(db, tenant_id)
            if idempotency_key:
                existing = db.execute(
                    """SELECT * FROM appointments
                       WHERE tenant_id=? AND idempotency_key=?""",
                    (tenant_id, idempotency_key),
                ).fetchone()
                if existing is not None:
                    expected = {
                        "contact_id": contact_id,
                        "call_id": call_id,
                        "service_id": service_id,
                        "notes": notes,
                        "starts_at": start,
                        "ends_at": end,
                    }
                    if service_id is None:
                        expected["service_name"] = clean_service
                    if any(existing[key] != value for key, value in expected.items()):
                        raise ConflictError("idempotency key already used with a different appointment")
                    return dict(existing)

            if start_dt <= datetime.now(timezone.utc):
                raise ValueError("starts_at must be in the future")
            if call_id is not None:
                active_call = db.execute(
                    "SELECT 1 FROM calls WHERE id=? AND tenant_id=? AND outcome='in_progress'",
                    (call_id, tenant_id),
                ).fetchone()
                if active_call is None:
                    raise ConflictError("call is no longer active")

            service = None
            if service_id is not None:
                service = db.execute(
                    "SELECT * FROM service_catalog WHERE id=? AND tenant_id=? AND active=1",
                    (service_id, tenant_id),
                ).fetchone()
                if service is None:
                    raise NotFoundError("active service not found")
                clean_service = service["name"]
                required_duration = service["duration_minutes"] * 60
                if duration != required_duration:
                    raise ConflictError("appointment duration must match the selected service")
                duration_snapshot = service["duration_minutes"]
                buffer_before = service["buffer_before_minutes"]
                buffer_after = service["buffer_after_minutes"]
            else:
                duration_snapshot = None
                buffer_before = 0
                buffer_after = 0
            occupied_start = (start_dt - timedelta(minutes=buffer_before)).isoformat()
            occupied_end = (end_dt + timedelta(minutes=buffer_after)).isoformat()
            if datetime.fromisoformat(occupied_start) <= datetime.now(timezone.utc):
                raise ValueError("service preparation window must be in the future")

            self._validate_appointment_business_hours(
                db, tenant_id, occupied_start, occupied_end
            )
            occupied_start_dt = datetime.fromisoformat(occupied_start)
            occupied_end_dt = datetime.fromisoformat(occupied_end)
            resource_id = None
            if service_id is not None:
                has_resource_table = db.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name='schedulable_resources'"
                ).fetchone() is not None
                if has_resource_table:
                    assigned = db.execute(
                        """SELECT COUNT(*) AS total FROM service_resource_eligibility
                           WHERE tenant_id=? AND service_id=?""", (tenant_id, service_id)
                    ).fetchone()["total"]
                    if assigned:
                        candidates = db.execute(
                            """SELECT r.id,
                                      (SELECT COUNT(*) FROM appointments a
                                       WHERE a.tenant_id=r.tenant_id
                                         AND a.resource_id=r.id AND a.status='scheduled') AS load
                               FROM schedulable_resources r
                               JOIN service_resource_eligibility e
                                 ON e.resource_id=r.id AND e.tenant_id=r.tenant_id
                               WHERE e.tenant_id=? AND e.service_id=? AND r.active=1
                               ORDER BY load,r.kind,r.name COLLATE NOCASE,r.id""",
                            (tenant_id, service_id),
                        ).fetchall()
                    else:
                        candidates = db.execute(
                            """SELECT r.id,
                                      (SELECT COUNT(*) FROM appointments a
                                       WHERE a.tenant_id=r.tenant_id
                                         AND a.resource_id=r.id AND a.status='scheduled') AS load
                               FROM schedulable_resources r
                               WHERE r.tenant_id=? AND r.active=1 AND r.kind='technician'
                               ORDER BY load,r.name COLLATE NOCASE,r.id""", (tenant_id,)
                        ).fetchall()
                    if candidates:
                        for candidate in candidates:
                            busy_rows = db.execute(
                                """SELECT starts_at,ends_at,buffer_before_minutes,buffer_after_minutes
                                   FROM appointments WHERE tenant_id=? AND status='scheduled'
                                     AND (resource_id=? OR resource_id IS NULL)""",
                                (tenant_id, candidate["id"]),
                            ).fetchall()
                            conflict = False
                            for existing in busy_rows:
                                busy_start = datetime.fromisoformat(existing["starts_at"]) - timedelta(
                                    minutes=existing["buffer_before_minutes"]
                                )
                                busy_end = datetime.fromisoformat(existing["ends_at"]) + timedelta(
                                    minutes=existing["buffer_after_minutes"]
                                )
                                if occupied_start_dt < busy_end and occupied_end_dt > busy_start:
                                    conflict = True
                                    break
                            if not conflict:
                                resource_id = candidate["id"]
                                break
                        if resource_id is None:
                            raise ConflictError("no eligible resource is available for this service interval")
                    else:
                        active_count = db.execute(
                            "SELECT COUNT(*) AS total FROM schedulable_resources WHERE tenant_id=? AND active=1 AND kind='technician'",
                            (tenant_id,),
                        ).fetchone()["total"]
                        if active_count:
                            raise ConflictError("no active resource is eligible for this service")
            if resource_id is None:
                existing_rows = db.execute(
                    """SELECT starts_at,ends_at,buffer_before_minutes,buffer_after_minutes
                       FROM appointments WHERE tenant_id=? AND status='scheduled'""", (tenant_id,)
                ).fetchall()
                for existing in existing_rows:
                    busy_start = datetime.fromisoformat(existing["starts_at"]) - timedelta(
                        minutes=existing["buffer_before_minutes"]
                    )
                    busy_end = datetime.fromisoformat(existing["ends_at"]) + timedelta(
                        minutes=existing["buffer_after_minutes"]
                    )
                    if occupied_start_dt < busy_end and occupied_end_dt > busy_start:
                        raise ConflictError("appointment time overlaps an existing booking or service buffer")

            db.execute(
                """INSERT INTO appointments(
                    id,tenant_id,contact_id,call_id,idempotency_key,service_name,service_id,
                    resource_id,duration_minutes,buffer_before_minutes,buffer_after_minutes,
                    notes,starts_at,ends_at,status,created_at,updated_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,'scheduled',?,?)""",
                (
                    appointment_id, tenant_id, contact_id, call_id, idempotency_key,
                    clean_service, service_id, resource_id, duration_snapshot, buffer_before, buffer_after,
                    notes, start, end, now, now,
                ),
            )
            db.execute(
                """INSERT INTO automation_events(
                    id,tenant_id,event_type,payload_json,idempotency_key,
                    status,attempts,created_at,updated_at
                ) VALUES(?,?,?,?,?,'pending',0,?,?)""",
                (
                    _id(), tenant_id, "appointment.created",
                    json.dumps(
                        {
                            "appointment_id": appointment_id,
                            "service_id": service_id,
                            "resource_id": resource_id,
                            "service_name": clean_service,
                            "duration_minutes": duration_snapshot,
                            "buffer_before_minutes": buffer_before,
                            "buffer_after_minutes": buffer_after,
                            "starts_at": start,
                            "ends_at": end,
                        },
                        ensure_ascii=False,
                    ),
                    f"appointment.created:{appointment_id}", now, now,
                ),
            )
            row = db.execute(
                "SELECT * FROM appointments WHERE id=? AND tenant_id=?",
                (appointment_id, tenant_id),
            ).fetchone()
        return dict(row)

    def get_appointment_by_idempotency(
        self, tenant_id: str, idempotency_key: str,
    ) -> dict[str, Any] | None:
        """Return one tenant-scoped booking by its idempotency key."""
        with self._connect() as db:
            self._require_tenant(db, tenant_id)
            row = db.execute(
                "SELECT * FROM appointments WHERE tenant_id=? AND idempotency_key=?",
                (tenant_id, idempotency_key),
            ).fetchone()
        return dict(row) if row is not None else None

    def list_appointments(
        self,
        tenant_id: str,
        *,
        status: str | None = None,
        starts_after: str | datetime | None = None,
        starts_before: str | datetime | None = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        if not 1 <= limit <= 100:
            raise ValueError("limit must be between 1 and 100")
        clauses, params = ["appointments.tenant_id=?"], [tenant_id]
        if status is not None:
            if status not in {"scheduled", "cancelled", "completed"}:
                raise ValueError("invalid appointment status")
            clauses.append("status=?")
            params.append(status)
        normalized_after = (
            self._normalize_appointment_datetime(starts_after, "starts_after")
            if starts_after is not None else None
        )
        normalized_before = (
            self._normalize_appointment_datetime(starts_before, "starts_before")
            if starts_before is not None else None
        )
        if (
            normalized_after is not None
            and normalized_before is not None
            and normalized_before <= normalized_after
        ):
            raise ValueError("starts_before must be later than starts_after")
        if normalized_after is not None:
            clauses.append("starts_at>=?")
            params.append(normalized_after)
        if normalized_before is not None:
            clauses.append("starts_at<?")
            params.append(normalized_before)
        params.append(limit)
        with self._connect() as db:
            self._require_tenant(db, tenant_id)
            rows = db.execute(
                f"""SELECT appointments.*,
                           contacts.display_name AS contact_name,
                           contacts.phone AS contact_phone,
                           calls.summary AS call_summary
                    FROM appointments
                    LEFT JOIN contacts
                      ON contacts.id=appointments.contact_id
                     AND contacts.tenant_id=appointments.tenant_id
                    LEFT JOIN calls
                      ON calls.id=appointments.call_id
                     AND calls.tenant_id=appointments.tenant_id
                    WHERE {' AND '.join(clauses)}
                    ORDER BY appointments.starts_at ASC LIMIT ?""",
                params,
            ).fetchall()
        return [dict(row) for row in rows]

    def reschedule_appointment(
        self,
        tenant_id: str,
        appointment_id: str,
        *,
        starts_at: str | datetime,
        ends_at: str | datetime,
    ) -> dict[str, Any]:
        """Move a scheduled booking without exposing an overlap race."""
        start = self._normalize_appointment_datetime(starts_at, "starts_at")
        end = self._normalize_appointment_datetime(ends_at, "ends_at")
        start_dt, end_dt = datetime.fromisoformat(start), datetime.fromisoformat(end)
        duration = (end_dt - start_dt).total_seconds()
        if duration <= 0 or duration > 12 * 60 * 60:
            raise ValueError("appointment duration must be greater than zero and at most 12 hours")
        if start_dt <= datetime.now(timezone.utc):
            raise ValueError("starts_at must be in the future")
        now = _now()
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            current = db.execute(
                "SELECT * FROM appointments WHERE id=? AND tenant_id=?",
                (appointment_id, tenant_id),
            ).fetchone()
            if current is None:
                raise NotFoundError("appointment not found")
            if current["status"] != "scheduled":
                raise ConflictError("only scheduled appointments can be rescheduled")
            expected_duration = current["duration_minutes"]
            if expected_duration is not None and duration != expected_duration * 60:
                raise ConflictError("rescheduled duration must match the original service")
            buffer_before = current["buffer_before_minutes"] or 0
            buffer_after = current["buffer_after_minutes"] or 0
            occupied_start = (start_dt - timedelta(minutes=buffer_before)).isoformat()
            occupied_end = (end_dt + timedelta(minutes=buffer_after)).isoformat()
            if datetime.fromisoformat(occupied_start) <= datetime.now(timezone.utc):
                raise ValueError("service preparation window must be in the future")
            self._validate_appointment_business_hours(
                db, tenant_id, occupied_start, occupied_end
            )
            if current["resource_id"] is not None:
                existing_rows = db.execute(
                    """SELECT id,starts_at,ends_at,buffer_before_minutes,buffer_after_minutes
                       FROM appointments WHERE tenant_id=? AND status='scheduled' AND id<>?
                         AND (resource_id=? OR resource_id IS NULL)""",
                    (tenant_id, appointment_id, current["resource_id"]),
                ).fetchall()
            else:
                existing_rows = db.execute(
                    """SELECT id,starts_at,ends_at,buffer_before_minutes,buffer_after_minutes
                       FROM appointments WHERE tenant_id=? AND status='scheduled' AND id<>?""",
                    (tenant_id, appointment_id),
                ).fetchall()
            for existing in existing_rows:
                existing_start = datetime.fromisoformat(existing["starts_at"]) - timedelta(
                    minutes=existing["buffer_before_minutes"]
                )
                existing_end = datetime.fromisoformat(existing["ends_at"]) + timedelta(
                    minutes=existing["buffer_after_minutes"]
                )
                if datetime.fromisoformat(occupied_start) < existing_end and datetime.fromisoformat(occupied_end) > existing_start:
                    raise ConflictError("appointment time overlaps an existing booking or service buffer")
            db.execute(
                """UPDATE appointments SET starts_at=?,ends_at=?,updated_at=?
                   WHERE id=? AND tenant_id=? AND status='scheduled'""",
                (start, end, now, appointment_id, tenant_id),
            )
            db.execute(
                """INSERT INTO automation_events(
                    id,tenant_id,event_type,payload_json,idempotency_key,
                    status,attempts,created_at,updated_at
                ) VALUES(?,?,?,?,?,'pending',0,?,?)""",
                (
                    _id(), tenant_id, "appointment.rescheduled",
                    json.dumps(
                        {
                            "appointment_id": appointment_id,
                            "service_id": current["service_id"],
                            "resource_id": current["resource_id"],
                            "duration_minutes": current["duration_minutes"],
                            "buffer_before_minutes": buffer_before,
                            "buffer_after_minutes": buffer_after,
                            "previous_starts_at": current["starts_at"],
                            "previous_ends_at": current["ends_at"],
                            "starts_at": start,
                            "ends_at": end,
                        },
                        ensure_ascii=False,
                    ),
                    f"appointment.rescheduled:{appointment_id}:{_id()}",
                    now, now,
                ),
            )
            updated = db.execute(
                "SELECT * FROM appointments WHERE id=? AND tenant_id=?",
                (appointment_id, tenant_id),
            ).fetchone()
        return dict(updated)

    def cancel_appointment(self, tenant_id: str, appointment_id: str) -> dict[str, Any]:
        now = _now()
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT * FROM appointments WHERE id=? AND tenant_id=?",
                (appointment_id, tenant_id),
            ).fetchone()
            if row is None:
                raise NotFoundError("appointment not found")
            if row["status"] != "scheduled":
                raise ConflictError("only scheduled appointments can be cancelled")
            db.execute(
                """UPDATE appointments SET status='cancelled',updated_at=?
                   WHERE id=? AND tenant_id=? AND status='scheduled'""",
                (now, appointment_id, tenant_id),
            )
            db.execute(
                """INSERT INTO automation_events(
                    id,tenant_id,event_type,payload_json,idempotency_key,
                    status,attempts,created_at,updated_at
                ) VALUES(?,?,?,?,?,'pending',0,?,?)""",
                (
                    _id(), tenant_id, "appointment.cancelled",
                    json.dumps({"appointment_id": appointment_id}, ensure_ascii=False),
                    f"appointment.cancelled:{appointment_id}", now, now,
                ),
            )
            updated = db.execute(
                "SELECT * FROM appointments WHERE id=? AND tenant_id=?",
                (appointment_id, tenant_id),
            ).fetchone()
        return dict(updated)

    def consume_agent_api_nonce(self, nonce: str, *, expires_at: str) -> bool:
        """Atomically consume a one-time nonce for signed internal agent requests."""
        clean_nonce = nonce.strip()
        if not clean_nonce or len(clean_nonce) > 128:
            return False
        now = _now()
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute(
                "DELETE FROM agent_api_nonces WHERE expires_at < ?", (now,)
            )
            try:
                db.execute(
                    "INSERT INTO agent_api_nonces(nonce,expires_at,created_at) VALUES(?,?,?)",
                    (clean_nonce, expires_at, now),
                )
            except sqlite3.IntegrityError:
                return False
        return True

    def process_livekit_webhook(
        self, *, event_id: str, event_type: str, room_name: str | None,
        job_id: str | None = None, job_status: str | None = None,
        job_state_updated_at: int | None = None,
    ) -> dict[str, Any]:
        """Record one verified webhook and apply supported call effects once."""
        clean_event_id = event_id.strip()
        if not clean_event_id or len(clean_event_id) > 128:
            raise ValueError("invalid LiveKit event id")
        clean_type = event_type.strip()
        if not clean_type or len(clean_type) > 80:
            raise ValueError("invalid LiveKit event type")
        clean_room = room_name.strip() if room_name else None
        clean_job_id = job_id.strip() if isinstance(job_id, str) else None
        if clean_job_id is not None and (not clean_job_id or len(clean_job_id) > 160):
            raise ValueError("invalid LiveKit job id")
        if job_status not in {None, "pending", "running", "ended"}:
            raise ValueError("invalid LiveKit job status")
        if job_state_updated_at is not None and (
            isinstance(job_state_updated_at, bool)
            or not isinstance(job_state_updated_at, int)
            or job_state_updated_at < 0
        ):
            raise ValueError("invalid LiveKit job state timestamp")
        now = _now()
        with self._connect() as db:
            # Serialize the receipt lookup + insert so concurrent retries cannot
            # both pass the duplicate check before either commits.
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute(
                """SELECT event_type,room_name,processing_status
                   FROM livekit_webhook_events WHERE event_id=?""",
                (clean_event_id,),
            ).fetchone()
            if existing is not None:
                # A genuine provider retry has the same immutable event identity
                # and routing data. Reusing an ID for different content is not a
                # retry and must not be silently acknowledged as one.
                if (
                    existing["event_type"] != clean_type
                    or existing["room_name"] != clean_room
                ):
                    raise ConflictError("LiveKit event id was reused with different event data")
                return {
                    "duplicate": True,
                    "status": existing["processing_status"],
                }

            binding = None
            if clean_room:
                binding = db.execute(
                    """SELECT tenant_id,call_id FROM livekit_room_bindings
                       WHERE room_name=?""",
                    (clean_room,),
                ).fetchone()

            if binding is None:
                processing_status = "unknown_room" if clean_room else "ignored"
            else:
                processing_status = "processed"
                if (
                    clean_type in {"agent_job_pending", "agent_job_started", "agent_job_ended"}
                    and clean_job_id is not None
                    and job_status is not None
                    and job_state_updated_at is not None
                ):
                    # Job events can arrive out of order. LiveKit documents
                    # job.state.updated_at as the ordering key; never let an
                    # older retry overwrite a newer state.
                    db.execute(
                        """UPDATE calls
                           SET agent_job_id=COALESCE(agent_job_id, ?),
                               agent_job_status=?,
                               agent_job_state_updated_at=?
                           WHERE id=? AND tenant_id=?
                             AND (agent_job_id IS NULL OR agent_job_id=?)
                             AND (agent_job_state_updated_at IS NULL
                                  OR agent_job_state_updated_at < ?)""",
                        (
                            clean_job_id, job_status, job_state_updated_at,
                            binding["call_id"], binding["tenant_id"],
                            clean_job_id, job_state_updated_at,
                        ),
                    )
                if clean_type == "room_finished":
                    updated = db.execute(
                        """UPDATE calls
                           SET outcome='completed', ended_at=COALESCE(ended_at, ?)
                           WHERE id=? AND tenant_id=? AND outcome='in_progress'""",
                        (now, binding["call_id"], binding["tenant_id"]),
                    )
                    if updated.rowcount == 1:
                        # The call transition and its automation event share this
                        # transaction: downstream systems never see a completion
                        # event for a call that did not actually transition.
                        db.execute(
                            """INSERT OR IGNORE INTO automation_events(
                                id,tenant_id,event_type,payload_json,idempotency_key,
                                status,attempts,created_at,updated_at
                            ) VALUES(?,?,?,?,?,'pending',0,?,?)""",
                            (
                                _id(),
                                binding["tenant_id"],
                                "call.completed",
                                json.dumps(
                                    {
                                        "call_id": binding["call_id"],
                                        "room_name": clean_room,
                                        "outcome": "completed",
                                        "source": "livekit",
                                    },
                                    ensure_ascii=False,
                                ),
                                f"call.completed:{binding['call_id']}",
                                now,
                                now,
                            ),
                        )
            db.execute(
                """INSERT INTO livekit_webhook_events(
                    event_id,event_type,room_name,processing_status,received_at
                ) VALUES(?,?,?,?,?)""",
                (clean_event_id, clean_type, clean_room, processing_status, now),
            )
        return {"duplicate": False, "status": processing_status}

    def finish_call(
        self, tenant_id: str, call_id: str, *, outcome: str, summary: str | None = None
    ) -> dict[str, Any]:
        if outcome not in {"completed", "missed", "failed"}:
            raise ValueError("invalid final call outcome")
        if summary is not None:
            if not isinstance(summary, str):
                raise ValueError("call summary must be text")
            summary = summary.strip()
            if len(summary) > 2000:
                raise ValueError("call summary exceeds 2000 characters")
            if any(ord(char) < 32 and char not in "\n\t" for char in summary) or "\x7f" in summary:
                raise ValueError("call summary contains unsupported control characters")
            summary = summary or None
        with self._connect() as db:
            cursor = db.execute(
                """UPDATE calls SET outcome=?, ended_at=?, summary=?
                   WHERE id=? AND tenant_id=? AND outcome='in_progress'""",
                (outcome, _now(), summary, call_id, tenant_id),
            )
            if cursor.rowcount == 0:
                exists = db.execute(
                    "SELECT 1 FROM calls WHERE id=? AND tenant_id=?",
                    (call_id, tenant_id),
                ).fetchone()
                if exists is None:
                    raise NotFoundError("call not found")
                raise ConflictError("call is already finalized")
            # Final call outcomes become downstream automation events atomically.
            # The webhook path has its own guarded transition and emits call.completed
            # only when it changes an in-progress call.
            db.execute(
                """INSERT OR IGNORE INTO automation_events(
                    id,tenant_id,event_type,payload_json,idempotency_key,
                    status,attempts,created_at,updated_at
                ) VALUES(?,?,?,?,?,'pending',0,?,?)""",
                (
                    _id(),
                    tenant_id,
                    f"call.{outcome}",
                    json.dumps(
                        {
                            "call_id": call_id,
                            "outcome": outcome,
                            "source": "backend",
                        },
                        ensure_ascii=False,
                    ),
                    f"call.{outcome}:{call_id}",
                    _now(),
                    _now(),
                ),
            )
            row = db.execute(
                "SELECT * FROM calls WHERE id=? AND tenant_id=?", (call_id, tenant_id)
            ).fetchone()
        return dict(row)

    def create_request(
        self, tenant_id: str, *, category: str, description: str,
        contact_id: str | None = None, call_id: str | None = None,
        urgency: str = "normal", preferred_contact_time: str | None = None,
        idempotency_key: str | None = None
    ) -> dict[str, Any]:
        if not category.strip() or not description.strip():
            raise ValueError("category and description are required")
        if urgency not in {"low", "normal", "high", "emergency"}:
            raise ValueError("invalid urgency")
        request_id, now = _id(), _now()
        with self._connect() as db:
            # Acquire the SQLite write reservation before checking the key.
            # Otherwise two concurrent requests can both observe no row; the
            # unique constraint prevents duplication but turns one valid retry
            # into an IntegrityError/HTTP 404 instead of returning the winner.
            db.execute("BEGIN IMMEDIATE")
            self._require_tenant(db, tenant_id)
            if idempotency_key:
                existing = db.execute(
                    """SELECT * FROM service_requests
                       WHERE tenant_id=? AND idempotency_key=?""",
                    (tenant_id, idempotency_key),
                ).fetchone()
                if existing is not None:
                    expected = {
                        "contact_id": contact_id,
                        "call_id": call_id,
                        "category": category.strip(),
                        "description": description.strip(),
                        "urgency": urgency,
                        "preferred_contact_time": preferred_contact_time,
                    }
                    if any(existing[key] != value for key, value in expected.items()):
                        raise ConflictError(
                            "idempotency key already used with a different request"
                        )
                    return dict(existing)
            db.execute(
                """INSERT INTO service_requests(
                    id,tenant_id,contact_id,call_id,idempotency_key,category,description,
                    urgency,status,preferred_contact_time,created_at,updated_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
                (request_id, tenant_id, contact_id, call_id, idempotency_key,
                 category.strip(), description.strip(), urgency, "new",
                 preferred_contact_time, now, now),
            )
            # The outbox event is committed atomically with the request. A future
            # worker can deliver it to n8n/webhooks without losing committed events.
            event_id = _id()
            db.execute(
                """INSERT INTO automation_events(
                    id,tenant_id,event_type,payload_json,idempotency_key,
                    status,attempts,created_at,updated_at
                ) VALUES(?,?,?,?,?,'pending',0,?,?)""",
                (event_id, tenant_id, "service_request.created",
                 json.dumps({"request_id": request_id, "category": category.strip(),
                             "urgency": urgency}, ensure_ascii=False),
                 f"service_request.created:{request_id}", now, now),
            )
            row = db.execute(
                "SELECT * FROM service_requests WHERE id=? AND tenant_id=?",
                (request_id, tenant_id),
            ).fetchone()
        return dict(row)

    def list_requests(
        self, tenant_id: str, *, status: str | None = None, limit: int = 50
    ) -> list[dict[str, Any]]:
        if not 1 <= limit <= 100:
            raise ValueError("limit must be between 1 and 100")
        with self._connect() as db:
            self._require_tenant(db, tenant_id)
            query = """
                SELECT sr.*, contacts.display_name AS contact_name,
                       contacts.phone AS contact_phone, calls.summary AS call_summary
                FROM service_requests sr
                LEFT JOIN contacts
                  ON contacts.id=sr.contact_id AND contacts.tenant_id=sr.tenant_id
                LEFT JOIN calls
                  ON calls.id=sr.call_id AND calls.tenant_id=sr.tenant_id
                WHERE sr.tenant_id=?
            """
            params: list[Any] = [tenant_id]
            if status is not None:
                query += " AND sr.status=?"
                params.append(status)
            query += " ORDER BY sr.created_at DESC LIMIT ?"
            params.append(limit)
            rows = db.execute(query, params).fetchall()
        return [dict(row) for row in rows]

    def change_request_status(
        self, tenant_id: str, request_id: str, new_status: str
    ) -> dict[str, Any]:
        """Change a request state and enqueue its automation event atomically."""
        transitions = {
            "new": {"in_progress", "cancelled"},
            "in_progress": {"waiting", "resolved", "cancelled"},
            "waiting": {"in_progress", "resolved", "cancelled"},
            "resolved": set(),
            "cancelled": set(),
        }
        with self._connect() as db:
            # Serialize read/validate/write so concurrent operators cannot both
            # apply a transition based on the same stale status.
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                """SELECT * FROM service_requests WHERE id=? AND tenant_id=?""",
                (request_id, tenant_id),
            ).fetchone()
            if row is None:
                raise NotFoundError("service request not found")
            previous_status = row["status"]
            if new_status not in transitions[previous_status]:
                raise ConflictError(
                    f"cannot change request from {previous_status} to {new_status}"
                )

            now = _now()
            db.execute(
                """UPDATE service_requests SET status=?,updated_at=?
                   WHERE id=? AND tenant_id=?""",
                (new_status, now, request_id, tenant_id),
            )
            # Keep the event in the same transaction as the state transition.
            # Only identifiers and state values are emitted; no customer PII.
            db.execute(
                """INSERT INTO automation_events(
                    id,tenant_id,event_type,payload_json,idempotency_key,
                    status,attempts,created_at,updated_at
                ) VALUES(?,?,?,?,?,'pending',0,?,?)""",
                (
                    _id(),
                    tenant_id,
                    "service_request.status_changed",
                    json.dumps(
                        {
                            "request_id": request_id,
                            "previous_status": previous_status,
                            "status": new_status,
                        },
                        ensure_ascii=False,
                    ),
                    f"service_request.status_changed:{request_id}:{now}",
                    now,
                    now,
                ),
            )
            updated = db.execute(
                "SELECT * FROM service_requests WHERE id=? AND tenant_id=?",
                (request_id, tenant_id),
            ).fetchone()
        return dict(updated)

    def claim_next_automation_event(
        self, *, max_attempts: int = 5
    ) -> dict[str, Any] | None:
        """Lease the oldest due event and dead-letter repeatedly abandoned leases."""
        if max_attempts < 1:
            raise ValueError("max_attempts must be positive")
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            now = _now()
            stale_before = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()

            # A worker may crash after claiming an event without reporting a
            # delivery failure. Bound those crash/reclaim cycles as well.
            db.execute(
                """UPDATE automation_events
                   SET status='failed',last_error='worker_lease_expired:max_attempts',
                       locked_at=NULL,updated_at=?
                   WHERE status='processing' AND locked_at IS NOT NULL
                     AND locked_at<? AND attempts>=?""",
                (now, stale_before, max_attempts),
            )
            row = db.execute(
                """SELECT * FROM automation_events
                   WHERE (status='pending' AND available_at<=?)
                      OR (status='processing' AND locked_at IS NOT NULL
                          AND locked_at<? AND attempts<?)
                   ORDER BY created_at ASC LIMIT 1""",
                (now, stale_before, max_attempts),
            ).fetchone()
            if row is None:
                return None
            db.execute(
                """UPDATE automation_events
                   SET status='processing',attempts=attempts+1,locked_at=?,updated_at=?
                   WHERE id=? AND tenant_id=?""",
                (now, now, row["id"], row["tenant_id"]),
            )
            claimed = db.execute(
                """SELECT * FROM automation_events WHERE id=? AND tenant_id=?""",
                (row["id"], row["tenant_id"]),
            ).fetchone()
        result = dict(claimed)
        result["payload"] = json.loads(result.pop("payload_json"))
        return result

    def mark_automation_event_delivered(
        self, tenant_id: str, event_id: str, *, delivery_ref: str | None = None
    ) -> None:
        with self._connect() as db:
            cursor = db.execute(
                """UPDATE automation_events
                   SET status='delivered',delivery_ref=?,last_error=NULL,
                       locked_at=NULL,updated_at=?
                   WHERE id=? AND tenant_id=? AND status='processing'""",
                (delivery_ref, _now(), event_id, tenant_id),
            )
            if cursor.rowcount == 0:
                raise NotFoundError("processing automation event not found")

    def retry_automation_event(
        self, tenant_id: str, event_id: str, *, error: str, max_attempts: int = 5,
        retry_delay_seconds: int = 2
    ) -> str:
        if max_attempts < 1 or retry_delay_seconds < 0:
            raise ValueError("max_attempts must be positive and retry delay non-negative")
        with self._connect() as db:
            row = db.execute(
                """SELECT attempts FROM automation_events
                   WHERE id=? AND tenant_id=? AND status='processing'""",
                (event_id, tenant_id),
            ).fetchone()
            if row is None:
                raise NotFoundError("processing automation event not found")
            now_dt = datetime.now(timezone.utc)
            status = "failed" if row["attempts"] >= max_attempts else "pending"
            delay = min(retry_delay_seconds * (2 ** max(0, row["attempts"] - 1)), 300)
            available_at = (now_dt + timedelta(seconds=delay)).isoformat()
            now = now_dt.isoformat()
            db.execute(
                """UPDATE automation_events
                   SET status=?,last_error=?,locked_at=NULL,available_at=?,updated_at=?
                   WHERE id=? AND tenant_id=?""",
                (status, error[:1000], available_at, now, event_id, tenant_id),
            )
        return status


    def register_whatsapp_phone_binding(
        self, tenant_id: str, phone_number_id: str, *,
        verified_at: str, display_phone_number: str | None = None,
    ) -> dict[str, Any]:
        """Register a provider phone ID after a trusted admin has completed Meta onboarding."""
        if not isinstance(phone_number_id, str) or not re.fullmatch(r"[0-9]{1,32}", phone_number_id):
            raise ValueError("invalid WhatsApp phone number ID")
        if not isinstance(verified_at, str) or not verified_at.strip() or len(verified_at) > 64:
            raise ValueError("a verified timestamp is required")
        try:
            verified_time = datetime.fromisoformat(verified_at.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError("verified_at must be an ISO-8601 timestamp") from exc
        if verified_time.tzinfo is None or verified_time.utcoffset() is None:
            raise ValueError("verified_at must include a timezone")
        if display_phone_number is not None:
            if not isinstance(display_phone_number, str) or len(display_phone_number) > 32:
                raise ValueError("invalid display phone number")
            if not re.fullmatch(r"\+?[0-9 ()-]{7,32}", display_phone_number):
                raise ValueError("invalid display phone number")
        now = _now()
        with self._connect() as db:
            self._require_tenant(db, tenant_id)
            try:
                db.execute(
                    """INSERT INTO whatsapp_phone_bindings
                       (phone_number_id,tenant_id,display_phone_number,status,verified_at,created_at,updated_at)
                       VALUES(?,?,?,'active',?,?,?)""",
                    (phone_number_id, tenant_id, display_phone_number, verified_at, now, now),
                )
            except sqlite3.IntegrityError as exc:
                raise ConflictError("WhatsApp phone number is already bound") from exc
            row = db.execute(
                "SELECT * FROM whatsapp_phone_bindings WHERE phone_number_id=? AND tenant_id=?",
                (phone_number_id, tenant_id),
            ).fetchone()
        return dict(row)

    def set_whatsapp_phone_binding_status(
        self, tenant_id: str, phone_number_id: str, status: str
    ) -> dict[str, Any]:
        if status not in {"active", "disabled"}:
            raise ValueError("invalid WhatsApp phone binding status")
        now = _now()
        with self._connect() as db:
            cursor = db.execute(
                """UPDATE whatsapp_phone_bindings SET status=?,updated_at=?
                   WHERE tenant_id=? AND phone_number_id=?""",
                (status, now, tenant_id, phone_number_id),
            )
            if cursor.rowcount == 0:
                raise NotFoundError("WhatsApp phone binding not found")
            row = db.execute(
                "SELECT * FROM whatsapp_phone_bindings WHERE tenant_id=? AND phone_number_id=?",
                (tenant_id, phone_number_id),
            ).fetchone()
        return dict(row)

    def store_whatsapp_inbound_message(
        self, tenant_id: str, *,
        phone_number_id: str, provider_message_id: str, sender_wa_id: str,
        provider_timestamp: int, message_type: str, text_body: str | None = None,
        media_id: str | None = None, media_mime_type: str | None = None,
        media_filename: str | None = None,
    ) -> dict[str, Any]:
        """Atomically persist an inbound event after signature validation and tenant binding."""
        if not re.fullmatch(r"[0-9]{1,32}", str(phone_number_id)):
            raise ValueError("invalid WhatsApp phone number ID")
        if not re.fullmatch(r"[A-Za-z0-9._:-]{1,254}={0,2}", str(provider_message_id)):
            raise ValueError("invalid provider message ID")
        if not re.fullmatch(r"[0-9]{6,20}", str(sender_wa_id)):
            raise ValueError("invalid WhatsApp sender ID")
        if not isinstance(provider_timestamp, int) or isinstance(provider_timestamp, bool) or provider_timestamp <= 0:
            raise ValueError("invalid provider timestamp")
        if message_type not in {"text", "image", "document", "audio", "video", "sticker", "interactive", "button", "location", "contacts", "reaction", "unsupported"}:
            raise ValueError("unsupported WhatsApp message type")
        if text_body is not None and (not isinstance(text_body, str) or len(text_body) > 4096):
            raise ValueError("invalid WhatsApp message text")
        if media_id is not None and (not isinstance(media_id, str) or not re.fullmatch(r"[A-Za-z0-9._:-]{1,254}={0,2}", media_id)):
            raise ValueError("invalid WhatsApp media ID")
        if media_mime_type is not None and (not isinstance(media_mime_type, str) or len(media_mime_type) > 120 or "/" not in media_mime_type):
            raise ValueError("invalid WhatsApp media MIME type")
        if media_filename is not None and (not isinstance(media_filename, str) or len(media_filename) > 255 or any(ord(ch) < 32 for ch in media_filename)):
            raise ValueError("invalid WhatsApp media filename")
        now = _now()
        with self._connect() as db:
            binding = db.execute(
                """SELECT phone_number_id FROM whatsapp_phone_bindings
                   WHERE tenant_id=? AND phone_number_id=? AND status='active'""",
                (tenant_id, phone_number_id),
            ).fetchone()
            if binding is None:
                raise NotFoundError("active WhatsApp phone binding not found")
            existing = db.execute(
                """SELECT m.*,c.customer_wa_id FROM whatsapp_messages m
                   JOIN whatsapp_conversations c
                     ON c.id=m.conversation_id AND c.tenant_id=m.tenant_id
                   WHERE m.tenant_id=? AND m.provider_message_id=?""",
                (tenant_id, provider_message_id),
            ).fetchone()
            if existing is not None:
                return {**dict(existing), "duplicate": True}
            conversation = db.execute(
                """SELECT * FROM whatsapp_conversations
                   WHERE tenant_id=? AND phone_number_id=? AND customer_wa_id=?""",
                (tenant_id, phone_number_id, sender_wa_id),
            ).fetchone()
            contact_id = None
            # WhatsApp profile display names are untrusted; only match an existing
            # contact by exact normalized phone digits, never create identity data from them.
            contact_rows = db.execute(
                "SELECT id,phone FROM contacts WHERE tenant_id=? AND phone IS NOT NULL",
                (tenant_id,),
            ).fetchall()
            matches = [
                row for row in contact_rows
                if "".join(ch for ch in str(row["phone"]) if ch.isdigit()) == sender_wa_id
            ]
            if len(matches) == 1:
                contact_id = matches[0]["id"]
            elif len(matches) > 1:
                raise ConflictError("multiple contacts match this WhatsApp sender")
            if conversation is None:
                conversation_id = _id()
                db.execute(
                    """INSERT INTO whatsapp_conversations
                       (id,tenant_id,phone_number_id,contact_id,customer_wa_id,status,last_message_at,created_at,updated_at)
                       VALUES(?,?,?,?,?,'open',?,?,?)""",
                    (conversation_id, tenant_id, phone_number_id, contact_id, sender_wa_id, now, now, now),
                )
            else:
                conversation_id = conversation["id"]
                if conversation["contact_id"] is None and contact_id is not None:
                    db.execute(
                        """UPDATE whatsapp_conversations SET contact_id=?,last_message_at=?,updated_at=?
                           WHERE id=? AND tenant_id=?""",
                        (contact_id, now, now, conversation_id, tenant_id),
                    )
                else:
                    db.execute(
                        """UPDATE whatsapp_conversations SET last_message_at=?,updated_at=?
                           WHERE id=? AND tenant_id=?""",
                        (now, now, conversation_id, tenant_id),
                    )
            message_id = _id()
            db.execute(
                """INSERT INTO whatsapp_messages
                   (id,tenant_id,conversation_id,provider_message_id,direction,message_type,text_body,
                    media_id,media_mime_type,media_filename,delivery_status,provider_timestamp,created_at,updated_at)
                   VALUES(?,?,?,?,'inbound',?,?,?,?,?,'received',?,?,?)""",
                (message_id, tenant_id, conversation_id, provider_message_id, message_type,
                 text_body, media_id, media_mime_type, media_filename, provider_timestamp, now, now),
            )
            event_key = "message:" + provider_message_id
            db.execute(
                """INSERT INTO whatsapp_webhook_events
                   (id,tenant_id,phone_number_id,event_key,event_type,provider_message_id,received_at)
                   VALUES(?,?,?,?,?,?,?)""",
                (_id(), tenant_id, phone_number_id, event_key, "message", provider_message_id, now),
            )
            message = db.execute(
                "SELECT * FROM whatsapp_messages WHERE id=? AND tenant_id=?",
                (message_id, tenant_id),
            ).fetchone()
        return {**dict(message), "customer_wa_id": sender_wa_id, "duplicate": False}

    def apply_whatsapp_delivery_status(
        self, tenant_id: str, *, phone_number_id: str, provider_message_id: str,
        recipient_wa_id: str, provider_timestamp: int, status: str,
        error_code: int | None = None,
    ) -> dict[str, Any]:
        """Apply monotonic provider delivery updates without downgrading read/delivered states."""
        if status not in {"sent", "delivered", "read", "failed"}:
            raise ValueError("invalid WhatsApp delivery status")
        if not re.fullmatch(r"[0-9]{1,32}", str(phone_number_id)) or not re.fullmatch(r"[A-Za-z0-9._:-]{1,254}={0,2}", str(provider_message_id)):
            raise ValueError("invalid WhatsApp status identifiers")
        if not re.fullmatch(r"[0-9]{6,20}", str(recipient_wa_id)):
            raise ValueError("invalid WhatsApp recipient ID")
        if not isinstance(provider_timestamp, int) or isinstance(provider_timestamp, bool) or provider_timestamp <= 0:
            raise ValueError("invalid provider timestamp")
        if error_code is not None and (not isinstance(error_code, int) or isinstance(error_code, bool) or error_code < 0):
            raise ValueError("invalid WhatsApp error code")
        now = _now()
        rank = {"queued": 0, "sent": 1, "delivered": 2, "read": 3, "failed": -1}
        with self._connect() as db:
            binding = db.execute(
                """SELECT phone_number_id FROM whatsapp_phone_bindings
                   WHERE tenant_id=? AND phone_number_id=? AND status='active'""",
                (tenant_id, phone_number_id),
            ).fetchone()
            if binding is None:
                raise NotFoundError("active WhatsApp phone binding not found")
            row = db.execute(
                """SELECT m.*,c.customer_wa_id FROM whatsapp_messages m
                   JOIN whatsapp_conversations c
                     ON c.id=m.conversation_id AND c.tenant_id=m.tenant_id
                   WHERE m.tenant_id=? AND m.provider_message_id=?""",
                (tenant_id, provider_message_id),
            ).fetchone()
            if row is None:
                raise NotFoundError("WhatsApp outbound message not found")
            if row["direction"] != "outbound" or row["customer_wa_id"] != recipient_wa_id:
                raise ConflictError("WhatsApp delivery status does not match the outbound message")
            current = row["delivery_status"]
            new_status = current
            if current not in {"read", "delivered", "failed"}:
                if status == "failed":
                    if current not in {"failed"}:
                        new_status = "failed"
                elif rank.get(status, -2) > rank.get(current, -2):
                    new_status = status
            if new_status != current:
                db.execute(
                    """UPDATE whatsapp_messages SET delivery_status=?,updated_at=?
                       WHERE tenant_id=? AND provider_message_id=?""",
                    (new_status, now, tenant_id, provider_message_id),
                )
            event_key = f"status:{provider_message_id}:{status}:{provider_timestamp}"
            db.execute(
                """INSERT OR IGNORE INTO whatsapp_webhook_events
                   (id,tenant_id,phone_number_id,event_key,event_type,provider_message_id,received_at)
                   VALUES(?,?,?,?,?,?,?)""",
                (_id(), tenant_id, phone_number_id, event_key, "status", provider_message_id, now),
            )
            updated = db.execute(
                "SELECT * FROM whatsapp_messages WHERE tenant_id=? AND provider_message_id=?",
                (tenant_id, provider_message_id),
            ).fetchone()
        return dict(updated)

    def list_whatsapp_conversations(
        self, tenant_id: str, *, status: str | None = "open", limit: int = 50
    ) -> list[dict[str, Any]]:
        if status not in {None, "open", "closed"} or not 1 <= limit <= 100:
            raise ValueError("invalid WhatsApp inbox filters")
        with self._connect() as db:
            self._require_tenant(db, tenant_id)
            where = "WHERE c.tenant_id=?"
            params: list[Any] = [tenant_id]
            if status is not None:
                where += " AND c.status=?"
                params.append(status)
            params.append(limit)
            rows = db.execute(
                f"""SELECT c.*,b.display_phone_number,
                           (SELECT m.text_body FROM whatsapp_messages m
                            WHERE m.tenant_id=c.tenant_id AND m.conversation_id=c.id
                            ORDER BY m.provider_timestamp DESC,m.created_at DESC LIMIT 1) AS last_message_preview,
                           (SELECT m.direction FROM whatsapp_messages m
                            WHERE m.tenant_id=c.tenant_id AND m.conversation_id=c.id
                            ORDER BY m.provider_timestamp DESC,m.created_at DESC LIMIT 1) AS last_message_direction
                    FROM whatsapp_conversations c
                    JOIN whatsapp_phone_bindings b ON b.phone_number_id=c.phone_number_id
                    {where}
                    ORDER BY c.last_message_at DESC LIMIT ?""",
                params,
            ).fetchall()
        return [dict(row) for row in rows]

    def list_whatsapp_messages(
        self, tenant_id: str, conversation_id: str, *, limit: int = 100
    ) -> list[dict[str, Any]]:
        if not 1 <= limit <= 200:
            raise ValueError("limit must be between 1 and 200")
        with self._connect() as db:
            self._require_tenant(db, tenant_id)
            rows = db.execute(
                """SELECT * FROM whatsapp_messages
                   WHERE tenant_id=? AND conversation_id=?
                   ORDER BY provider_timestamp,created_at LIMIT ?""",
                (tenant_id, conversation_id, limit),
            ).fetchall()
        return [dict(row) for row in rows]

    @staticmethod
    def _require_tenant(db: sqlite3.Connection, tenant_id: str) -> None:
        if db.execute("SELECT 1 FROM organizations WHERE id=?", (tenant_id,)).fetchone() is None:
            raise NotFoundError("organization not found")
