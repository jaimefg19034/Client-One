from __future__ import annotations

import pytest

from app.automation_worker import build_worker, run_worker_loop


class FakeWorker:
    def __init__(self, results):
        self.results = list(results)
        self.calls = 0

    def run_once(self):
        self.calls += 1
        return self.results.pop(0) if self.results else None


def test_worker_loop_drains_events_and_sleeps_only_when_empty():
    worker = FakeWorker([
        {"event_id": "event-1", "status": "delivered"},
        {"event_id": "event-2", "status": "pending"},
        None,
    ])
    stopped = False
    sleeps = []

    def sleep(seconds):
        nonlocal stopped
        sleeps.append(seconds)
        stopped = True

    run_worker_loop(
        worker,
        should_stop=lambda: stopped,
        poll_interval=0.5,
        sleep=sleep,
    )

    assert worker.calls == 3
    assert sleeps == [0.5]


def test_worker_loop_rejects_unreasonable_poll_interval():
    with pytest.raises(ValueError, match="poll interval"):
        run_worker_loop(
            FakeWorker([]),
            should_stop=lambda: True,
            poll_interval=0,
        )


def test_build_worker_requires_explicit_webhook_configuration(monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "worker.sqlite3"))
    monkeypatch.delenv("AUTOMATION_WEBHOOK_URL", raising=False)
    monkeypatch.delenv("AUTOMATION_WEBHOOK_SECRET", raising=False)

    with pytest.raises(RuntimeError, match="AUTOMATION_WEBHOOK_URL"):
        build_worker()


def test_build_worker_accepts_local_development_webhook(monkeypatch, tmp_path):
    monkeypatch.setenv("DATABASE_PATH", str(tmp_path / "worker.sqlite3"))
    monkeypatch.setenv("AUTOMATION_WEBHOOK_URL", "http://localhost:5678/webhook/client-one")
    monkeypatch.setenv(
        "AUTOMATION_WEBHOOK_SECRET",
        "test-automation-secret-with-at-least-32-bytes",
    )
    monkeypatch.setenv("AUTOMATION_POLL_INTERVAL_SECONDS", "1.5")

    worker = build_worker()
    assert worker.max_attempts == 5
    assert worker.retry_delay_seconds == 2
