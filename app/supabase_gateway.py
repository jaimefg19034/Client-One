"""Supabase Auth and PostgREST gateway used by the v2 API.

User-scoped calls forward the caller's Supabase access token so PostgreSQL RLS
remains the authorization boundary. A separately configured sb_secret_* key
is accepted only for narrowly scoped server-to-server LiveKit RPCs and is sent
only in the apikey header; it is never returned to the frontend.
"""
from __future__ import annotations

import asyncio
import hashlib
import os
import re
import time
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

import httpx


class SupabaseNotConfigured(RuntimeError):
    """Raised when the Supabase public connection settings are incomplete."""


class SupabaseAuthError(RuntimeError):
    """Provider error with a deliberately sanitized public status."""

    def __init__(self, message: str, status_code: int = 502):
        super().__init__(message)
        self.status_code = status_code


@dataclass(frozen=True)
class SupabaseSettings:
    url: str
    publishable_key: str
    app_url: str | None = None
    secret_key: str | None = None

    @classmethod
    def from_env(cls) -> "SupabaseSettings | None":
        url = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
        key = os.getenv("SUPABASE_PUBLISHABLE_KEY", "").strip()
        app_url = os.getenv("CLIENT_ONE_APP_URL", "").strip() or None
        secret_key = os.getenv("SUPABASE_SECRET_KEY", "").strip() or None
        if not url and not key and not secret_key:
            return None
        if not url or not key:
            raise SupabaseNotConfigured("SUPABASE_URL and SUPABASE_PUBLISHABLE_KEY must be configured together")
        parsed = urlsplit(url)
        if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise SupabaseNotConfigured("SUPABASE_URL must be a clean HTTPS project URL")
        if key.startswith("sb_secret_") or "service_role" in key.lower():
            raise SupabaseNotConfigured("Only a Supabase publishable key may be used by this client")
        if len(key) < 20:
            raise SupabaseNotConfigured("SUPABASE_PUBLISHABLE_KEY is invalid")
        if secret_key is not None and (not secret_key.startswith("sb_secret_") or len(secret_key) < 24):
            raise SupabaseNotConfigured("SUPABASE_SECRET_KEY must be a Supabase sb_secret_ key")
        if app_url:
            app = urlsplit(app_url)
            local_http = app.scheme == "http" and app.hostname in {"localhost", "127.0.0.1", "::1"}
            if (app.scheme != "https" and not local_http) or not app.hostname or app.username or app.password or app.query or app.fragment:
                raise SupabaseNotConfigured("CLIENT_ONE_APP_URL must be HTTPS (except localhost)")
            app_url = app_url.rstrip("/")
        return cls(url=url, publishable_key=key, app_url=app_url, secret_key=secret_key)


class SupabaseGateway:
    def __init__(self, settings: SupabaseSettings, client: httpx.AsyncClient | None = None):
        self.settings = settings
        self._client = client or httpx.AsyncClient(timeout=httpx.Timeout(8.0, connect=3.0))
        self._owns_client = client is None
        self._user_cache: dict[str, tuple[float, dict[str, Any]]] = {}
        self._user_inflight: dict[str, asyncio.Task[dict[str, Any]]] = {}
        self._membership_cache: dict[str, tuple[float, dict[str, Any]]] = {}
        self._membership_inflight: dict[str, asyncio.Task[dict[str, Any]]] = {}

    @staticmethod
    def _discard_inflight(
        tasks: dict[str, asyncio.Task[Any]], key: str, completed: asyncio.Task[Any]
    ) -> None:
        """Remove a completed shared task without deleting a newer replacement."""
        if tasks.get(key) is completed:
            tasks.pop(key, None)

    async def close(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    async def ping(self) -> bool:
        """Check that the configured Supabase REST gateway is reachable."""
        await self._request("GET", "/rest/v1/")
        return True

    def _headers(self, access_token: str | None = None) -> dict[str, str]:
        headers = {"apikey": self.settings.publishable_key, "Accept": "application/json"}
        if access_token:
            headers["Authorization"] = "Bearer " + access_token
        return headers

    async def _request(
        self,
        method: str,
        path: str,
        *,
        access_token: str | None = None,
        json_body: dict[str, Any] | None = None,
        params: dict[str, str] | None = None,
        extra_headers: dict[str, str] | None = None,
    ) -> Any:
        headers = self._headers(access_token)
        if extra_headers:
            headers.update(extra_headers)
        try:
            response = await self._client.request(
                method,
                self.settings.url + path,
                headers=headers,
                json=json_body,
                params=params,
            )
        except httpx.TimeoutException as exc:
            raise SupabaseAuthError("Supabase authentication service timed out") from exc
        except httpx.HTTPError as exc:
            raise SupabaseAuthError("Supabase authentication service is unavailable") from exc
        if response.status_code >= 400:
            # Never surface provider response bodies; they can contain identifiers
            # or details that should not be reflected to unauthenticated callers.
            if path.startswith("/rest/v1/"):
                if response.status_code in {400, 422}:
                    message = "database rejected the supplied values"
                elif response.status_code == 401:
                    message = "invalid or expired authentication"
                elif response.status_code == 403:
                    message = "insufficient database permissions"
                elif response.status_code == 404:
                    message = "database resource not found"
                elif response.status_code == 409:
                    if path.endswith("/rpc/create_organization"):
                        message = "company identifier already exists"
                    elif path.endswith("/rpc/create_appointment") or path.endswith("/rpc/reschedule_appointment"):
                        message = "time slot is no longer available"
                    else:
                        message = "database conflict"
                elif response.status_code == 429:
                    message = "database request rate limit reached"
                else:
                    message = "database operation failed"
            elif response.status_code in {400, 422}:
                message = "invalid authentication request"
            elif response.status_code == 401:
                message = "invalid or expired authentication"
            elif response.status_code == 429:
                message = "too many authentication attempts"
            elif response.status_code == 409:
                message = "resource already exists"
            else:
                message = "authentication service rejected the request"
            raise SupabaseAuthError(message, response.status_code)
        if response.status_code == 204 or not response.content:
            return None
        try:
            return response.json()
        except ValueError as exc:
            raise SupabaseAuthError("authentication service returned an invalid response") from exc

    async def service_rpc(self, function_name: str, arguments: dict[str, Any]) -> Any:
        """Call a server-only RPC with an sb_secret_* key and no bearer token."""
        secret_key = self.settings.secret_key
        if not secret_key:
            raise SupabaseNotConfigured("SUPABASE_SECRET_KEY is required for LiveKit persistence")
        if not re.fullmatch(r"[a-z][a-z0-9_]{0,62}", function_name):
            raise SupabaseNotConfigured("invalid internal database function")
        return await self._request(
            "POST",
            "/rest/v1/rpc/" + function_name,
            json_body=arguments,
            extra_headers={"apikey": secret_key},
        )

    async def check_auth_rate_limit_ready(self) -> bool:
        """Verify the shared limiter RPC and its backing table are installed."""
        result = await self.service_rpc("auth_rate_limit_health", {})
        if result is not True:
            raise SupabaseAuthError("shared authentication rate limiter is not ready")
        return True

    async def consume_auth_rate_limit(
        self, bucket_hash: str, *, limit: int, window_seconds: int, block_seconds: int
    ) -> dict[str, Any]:
        """Consume one shared Postgres auth-rate-limit bucket using the server-only key."""
        if not re.fullmatch(r"[a-f0-9]{64}", bucket_hash):
            raise ValueError("invalid rate-limit bucket hash")
        result = await self.service_rpc("consume_auth_rate_limit", {
            "p_bucket_hash": bucket_hash,
            "p_limit": limit,
            "p_window_seconds": window_seconds,
            "p_block_seconds": block_seconds,
        })
        if isinstance(result, list) and len(result) == 1:
            result = result[0]
        if (
            not isinstance(result, dict)
            or not isinstance(result.get("allowed"), bool)
            or not isinstance(result.get("retry_after_seconds"), int)
        ):
            raise SupabaseAuthError("database returned an invalid rate-limit result")
        return {
            "allowed": result["allowed"],
            "retry_after_seconds": max(0, result["retry_after_seconds"]),
        }

    @property
    def service_rpc_ready(self) -> bool:
        return bool(self.settings.secret_key)

    async def service_select(self, table_name: str, params: dict[str, str]) -> list[dict[str, Any]]:
        """Read a small allowlisted set of tables for trusted server workflows."""
        allowed = {
            "business_profiles", "service_catalog", "schedulable_resources",
            "service_resource_eligibility", "appointments", "calendar_exceptions",
        }
        if table_name not in allowed:
            raise SupabaseNotConfigured("table is not available to the internal service")
        if not self.settings.secret_key:
            raise SupabaseNotConfigured("SUPABASE_SECRET_KEY is required for internal database reads")
        result = await self._request(
            "GET", "/rest/v1/" + table_name,
            params=params,
            extra_headers={"apikey": self.settings.secret_key},
        )
        if not isinstance(result, list) or any(not isinstance(item, dict) for item in result):
            raise SupabaseAuthError("database returned an invalid internal query result")
        return result

    async def sign_up(self, email: str, password: str) -> dict[str, Any]:
        body: dict[str, Any] = {"email": email, "password": password}
        params = {"redirect_to": self.settings.app_url + "/auth/confirm"} if self.settings.app_url else None
        result = await self._request("POST", "/auth/v1/signup", params=params, json_body=body)
        return result if isinstance(result, dict) else {}

    async def sign_in(self, email: str, password: str) -> dict[str, Any]:
        result = await self._request(
            "POST", "/auth/v1/token",
            params={"grant_type": "password"},
            json_body={"email": email, "password": password},
        )
        if not isinstance(result, dict) or not result.get("access_token") or not result.get("refresh_token"):
            raise SupabaseAuthError("authentication service returned an incomplete session")
        return result

    async def refresh(self, refresh_token: str) -> dict[str, Any]:
        result = await self._request(
            "POST", "/auth/v1/token",
            params={"grant_type": "refresh_token"},
            json_body={"refresh_token": refresh_token},
        )
        if not isinstance(result, dict) or not result.get("access_token") or not result.get("refresh_token"):
            raise SupabaseAuthError("authentication service returned an incomplete session")
        return result

    async def sign_out(self, access_token: str) -> None:
        await self._request("POST", "/auth/v1/logout", access_token=access_token)
        token_hash = hashlib.sha256(access_token.encode()).hexdigest()
        self._user_cache.pop(token_hash, None)
        for key in [key for key in self._membership_cache if key.startswith(token_hash + ":")]:
            self._membership_cache.pop(key, None)

    async def recover(self, email: str) -> None:
        body: dict[str, Any] = {"email": email}
        params = {"redirect_to": self.settings.app_url + "/auth/"} if self.settings.app_url else None
        await self._request("POST", "/auth/v1/recover", params=params, json_body=body)

    async def update_password(self, access_token: str, password: str) -> dict[str, Any]:
        result = await self._request(
            "PUT", "/auth/v1/user",
            access_token=access_token,
            json_body={"password": password},
        )
        return result if isinstance(result, dict) else {}

    async def _load_user(self, access_token: str) -> dict[str, Any]:
        result = await self._request("GET", "/auth/v1/user", access_token=access_token)
        if not isinstance(result, dict) or not result.get("id") or not result.get("email"):
            raise SupabaseAuthError("invalid or expired authentication", 401)
        return result

    async def get_user(self, access_token: str) -> dict[str, Any]:
        key = hashlib.sha256(access_token.encode()).hexdigest()
        now = time.monotonic()
        cached = self._user_cache.get(key)
        if cached and cached[0] > now:
            return dict(cached[1])
        task = self._user_inflight.get(key)
        if task is None:
            task = asyncio.create_task(self._load_user(access_token))
            self._user_inflight[key] = task
            task.add_done_callback(
                lambda completed: self._discard_inflight(self._user_inflight, key, completed)
            )
        try:
            # A disconnected HTTP request must not cancel verification shared by
            # other requests using the same bearer token.
            user = await asyncio.shield(task)
            self._user_cache[key] = (time.monotonic() + 5.0, dict(user))
            if len(self._user_cache) > 1024:
                self._user_cache.clear()
            return dict(user)
        finally:
            if self._user_inflight.get(key) is task and task.done():
                self._user_inflight.pop(key, None)

    async def rest_select(
        self, access_token: str, table: str, params: dict[str, str]
    ) -> list[dict[str, Any]]:
        if table not in {
            "organizations", "memberships", "business_profiles", "contacts",
            "calls_with_contacts", "service_requests_with_context",
            "appointments_with_context", "service_catalog", "schedulable_resources",
            "calendar_exceptions", "service_resource_eligibility", "livekit_tool_events",
            "whatsapp_phone_bindings", "whatsapp_conversations", "whatsapp_messages",
        }:
            raise ValueError("unsupported Supabase table")
        result = await self._request(
            "GET", "/rest/v1/" + table, access_token=access_token, params=params
        )
        if not isinstance(result, list):
            raise SupabaseAuthError("database returned an invalid list")
        return result

    async def rest_insert(
        self, access_token: str, table: str, row: dict[str, Any]
    ) -> dict[str, Any]:
        if table not in {"contacts", "service_requests", "service_catalog", "schedulable_resources", "calendar_exceptions"}:
            raise ValueError("unsupported Supabase insert target")
        result = await self._request(
            "POST", "/rest/v1/" + table, access_token=access_token,
            json_body=row, extra_headers={"Prefer": "return=representation"},
        )
        if not isinstance(result, list) or len(result) != 1 or not isinstance(result[0], dict):
            raise SupabaseAuthError("database returned an invalid inserted record")
        return result[0]

    async def rest_update(
        self, access_token: str, table: str, params: dict[str, str], values: dict[str, Any]
    ) -> list[dict[str, Any]]:
        if table not in {"business_profiles", "contacts", "service_requests", "service_catalog", "appointments", "schedulable_resources", "memberships"}:
            raise ValueError("unsupported Supabase update target")
        result = await self._request(
            "PATCH", "/rest/v1/" + table, access_token=access_token,
            json_body=values, params=params,
            extra_headers={"Prefer": "return=representation"},
        )
        if not isinstance(result, list):
            raise SupabaseAuthError("database returned an invalid update result")
        return result

    async def rest_delete(
        self, access_token: str, table: str, params: dict[str, str]
    ) -> list[dict[str, Any]]:
        if table not in {"calendar_exceptions", "schedulable_resources", "memberships"}:
            raise ValueError("unsupported Supabase delete target")
        result = await self._request(
            "DELETE", "/rest/v1/" + table, access_token=access_token,
            params=params, extra_headers={"Prefer": "return=representation"},
        )
        if not isinstance(result, list):
            raise SupabaseAuthError("database returned an invalid delete result")
        return result

    async def rest_rpc(
        self, access_token: str, function_name: str, arguments: dict[str, Any]
    ) -> Any:
        if function_name not in {
            "get_my_organizations", "create_organization",
            "create_service_request", "update_service_request_status",
            "create_appointment", "reschedule_appointment", "cancel_appointment",
            "get_automation_events", "set_service_resource_eligibility",
        }:
            raise ValueError("unsupported Supabase RPC")
        return await self._request(
            "POST", "/rest/v1/rpc/" + function_name,
            access_token=access_token, json_body=arguments,
        )

    async def list_resources(self, access_token: str, *, tenant_id: str) -> list[dict[str, Any]]:
        return await self.rest_select(access_token, "schedulable_resources", {
            "select": "id,name,kind,description,active,created_at,updated_at",
            "tenant_id": "eq." + tenant_id,
            "order": "kind.asc,name.asc",
        })

    async def create_resource(
        self, access_token: str, *, tenant_id: str, user_id: str,
        name: str, kind: str, description: str | None,
    ) -> dict[str, Any]:
        return await self.rest_insert(access_token, "schedulable_resources", {
            "tenant_id": tenant_id, "created_by": user_id, "updated_by": user_id,
            "name": name, "kind": kind, "description": description, "active": True,
        })

    async def update_resource(
        self, access_token: str, *, tenant_id: str, resource_id: str, user_id: str,
        values: dict[str, Any],
    ) -> dict[str, Any]:
        rows = await self.rest_update(
            access_token, "schedulable_resources",
            {"id": "eq." + resource_id, "tenant_id": "eq." + tenant_id},
            {**values, "updated_by": user_id},
        )
        if len(rows) != 1:
            raise SupabaseAuthError("resource not found", 404)
        return rows[0]

    async def list_automation_events(
        self, access_token: str, *, tenant_id: str, limit: int = 50
    ) -> list[dict[str, Any]]:
        result = await self.rest_rpc(access_token, "get_automation_events", {
            "p_tenant_id": tenant_id, "p_limit": limit,
        })
        if not isinstance(result, list):
            raise SupabaseAuthError("automation event query returned an invalid response")
        return [item for item in result if isinstance(item, dict)]

    async def create_service_request(
        self, access_token: str, *, tenant_id: str, category: str, description: str,
        urgency: str, contact_id: str | None = None, call_id: str | None = None,
        preferred_contact_time: str | None = None, idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        result = await self.rest_rpc(access_token, "create_service_request", {
            "p_tenant_id": tenant_id, "p_category": category, "p_description": description,
            "p_urgency": urgency, "p_contact_id": contact_id, "p_call_id": call_id,
            "p_preferred_contact_time": preferred_contact_time, "p_idempotency_key": idempotency_key,
        })
        if isinstance(result, list) and result and isinstance(result[0], dict):
            return result[0]
        if isinstance(result, dict):
            return result
        raise SupabaseAuthError("database returned an invalid service request")

    async def update_service_request_status(
        self, access_token: str, *, tenant_id: str, request_id: str, status: str
    ) -> dict[str, Any]:
        result = await self.rest_rpc(access_token, "update_service_request_status", {
            "p_tenant_id": tenant_id, "p_request_id": request_id, "p_status": status,
        })
        if isinstance(result, list) and result and isinstance(result[0], dict):
            return result[0]
        if isinstance(result, dict):
            return result
        raise SupabaseAuthError("database returned an invalid service request")

    async def create_appointment(
        self, access_token: str, *, tenant_id: str, service_name: str,
        starts_at: str, ends_at: str, service_id: str | None = None,
        contact_id: str | None = None, call_id: str | None = None,
        notes: str | None = None, idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        result = await self.rest_rpc(access_token, "create_appointment", {
            "p_tenant_id": tenant_id, "p_service_name": service_name,
            "p_starts_at": starts_at, "p_ends_at": ends_at, "p_service_id": service_id,
            "p_contact_id": contact_id, "p_call_id": call_id, "p_notes": notes,
            "p_idempotency_key": idempotency_key,
        })
        if isinstance(result, list) and result and isinstance(result[0], dict):
            return result[0]
        if isinstance(result, dict):
            return result
        raise SupabaseAuthError("database returned an invalid appointment")

    async def reschedule_appointment(
        self, access_token: str, *, tenant_id: str, appointment_id: str,
        starts_at: str, ends_at: str, notes: str | None = None,
    ) -> dict[str, Any]:
        result = await self.rest_rpc(access_token, "reschedule_appointment", {
            "p_tenant_id": tenant_id, "p_appointment_id": appointment_id,
            "p_starts_at": starts_at, "p_ends_at": ends_at, "p_notes": notes,
        })
        if isinstance(result, list) and result and isinstance(result[0], dict):
            return result[0]
        if isinstance(result, dict):
            return result
        raise SupabaseAuthError("database returned an invalid appointment")

    async def cancel_appointment(
        self, access_token: str, *, tenant_id: str, appointment_id: str
    ) -> dict[str, Any]:
        result = await self.rest_rpc(access_token, "cancel_appointment", {
            "p_tenant_id": tenant_id, "p_appointment_id": appointment_id,
        })
        if isinstance(result, list) and result and isinstance(result[0], dict):
            return result[0]
        if isinstance(result, dict):
            return result
        raise SupabaseAuthError("database returned an invalid appointment")

    async def _load_membership(
        self, access_token: str, user_id: str, tenant_id: str
    ) -> dict[str, Any]:
        rows = await self.rest_select(
            access_token, "memberships",
            {"select": "role", "user_id": "eq." + user_id, "tenant_id": "eq." + tenant_id, "limit": "1"},
        )
        if not rows:
            raise SupabaseAuthError("organization not found", 404)
        organizations = await self.rest_select(
            access_token, "organizations",
            {"select": "id,name,slug", "id": "eq." + tenant_id, "limit": "1"},
        )
        if not organizations:
            raise SupabaseAuthError("organization not found", 404)
        return {**organizations[0], "role": rows[0]["role"]}

    async def get_membership(
        self, access_token: str, user_id: str, tenant_id: str
    ) -> dict[str, Any]:
        token_hash = hashlib.sha256(access_token.encode()).hexdigest()
        key = token_hash + ":" + tenant_id
        now = time.monotonic()
        cached = self._membership_cache.get(key)
        if cached and cached[0] > now:
            return dict(cached[1])
        task = self._membership_inflight.get(key)
        if task is None:
            task = asyncio.create_task(self._load_membership(access_token, user_id, tenant_id))
            self._membership_inflight[key] = task
            task.add_done_callback(
                lambda completed: self._discard_inflight(self._membership_inflight, key, completed)
            )
        try:
            # Keep the shared membership read alive if one dashboard request is
            # cancelled while another request is still awaiting the same result.
            membership = await asyncio.shield(task)
            self._membership_cache[key] = (time.monotonic() + 5.0, dict(membership))
            if len(self._membership_cache) > 1024:
                self._membership_cache.clear()
            return dict(membership)
        finally:
            if self._membership_inflight.get(key) is task and task.done():
                self._membership_inflight.pop(key, None)

    async def list_organizations(self, access_token: str) -> list[dict[str, Any]]:
        result = await self._request(
            "POST", "/rest/v1/rpc/get_my_organizations", access_token=access_token, json_body={}
        )
        if not isinstance(result, list):
            raise SupabaseAuthError("database returned an invalid organization list")
        return result

    async def create_organization(
        self, access_token: str, *, name: str, slug: str, sector: str, timezone: str
    ) -> dict[str, Any]:
        result = await self._request(
            "POST", "/rest/v1/rpc/create_organization",
            access_token=access_token,
            json_body={
                "p_name": name,
                "p_slug": slug,
                "p_sector": sector,
                "p_timezone": timezone,
            },
        )
        if not isinstance(result, list) or len(result) != 1 or not isinstance(result[0], dict):
            raise SupabaseAuthError("database returned an invalid organization result")
        return result[0]


def valid_email(value: str) -> bool:
    clean = value.strip()
    if len(clean) > 320 or ".." in clean:
        return False
    return bool(re.fullmatch(
        r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@"
        r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
        r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)+",
        clean,
    ))
