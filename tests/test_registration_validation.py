import pytest

from app.storage import ClientOneStore


@pytest.fixture
def store(tmp_path):
    return ClientOneStore(tmp_path / "registration-validation.sqlite3")


@pytest.mark.parametrize(
    ("company_name", "slug", "email"),
    [
        ("", "valid-company", "owner@example.com"),
        ("x" * 161, "valid-company", "owner@example.com"),
        ("Empresa", "-bad-slug", "owner@example.com"),
        ("Empresa", "bad--slug", "owner@example.com"),
        ("Empresa", "bad_slug", "owner@example.com"),
        ("Empresa", "valid-company", "not-an-email"),
        ("Empresa", "valid-company", "owner@localhost"),
        ("Empresa", "valid-company", "owner..name@example.com"),
        ("Empresa", "valid-company", "owner@example..com"),
        ("Empresa", "valid-company", "x" * 321 + "@example.com"),
    ],
)
def test_registration_rejects_malformed_or_out_of_bounds_fields(
    store, company_name, slug, email
):
    with pytest.raises(ValueError):
        store.register_owner(
            company_name=company_name,
            slug=slug,
            email=email,
            password="long-password-123",
        )


def test_registration_normalizes_slug_and_accepts_plus_address(store):
    result = store.register_owner(
        company_name="Empresa",
        slug="My-Company-2",
        email="Owner+Sales@Example.com",
        password="long-password-123",
    )
    assert result["organization"]["slug"] == "my-company-2"
    assert result["user"]["email"] == "owner+sales@example.com"


def test_registration_rejects_non_text_fields_before_hashing(store):
    with pytest.raises(ValueError):
        store.register_owner(
            company_name="Empresa",
            slug="empresa",
            email="owner@example.com",
            password=None,
        )
