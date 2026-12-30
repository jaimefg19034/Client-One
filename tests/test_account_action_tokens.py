import hashlib

import pytest

from app.storage import AuthenticationError, ClientOneStore


@pytest.fixture
def store(tmp_path):
    return ClientOneStore(tmp_path / "account-actions.sqlite3")


def create_account(store, email="owner@example.com"):
    return store.register_owner(
        company_name="Empresa", slug="empresa-" + email.split("@")[0].replace(".", "-"),
        email=email, password="correct-horse-battery-42",
    )


def test_email_verification_token_is_hashed_single_use_and_marks_account(store):
    account = create_account(store)
    token = store.issue_email_verification_token(account["user"]["id"])
    with store._connect() as db:
        row = db.execute(
            "SELECT token_hash,consumed_at FROM account_action_tokens"
        ).fetchone()
        user = db.execute(
            "SELECT email_verified_at FROM users WHERE id=?",
            (account["user"]["id"],),
        ).fetchone()
    assert row["token_hash"] == hashlib.sha256(token.encode()).hexdigest()
    assert row["token_hash"] != token
    assert row["consumed_at"] is None
    assert user["email_verified_at"] is None

    verified = store.consume_email_verification_token(token)
    assert verified["email"] == "owner@example.com"
    assert verified["email_verified_at"]
    with pytest.raises(AuthenticationError):
        store.consume_email_verification_token(token)


def test_new_email_verification_token_invalidates_previous_token(store):
    account = create_account(store)
    first = store.issue_email_verification_token(account["user"]["id"])
    second = store.issue_email_verification_token(account["user"]["id"])
    with pytest.raises(AuthenticationError):
        store.consume_email_verification_token(first)
    assert store.consume_email_verification_token(second)["email"] == "owner@example.com"


def test_password_reset_changes_password_and_revokes_all_sessions(store):
    account = create_account(store)
    second_session = store.login(
        email="owner@example.com", password="correct-horse-battery-42"
    )
    token = store.issue_password_reset_token("OWNER@example.com")
    assert token
    store.consume_password_reset_token(token, "new-correct-password-987")

    for session in (account["access_token"], second_session["access_token"]):
        with pytest.raises(AuthenticationError):
            store.authenticate(session)
    logged_in = store.login(
        email="owner@example.com", password="new-correct-password-987"
    )
    assert store.authenticate(logged_in["access_token"])["user"]["email"] == "owner@example.com"


def test_password_reset_token_is_one_time_and_unknown_email_is_opaque(store):
    create_account(store)
    assert store.issue_password_reset_token("missing@example.com") is None
    token = store.issue_password_reset_token("owner@example.com")
    store.consume_password_reset_token(token, "another-secure-password-456")
    with pytest.raises(AuthenticationError):
        store.consume_password_reset_token(token, "third-secure-password-789")


def test_password_reset_rejects_expired_token(store):
    account = create_account(store)
    token = store.issue_password_reset_token("owner@example.com")
    with store._connect() as db:
        db.execute(
            """UPDATE account_action_tokens SET expires_at='2000-01-01T00:00:00+00:00'
               WHERE token_hash=?""",
            (hashlib.sha256(token.encode()).hexdigest(),),
        )
    with pytest.raises(AuthenticationError):
        store.consume_password_reset_token(token, "new-correct-password-987")
    assert store.authenticate(account["access_token"])["user"]["email"] == "owner@example.com"


def test_account_action_token_lifetime_validation(store):
    account = create_account(store)
    with pytest.raises(ValueError):
        store.issue_email_verification_token(account["user"]["id"], ttl_minutes=2)
    with pytest.raises(ValueError):
        store.issue_password_reset_token("owner@example.com", ttl_minutes=121)
