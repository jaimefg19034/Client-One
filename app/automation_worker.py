"""Long-running transactional outbox worker.

Run as a separate process against the same persistent database as the API:
    python -m app.automation_worker

No paid automation platform is required. The outbound webhook is an optional
adapter; business events remain safely queued when no dispatcher is configured.
"""
from __future__ import annotations

import logging
import os
import signal
import time
from typing import Callable

from app.automation import OutboxWorker, WebhookDispatcher
from app.storage import ClientOneStore

logger = logging.getLogger("client_one.automation_worker")


def run_worker_loop(
    worker: OutboxWorker,
    *,
    should_stop: Callable[[], bool],
    poll_interval: float = 1.0,
    sleep: Callable[[float], None] = time.sleep,
) -> None:
    """Drain available events and sleep only when the outbox is empty."""
    if not 0.1 <= poll_interval <= 60:
        raise ValueError("poll interval must be between 0.1 and 60 seconds")
    while not should_stop():
        result = worker.run_once()
        if result is None:
            sleep(poll_interval)
        else:
            logger.info(
                "automation event processed",
                extra={"event_id": result["event_id"], "delivery_status": result["status"]},
            )


def build_worker() -> OutboxWorker:
    database_path = os.getenv("DATABASE_PATH", "./data/client_one.sqlite3")
    webhook_url = os.getenv("AUTOMATION_WEBHOOK_URL", "").strip()
    webhook_secret = os.getenv("AUTOMATION_WEBHOOK_SECRET", "")
    if not webhook_url or len(webhook_secret.encode("utf-8")) < 32:
        raise RuntimeError(
            "configure AUTOMATION_WEBHOOK_URL and a 32-byte AUTOMATION_WEBHOOK_SECRET"
        )
    try:
        timeout = float(os.getenv("AUTOMATION_WEBHOOK_TIMEOUT_SECONDS", "5"))
        poll_interval = float(os.getenv("AUTOMATION_POLL_INTERVAL_SECONDS", "1"))
    except ValueError as exc:
        raise RuntimeError("automation timeout and poll interval must be numeric") from exc
    if not 0.1 <= poll_interval <= 60:
        raise RuntimeError("AUTOMATION_POLL_INTERVAL_SECONDS must be between 0.1 and 60")
    if not 0.1 <= timeout <= 30:
        raise RuntimeError("AUTOMATION_WEBHOOK_TIMEOUT_SECONDS must be between 0.1 and 30")

    store = ClientOneStore(database_path)
    dispatcher = WebhookDispatcher(
        webhook_url, webhook_secret, timeout_seconds=timeout
    )
    return OutboxWorker(store, dispatcher)


def main() -> None:
    logging.basicConfig(
        level=os.getenv("LOG_LEVEL", "INFO").upper(),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    try:
        worker = build_worker()
    except (RuntimeError, ValueError) as exc:
        raise SystemExit(str(exc)) from exc

    stopping = False

    def request_stop(*_: object) -> None:
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGINT, request_stop)
    signal.signal(signal.SIGTERM, request_stop)
    logger.info("automation worker started")
    try:
        run_worker_loop(
            worker,
            should_stop=lambda: stopping,
            poll_interval=float(os.getenv("AUTOMATION_POLL_INTERVAL_SECONDS", "1")),
        )
    finally:
        logger.info("automation worker stopped")


if __name__ == "__main__":
    main()
