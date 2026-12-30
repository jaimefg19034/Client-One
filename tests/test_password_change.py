import pytest

from app.storage import AuthenticationError, ClientOneStore


@pytest.fixture
def store(tmp_path):
    return ClientOneStore(tmp_path / "password-change.sqlite3")


def test_password_change_rotates_current_session_and_revokes_other_sessions(store):
    account = store.register_owner(
        company_name="Empresa", slug="empresa-password-change",
        email="owner@example.com", password="old-correct-password-123",
    )
    second = store.login(
        email="owner@example.com", password="old-correct-password-123"
    )
    changed = store.change_password(
        user_id=account["user"]["id"],
        current_access_token=account["access_token"],
        current_password="old-correct-password-123",
        new_password="new-correct-password-456",
    )
    assert changed["access_token"] != account["access_token"]
    assert store.authenticate(changed["access_token"])["user"]["email"] == "owner@example.com"
    for token in (account["access_token"], second["access_token"]):
        with pytest.raises(AuthenticationError):
            store.authenticate(token)
    with pytest.raises(AuthenticationError):
        store.login(email="owner@example.com", password="old-correct-password-123")
    assert store.login(
        email="owner@example.com", password="new-correct-password-456"
    )["access_token"]


def test_password_change_rejects_wrong_current_password_without_revoking_session(store):
    account = store.register_owner(
        company_name="Empresa", slug="empresa-wrong-current",
        email="owner@example.com", password="old-correct-password-123",
    )
    with pytest.raises(AuthenticationError):
        store.change_password(
            user_id=account["user"]["id"],
            current_access_token=account["access_token"],
            current_password="incorrect-password",
            new_password="new-correct-password-456",
        )
    assert store.authenticate(account["access_token"])["user"]["email"] == "owner@example.com"
    with pytest.raises(AuthenticationError):
        store.login(email="owner@example.com", password="new-correct-password-456")


def test_password_change_requires_a_strong_new_password(store):
    account = store.register_owner(
        company_name="Empresa", slug="empresa-weak-new",
        email="owner@example.com", password="old-correct-password-123",
    )
    with pytest.raises(ValueError):
        store.change_password(
            user_id=account["user"]["id"],
            current_access_token=account["access_token"],
            current_password="old-correct-password-123",
            new_password="short",
        )
    assert store.authenticate(account["access_token"])["user"]["email"] == "owner@example.com"


def test_password_change_rejects_expired_or_revoked_session(store):
    account = store.register_owner(
        company_name="Empresa", slug="empresa-expired-session",
        email="owner@example.com", password="old-correct-password-123",
    )
    store.revoke_session(account["access_token"])
    with pytest.raises(AuthenticationError):
        store.change_password(
            user_id=account["user"]["id"],
            current_access_token=account["access_token"],
            current_password="old-correct-password-123",
            new_password="new-correct-password-456",
        )
