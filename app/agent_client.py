"""Small authenticated HTTP client for a separately running LiveKit worker.

The shared secret belongs only in server-side secret stores. This module must never
be imported into browser code or expose its headers to the language model.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import re
import secrets
import time
from typing import Any
from urllib.parse import quote, urlsplit

import httpx


class AgentApiError(RuntimeError):
    """A safe, non-secret-bearing error returned by the Client One internal API."""


class AgentApiClient:
    def __init__(
        self,
        base_url: str,
        shared_secret: str,
        *,
        timeout_seconds: float = 8.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ):
        secret = shared_secret.encode("utf-8")
        if len(secret) < 32:
            raise ValueError("agent API shared secret must be at least 32 bytes")
        parsed = urlsplit(base_url.strip())
        if (
            parsed.scheme not in {"https", "http"}
            or not parsed.hostname
            or parsed.username is not None
            or parsed.password is not None
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError("agent API base URL is invalid")
        if parsed.scheme == "http" and parsed.hostname.lower() not in {
            "localhost", "127.0.0.1", "::1"
        }:
            raise ValueError("agent API must use HTTPS outside localhost")
        if timeout_seconds <= 0 or timeout_seconds > 30:
            raise ValueError("agent API timeout must be between 0 and 30 seconds")
        self._base_url = base_url.rstrip("/")
        self._secret = secret
        self._timeout = timeout_seconds
        self._transport = transport

    def _headers(self, method: str, path: str, body: bytes) -> dict[str, str]:
        timestamp = str(int(time.time()))
        nonce = secrets.token_urlsafe(24)
        body_hash = hashlib.sha256(body).hexdigest()
        canonical = "\\n".join(
            (method.upper(), path, timestamp, nonce, body_hash)
        )
        signature = hmac.new(
            self._secret, canonical.encode("utf-8"), hashlib.sha256
        ).hexdigest()
        return {
            "X-Client-One-Timestamp": timestamp,
            "X-Client-One-Nonce": nonce,
            "X-Client-One-Signature": signature,
        }

    async def _request(
        self, method: str, path: str, *, payload: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        body = b"" if payload is None else json.dumps(
            payload, ensure_ascii=False, separators=(",", ":")
        ).encode("utf-8")
        headers = self._headers(method, path, body)
        if payload is not None:
            headers["Content-Type"] = "application/json"
        try:
            async with httpx.AsyncClient(
                base_url=self._base_url,
                timeout=self._timeout,
                transport=self._transport,
            ) as client:
                response = await client.request(
                    method, path, content=body, headers=headers
                )
        except httpx.HTTPError as exc:
            raise AgentApiError("Client One internal API is unavailable") from exc
        if response.status_code >= 400:
            # Do not echo server details, request payloads or authentication headers
            # into agent logs or the spoken conversation.
            raise AgentApiError(
                f"Client One internal API rejected the operation ({response.status_code})"
            )
        try:
            result = response.json()
        except ValueError as exc:
            raise AgentApiError("Client One internal API returned an invalid response") from exc
        if not isinstance(result, dict):
            raise AgentApiError("Client One internal API returned an invalid response")
        return result

    async def get_business_context(self, *, room_name: str) -> dict[str, Any]:
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", room_name):
            raise ValueError("invalid trusted LiveKit room name")
        path = f"/internal/v1/livekit/rooms/{quote(room_name, safe='')}/context"
        return await self._request("GET", path)

    async def create_service_request(
        self,
        *,
        room_name: str,
        operation_id: str,
        category: str,
        description: str,
        urgency: str = "normal",
        preferred_contact_time: str | None = None,
    ) -> dict[str, Any]:
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", room_name):
            raise ValueError("invalid trusted LiveKit room name")
        payload = {
            "operation_id": operation_id,
            "category": category,
            "description": description,
            "urgency": urgency,
            "preferred_contact_time": preferred_contact_time,
        }
        path = f"/internal/v1/livekit/rooms/{quote(room_name, safe='')}/requests"
        return await self._request("POST", path, payload=payload)
