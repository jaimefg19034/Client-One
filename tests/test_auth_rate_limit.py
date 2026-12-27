import asyncio
import hashlib
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.main import _auth_rate_limit


class LocalLimiter:
    def __init__(self, result=None):
        self.calls = []
        self.result = result or {"allowed": True, "retry_after_seconds": 0}

    def consume_auth_rate_limit(self, key, *, limit, window_seconds, block_seconds):
        self.calls.append((key, limit, window_seconds, block_seconds))
        return self.result


class SharedLimiter:
    service_rpc_ready = True

    def __init__(self, result=None):
        self.calls = []
        self.result = result or {"allowed": True, "retry_after_seconds": 0}

    async def consume_auth_rate_limit(self, bucket_hash, *, limit, window_seconds, block_seconds):
        self.calls.append((bucket_hash, limit, window_seconds, block_seconds))
        return self.result


def make_request(store, gateway=None):
    return SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(store=store, supabase=gateway)))


def test_auth_rate_limit_uses_local_store_when_shared_mode_is_disabled(monkeypatch):
    monkeypatch.setenv("CLIENT_ONE_SHARED_AUTH_RATE_LIMIT", "false")
    store = LocalLimiter()
    asyncio.run(_auth_rate_limit(make_request(store), "login:ip:127.0.0.1", limit=8, window=900, block=900))
    assert store.calls == [("login:ip:127.0.0.1", 8, 900, 900)]


def test_auth_rate_limit_uses_hashed_shared_postgres_bucket(monkeypatch):
    monkeypatch.setenv("CLIENT_ONE_SHARED_AUTH_RATE_LIMIT", "true")
    store = LocalLimiter()
    gateway = SharedLimiter()
    asyncio.run(_auth_rate_limit(make_request(store, gateway), "login:email:private@example.com", limit=8, window=900, block=900))
    assert gateway.calls == [(hashlib.sha256(b"login:email:private@example.com").hexdigest(), 8, 900, 900)]
    assert store.calls == []


def test_auth_rate_limit_fails_closed_when_shared_mode_has_no_secret(monkeypatch):
    monkeypatch.setenv("CLIENT_ONE_SHARED_AUTH_RATE_LIMIT", "true")
    store = LocalLimiter()
    gateway = SimpleNamespace(service_rpc_ready=False)
    with pytest.raises(HTTPException) as exc:
        asyncio.run(_auth_rate_limit(make_request(store, gateway), "login:ip:127.0.0.1", limit=8, window=900, block=900))
    assert exc.value.status_code == 503
    assert store.calls == []


def test_auth_rate_limit_returns_retry_after_from_shared_store(monkeypatch):
    monkeypatch.setenv("CLIENT_ONE_SHARED_AUTH_RATE_LIMIT", "true")
    store = LocalLimiter()
    gateway = SharedLimiter({"allowed": False, "retry_after_seconds": 73})
    with pytest.raises(HTTPException) as exc:
        asyncio.run(_auth_rate_limit(make_request(store, gateway), "login:ip:127.0.0.1", limit=8, window=900, block=900))
    assert exc.value.status_code == 429
    assert exc.value.headers["Retry-After"] == "73"
    assert store.calls == []


def test_auth_rate_limit_fails_closed_when_shared_database_rpc_errors(monkeypatch):
    from app.supabase_gateway import SupabaseAuthError

    monkeypatch.setenv("CLIENT_ONE_SHARED_AUTH_RATE_LIMIT", "true")
    store = LocalLimiter()

    class BrokenSharedLimiter:
        service_rpc_ready = True

        async def consume_auth_rate_limit(self, *_args, **_kwargs):
            raise SupabaseAuthError("database unavailable", 502)

    with pytest.raises(HTTPException) as exc:
        asyncio.run(_auth_rate_limit(
            make_request(store, BrokenSharedLimiter()),
            "login:ip:127.0.0.1", limit=8, window=900, block=900,
        ))
    assert exc.value.status_code == 503
    assert store.calls == []
