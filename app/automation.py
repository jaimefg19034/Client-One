"""Optional signed webhook adapter for automation platforms such as n8n.

The adapter is deliberately separate from request creation and voice turns. Configure
its URL and secret only on trusted infrastructure; never accept either from an end user.
"""
from __future__ import annotations

import hashlib
import hmac
import json
from typing import Any
from urllib.parse import urlparse

import httpx

from app.storage import ClientOneStore


class WebhookDispatcher:
    def __init__(
        self, url: str, secret: str, *, timeout_seconds: float = 5.0,
        transport: httpx.BaseTransport | None = None,
    ):
        parsed = urlparse(url)
        local_hosts = {"localhost", "127.0.0.1", "::1"}
        if parsed.scheme != "https" and not (
            parsed.scheme == "http" and parsed.hostname in local_hosts
        ):
            raise ValueError("automation webhook must use HTTPS")
        if not parsed.hostname or parsed.username or parsed.password:
            raise ValueError("invalid automation webhook URL")
        if len(secret.encode("utf-8")) < 32:
            raise ValueError("webhook signing secret must be at least 32 bytes")
        if timeout_seconds <= 0:
            raise ValueError("timeout must be positive")
        self.url = url
        self.secret = secret.encode("utf-8")
        self.timeout_seconds = timeout_seconds
        self.transport = transport

    def dispatch(self, event: dict[str, Any]) -> str | None:
        envelope = {
            "id": event["id"],
            "tenant_id": event["tenant_id"],
            "type": event["event_type"],
            "data": event["payload"],
        }
        body = json.dumps(
            envelope, ensure_ascii=False, separators=(",", ":"), sort_keys=True
        ).encode("utf-8")
        signature = hmac.new(self.secret, body, hashlib.sha256).hexdigest()
        headers = {
            "Content-Type": "application/json",
            "X-Client-One-Event-Id": event["id"],
            "X-Client-One-Signature": f"sha256={signature}",
        }
        with httpx.Client(
            timeout=self.timeout_seconds, transport=self.transport
        ) as client:
            response = client.post(self.url, content=body, headers=headers)
            response.raise_for_status()
            return response.headers.get("X-Execution-Id")


class OutboxWorker:
    def __init__(
        self, store: ClientOneStore, dispatcher: WebhookDispatcher, *,
        max_attempts: int = 5, retry_delay_seconds: int = 2,
    ):
        if max_attempts < 1 or retry_delay_seconds < 0:
            raise ValueError("invalid retry policy")
        self.store = store
        self.dispatcher = dispatcher
        self.max_attempts = max_attempts
        self.retry_delay_seconds = retry_delay_seconds

    def run_once(self) -> dict[str, str] | None:
        event = self.store.claim_next_automation_event(max_attempts=self.max_attempts)
        if event is None:
            return None
        try:
            delivery_ref = self.dispatcher.dispatch(event)
        except Exception as exc:
            # Do not persist exception messages: HTTP errors can contain credentialed URLs.
            status = self.store.retry_automation_event(
                event["tenant_id"], event["id"],
                error=f"delivery_failed:{type(exc).__name__}",
                max_attempts=self.max_attempts,
                retry_delay_seconds=self.retry_delay_seconds,
            )
            return {"event_id": event["id"], "status": status}
        self.store.mark_automation_event_delivered(
            event["tenant_id"], event["id"], delivery_ref=delivery_ref
        )
        return {"event_id": event["id"], "status": "delivered"}
