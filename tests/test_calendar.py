from datetime import date

import pytest

from app.calendar import CalendarExceptionStore, validate_daily_intervals
from app.storage import ClientOneStore


@pytest.fixture
def stores(tmp_path):
    path = tmp_path / "calendar.sqlite3"
    core = ClientOneStore(path)
    calendar = CalendarExceptionStore(path)
    organization = core.create_organization("ClimaNova", "climanova")
    other = core.create_organization("Otra empresa", "otra")
    owner = core.register_owner(
        company_name="Tercera empresa", slug="tercera",
        email="owner@example.com", password="a-long-test-password-123",
    )
    return core, calendar, organization, other, owner


def test_exception_override_is_persisted_and_tenant_scoped(stores):
    _, calendar, organization, other, owner = stores
    actor = owner["user"]["id"]
    saved = calendar.upsert(
        organization["id"], date(2027, 1, 6),
        intervals=[{"start": "10:00", "end": "14:00"}],
        label="Horario especial", actor_user_id=actor,
    )
    assert saved["intervals"] == [{"start": "10:00", "end": "14:00"}]
    assert saved["is_closed"] is False
    assert calendar.list_for_range(
        organization["id"], "2027-01-01", "2027-01-31"
    ) == [saved]
    assert calendar.list_for_range(
        other["id"], "2027-01-01", "2027-01-31"
    ) == []


def test_empty_exception_closes_day_and_upsert_preserves_creation_audit(stores):
    _, calendar, organization, _, owner = stores
    actor = owner["user"]["id"]
    first = calendar.upsert(
        organization["id"], "2027-01-06", intervals=[],
        label="Festivo", actor_user_id=actor,
    )
    updated = calendar.upsert(
        organization["id"], "2027-01-06",
        intervals=[{"start": "12:00", "end": "16:00"}],
        label="Apertura parcial", actor_user_id="another-user",
    )
    assert first["is_closed"] is True
    assert updated["is_closed"] is False
    assert updated["created_by"] == actor
    assert updated["updated_by"] == "another-user"
    assert updated["created_at"] == first["created_at"]


@pytest.mark.parametrize("intervals", [
    [{"start": "18:00", "end": "09:00"}],
    [{"start": "09:00", "end": "11:00"}, {"start": "10:00", "end": "12:00"}],
    [{"start": "9:00", "end": "10:00"}],
    [{"start": "09:00", "end": "09:00"}],
    [{"start": "09:00", "end": "10:00", "extra": True}],
    "closed",
])
def test_rejects_invalid_exception_intervals(intervals):
    with pytest.raises(ValueError):
        validate_daily_intervals(intervals)


def test_date_range_is_bounded_and_invalid_dates_rejected(stores):
    _, calendar, organization, _, _ = stores
    with pytest.raises(ValueError):
        calendar.list_for_range(
            organization["id"], "2027-01-01", "2027-02-01"
        )
    with pytest.raises(ValueError):
        calendar.upsert(
            organization["id"], "2027-02-30", intervals=[],
            label=None, actor_user_id="user",
        )


def test_delete_removes_only_the_selected_tenant_date(stores):
    _, calendar, organization, other, owner = stores
    calendar.upsert(
        organization["id"], "2027-01-06", intervals=[],
        label=None, actor_user_id=owner["user"]["id"],
    )
    with pytest.raises(LookupError):
        calendar.delete(other["id"], "2027-01-06")
    calendar.delete(organization["id"], "2027-01-06")
    assert calendar.list_for_range(
        organization["id"], "2027-01-01", "2027-01-31"
    ) == []
