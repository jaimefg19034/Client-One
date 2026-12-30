import hashlib

import pytest

from app.storage import ClientOneStore


@pytest.fixture
def store(tmp_path):
    return ClientOneStore(tmp_path / "auth-rate-limits.sqlite3")


def test_auth_rate_limit_allows_configured_attempts_then_blocks(store):
    first = store.consume_auth_rate_limit("login:ip:203.0.113.8", limit=2)
    second = store.consume_auth_rate_limit("login:ip:203.0.113.8", limit=2)
    third = store.consume_auth_rate_limit("login:ip:203.0.113.8", limit=2)

    assert first == {"allowed": True, "remaining": 1, "retry_after_seconds": 0}
    assert second == {"allowed": True, "remaining": 0, "retry_after_seconds": 0}
    assert third["allowed"] is False
    assert third["remaining"] == 0
    assert third["retry_after_seconds"] > 0
    assert store.consume_auth_rate_limit(
        "login:ip:203.0.113.8", limit=2
    )["allowed"] is False


def test_auth_rate_limit_hashes_bucket_keys_in_storage(store):
    key = "password-reset:email:person@example.com"
    store.consume_auth_rate_limit(key)
    with store._connect() as db:
        row = db.execute(
            "SELECT bucket_hash FROM auth_rate_limit_buckets"
        ).fetchone()
    assert row["bucket_hash"] == hashlib.sha256(key.encode()).hexdigest()
    assert row["bucket_hash"] != key


def test_auth_rate_limit_buckets_are_independent(store):
    store.consume_auth_rate_limit("login:ip:a", limit=1)
    assert store.consume_auth_rate_limit("login:ip:a", limit=1)["allowed"] is False
    assert store.consume_auth_rate_limit("login:ip:b", limit=1)["allowed"] is True


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"limit": 0}, "policy"),
        ({"window_seconds": 0}, "policy"),
        ({"block_seconds": 0}, "block_seconds"),
    ],
)
def test_auth_rate_limit_rejects_invalid_policy(store, kwargs, message):
    with pytest.raises(ValueError, match=message):
        store.consume_auth_rate_limit("login:test", **kwargs)


def test_auth_rate_limit_rejects_unbounded_bucket_key(store):
    with pytest.raises(ValueError):
        store.consume_auth_rate_limit("x" * 513)
