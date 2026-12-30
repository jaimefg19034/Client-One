"""PostgreSQL/Supabase outbox worker.

Run as a separate backend process:
    python -m app.supabase_automation_worker

The secret API key is accepted only from the server environment and is sent in
Supabase's apikey header (never Authorization). It must never enter frontend code,
logs, repository files, or webhook payloads.
"""
from __future__ import annotations

import logging
import os
import re
import signal
import time
from dataclasses import dataclass
from typing import Any, Callable
from urllib.parse import urlsplit

import httpx

from app.automation import WebhookDispatcher

logger = logging.getLogger("client_one.supabase_automation_worker")


class SupabaseOutboxError(RuntimeError):
    """Sanitized outbox provider failure."""


@dataclass(frozen=True)
class SupabaseOutboxSettings:
    url: str
    secret_key: str
    timeout_seconds: float = 8.0
    lease_seconds: int = 300
    max_attempts: int = 5
    retry_delay_seconds: int = 2

    @classmethod
    def from_env(cls) -> "SupabaseOutboxSettings":
        url = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
        secret = os.getenv("SUPABASE_SECRET_KEY", "").strip()
        if not url or not secret:
            raise RuntimeError("configure SUPABASE_URL and server-only SUPABASE_SECRET_KEY")
        parsed = urlsplit(url)
        if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password or parsed.path not in ("", "/") or parsed.query or parsed.fragment:
            raise RuntimeError("SUPABASE_URL must be a clean HTTPS project URL")
        if not re.fullmatch(r"sb_secret_[A-Za-z0-9_-]{22}_[A-Za-z0-9_-]{8}", secret):
            raise RuntimeError("SUPABASE_SECRET_KEY must be a valid Supabase secret API key")
        try:
            timeout = float(os.getenv("AUTOMATION_WEBHOOK_TIMEOUT_SECONDS", "5"))
            lease = int(os.getenv("SUPABASE_OUTBOX_LEASE_SECONDS", "300"))
            attempts = int(os.getenv("SUPABASE_OUTBOX_MAX_ATTEMPTS", "5"))
            retry = int(os.getenv("SUPABASE_OUTBOX_RETRY_DELAY_SECONDS", "2"))
        except ValueError as exc:
            raise RuntimeError("Supabase outbox settings must be numeric") from exc
        if not 0.1 <= timeout <= 30 or not 30 <= lease <= 900 or not 1 <= attempts <= 20 or not 0 <= retry <= 300:
            raise RuntimeError("Supabase outbox settings are outside safe limits")
        return cls(url, secret, timeout, lease, attempts, retry)


class SupabaseOutboxClient:
    def __init__(
        self,
        settings: SupabaseOutboxSettings,
        *,
        transport: httpx.BaseTransport | None = None,
    ):
        self.settings = settings
        self._client = httpx.Client(
            timeout=httpx.Timeout(settings.timeout_seconds, connect=min(3.0, settings.timeout_seconds)),
            transport=transport,
            follow_redirects=False,
        )

    def close(self) -> None:
        self._client.close()

    def _rpc(self, name: str, payload: dict[str, Any]) -> Any:
        try:
            response = self._client.post(
                f"{self.settings.url}/rest/v1/rpc/{name}",
                headers={
                    "apikey": self.settings.secret_key,
                    "Content-Type": "application/json",
                    "Accept": "application/json",
                },
                json=payload,
            )
            response.raise_for_status()
            return response.json()
        except (httpx.HTTPError, ValueError) as exc:
            # Never include response bodies, request headers, or key material.
            raise SupabaseOutboxError(f"Supabase outbox RPC failed: {name}") from None

    def claim_next(self) -> dict[str, Any] | None:
        result = self._rpc(
            "claim_automation_events",
            {
                "p_limit": 1,
                "p_lease_seconds": self.settings.lease_seconds,
                "p_max_attempts": self.settings.max_attempts,
            },
        )
        if not isinstance(result, list):
            raise SupabaseOutboxError("Supabase outbox claim returned an invalid response")
        if not result:
            return None
        event = result[0]
        required = ("id", "tenant_id", "event_type", "payload", "attempts", "locked_at")
        if not isinstance(event, dict) or any(key not in event for key in required):
            raise SupabaseOutboxError("Supabase outbox claim returned an incomplete event")
        if not isinstance(event["payload"], dict):
            raise SupabaseOutboxError("Supabase outbox event payload is invalid")
        return event

    def purge_old(self, retention_days: int = 90) -> int:
        result = self._rpc("purge_automation_events", {"p_retention_days": retention_days})
        if not isinstance(result, int) or result < 0:
            raise SupabaseOutboxError("Supabase outbox cleanup returned an invalid response")
        return result

    def complete(self, event: dict[str, Any], delivery_ref: str | None) -> bool:
        safe_ref = delivery_ref if isinstance(delivery_ref, str) and len(delivery_ref) <= 160 and all(
            char.isalnum() or char in "._:-" for char in delivery_ref
        ) else None
        result = self._rpc(
            "complete_automation_event",
            {
                "p_event_id": event["id"],
                "p_locked_at": event["locked_at"],
                "p_delivery_ref": safe_ref,
            },
        )
        return result is True

    def fail(self, event: dict[str, Any], error_code: str) -> bool:
        safe_code = error_code if error_code and len(error_code) <= 120 and all(
            char.isalnum() or char in ":_-" for char in error_code
        ) else "delivery_failed:UnknownError"
        result = self._rpc(
            "fail_automation_event",
            {
                "p_event_id": event["id"],
                "p_locked_at": event["locked_at"],
                "p_error_code": safe_code,
                "p_retry_delay_seconds": self.settings.retry_delay_seconds,
                "p_max_attempts": self.settings.max_attempts,
            },
        )
        return result is True


class SupabaseOutboxWorker:
    def __init__(self, store: SupabaseOutboxClient, dispatcher: WebhookDispatcher):
        self.store = store
        self.dispatcher = dispatcher

    def run_once(self) -> dict[str, str] | None:
        event = self.store.claim_next()
        if event is None:
            return None
        try:
            delivery_ref = self.dispatcher.dispatch(event)
        except Exception as exc:
            status = self.store.fail(event, f"delivery_failed:{type(exc).__name__}")
            return {
                "event_id": str(event["id"]),
                "status": "retry_scheduled" if status else "lease_lost",
            }
        completed = self.store.complete(event, delivery_ref)
        return {
            "event_id": str(event["id"]),
            "status": "delivered" if completed else "lease_lost",
        }


def run_worker_loop(
    worker: SupabaseOutboxWorker,
    *,
    should_stop: Callable[[], bool],
    poll_interval: float = 1.0,
    sleep: Callable[[float], None] = time.sleep,
) -> None:
    if not 0.1 <= poll_interval <= 60:
        raise ValueError("poll interval must be between 0.1 and 60 seconds")
    last_purge = time.monotonic()
    while not should_stop():
        if time.monotonic() - last_purge >= 86400:
            purged = worker.store.purge_old(90)
            logger.info("Supabase automation retention cleanup", extra={"purged_events": purged})
            last_purge = time.monotonic()
        result = worker.run_once()
        if result is None:
            sleep(poll_interval)
        else:
            logger.info(
                "Supabase automation event processed",
                extra={"event_id": result["event_id"], "delivery_status": result["status"]},
            )


def build_worker() -> tuple[SupabaseOutboxWorker, SupabaseOutboxClient, float]:
    settings = SupabaseOutboxSettings.from_env()
    webhook_url = os.getenv("AUTOMATION_WEBHOOK_URL", "").strip()
    webhook_secret = os.getenv("AUTOMATION_WEBHOOK_SECRET", "")
    if not webhook_url or len(webhook_secret.encode("utf-8")) < 32:
        raise RuntimeError("configure AUTOMATION_WEBHOOK_URL and a 32-byte AUTOMATION_WEBHOOK_SECRET")
    try:
        poll_interval = float(os.getenv("AUTOMATION_POLL_INTERVAL_SECONDS", "1"))
    except ValueError as exc:
        raise RuntimeError("AUTOMATION_POLL_INTERVAL_SECONDS must be numeric") from exc
    if not 0.1 <= poll_interval <= 60:
        raise RuntimeError("AUTOMATION_POLL_INTERVAL_SECONDS must be between 0.1 and 60")
    store = SupabaseOutboxClient(settings)
    dispatcher = WebhookDispatcher(webhook_url, webhook_secret, timeout_seconds=settings.timeout_seconds)
    return SupabaseOutboxWorker(store, dispatcher), store, poll_interval


def main() -> None:
    logging.basicConfig(
        level=os.getenv("LOG_LEVEL", "INFO").upper(),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    try:
        worker, store, poll_interval = build_worker()
    except (RuntimeError, ValueError) as exc:
        raise SystemExit(str(exc)) from exc

    stopping = False

    def request_stop(*_: object) -> None:
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGINT, request_stop)
    signal.signal(signal.SIGTERM, request_stop)
    logger.info("Supabase automation worker started")
    try:
        purged = store.purge_old(90)
        logger.info("Supabase automation retention cleanup", extra={"purged_events": purged})
        run_worker_loop(worker, should_stop=lambda: stopping, poll_interval=poll_interval)
    finally:
        store.close()
        logger.info("Supabase automation worker stopped")


if __name__ == "__main__":
    main()
