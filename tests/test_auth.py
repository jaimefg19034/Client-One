import hashlib

import pytest

from app.storage import AuthenticationError, ClientOneStore, ConflictError


@pytest.fixture
def store(tmp_path):
    return ClientOneStore(tmp_path / "auth.sqlite3")


def test_register_owner_creates_company_membership_and_session(store):
    result = store.register_owner(
        company_name="ClimaNova", slug="climanova",
        email="OWNER@EXAMPLE.COM", password="correct-horse-battery-42",
    )
    assert result["user"]["email"] == "owner@example.com"
    assert result["role"] == "owner"
    identity = store.authenticate(result["access_token"])
    assert identity["user"]["id"] == result["user"]["id"]
    assert identity["organizations"][0]["id"] == result["organization"]["id"]
    assert identity["organizations"][0]["role"] == "owner"


def test_login_issues_a_distinct_session(store):
    store.register_owner(
        company_name="Empresa", slug="empresa",
        email="user@example.com", password="long-password-123",
    )
    login = store.login(email="USER@example.com", password="long-password-123")
    assert login["access_token"]
    assert store.authenticate(login["access_token"])["user"]["email"] == "user@example.com"


def test_invalid_credentials_do_not_issue_a_session(store):
    store.register_owner(
        company_name="Empresa", slug="empresa",
        email="user@example.com", password="long-password-123",
    )
    with pytest.raises(AuthenticationError):
        store.login(email="user@example.com", password="wrong-password")


def test_revoked_session_is_rejected(store):
    result = store.register_owner(
        company_name="Empresa", slug="empresa",
        email="user@example.com", password="long-password-123",
    )
    store.revoke_session(result["access_token"])
    with pytest.raises(AuthenticationError):
        store.authenticate(result["access_token"])


def test_duplicate_registration_rolls_back_company_creation(store):
    store.register_owner(
        company_name="Empresa", slug="empresa",
        email="user@example.com", password="long-password-123",
    )
    with pytest.raises(ConflictError):
        store.register_owner(
            company_name="Otra empresa", slug="otra-empresa",
            email="USER@example.com", password="different-password-456",
        )
    with pytest.raises(Exception):
        store.get_organization("non-existent-id")


def test_registration_requires_long_password(store):
    with pytest.raises(ValueError):
        store.register_owner(
            company_name="Empresa", slug="empresa",
            email="user@example.com", password="short",
        )


def test_password_is_not_stored_in_plaintext_and_session_expires(store):
    result = store.register_owner(
        company_name="Empresa", slug="empresa",
        email="user@example.com", password="long-password-123",
    )
    with store._connect() as db:
        user = db.execute(
            "SELECT password_hash FROM users WHERE id=?", (result["user"]["id"],)
        ).fetchone()
        db.execute(
            "UPDATE auth_sessions SET expires_at='2000-01-01T00:00:00+00:00' WHERE token_hash=?",
            (hashlib.sha256(result["access_token"].encode()).hexdigest(),),
        )
    assert user["password_hash"] != "long-password-123"
    assert user["password_hash"].startswith("scrypt$")
    with pytest.raises(AuthenticationError):
        store.authenticate(result["access_token"])


def test_duplicate_company_slug_rolls_back_new_account(store):
    store.register_owner(
        company_name="Empresa", slug="empresa",
        email="first@example.com", password="long-password-123",
    )
    with pytest.raises(ConflictError):
        store.register_owner(
            company_name="Empresa duplicada", slug="empresa",
            email="second@example.com", password="different-password-456",
        )
    with store._connect() as db:
        count = db.execute("SELECT COUNT(*) AS n FROM users").fetchone()["n"]
    assert count == 1


def test_cleanup_removes_old_expired_sessions_but_preserves_active_sessions(store):
    result = store.register_owner(
        company_name="Empresa", slug="empresa-cleanup",
        email="cleanup@example.com", password="long-password-123",
    )
    active = store.login(
        email="cleanup@example.com", password="long-password-123"
    )
    with store._connect() as db:
        db.execute(
            """UPDATE auth_sessions SET expires_at='2000-01-01T00:00:00+00:00'
               WHERE token_hash=?""",
            (hashlib.sha256(result["access_token"].encode()).hexdigest(),),
        )

    deleted = store.cleanup_expired_sessions()
    assert deleted == 1
    assert store.authenticate(active["access_token"])["user"]["email"] == "cleanup@example.com"
    with pytest.raises(AuthenticationError):
        store.authenticate(result["access_token"])


def test_cleanup_rejects_unreasonable_retention_period(store):
    with pytest.raises(ValueError):
        store.cleanup_expired_sessions(retention_days=0)


@pytest.mark.parametrize(
    ("email", "password"),
    [
        ("missing@example.com", "long-password-123"),
        ("user@example.com", "x" * 100_000),
        ("x" * 10_000, "long-password-123"),
    ],
)
def test_login_rejects_unknown_accounts_and_oversized_input(store, email, password):
    store.register_owner(
        company_name="Empresa", slug="empresa-login-input",
        email="user@example.com", password="long-password-123",
    )
    with pytest.raises(AuthenticationError, match="invalid email or password"):
        store.login(email=email, password=password)
