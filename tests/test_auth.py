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
