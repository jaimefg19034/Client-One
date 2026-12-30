from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

import pytest

from app.scheduling import generate_available_slots, generate_resource_available_slots


def weekly(**overrides):
    hours = {day: [] for day in (
        "monday", "tuesday", "wednesday", "thursday",
        "friday", "saturday", "sunday",
    )}
    hours.update(overrides)
    return hours


def test_generates_local_opening_slots_as_utc_instants():
    slots = generate_available_slots(
        opening_hours=weekly(monday=[{"start": "09:00", "end": "11:00"}]),
        timezone_name="Europe/Madrid",
        date_from=date(2026, 12, 21),
        date_to=date(2026, 12, 21),
        duration_minutes=60,
        slot_step_minutes=30,
    )
    assert [slot["starts_at"] for slot in slots] == [
        "2026-12-21T08:00:00+00:00",
        "2026-12-21T08:30:00+00:00",
        "2026-12-21T09:00:00+00:00",
    ]
    assert all(slot["timezone"] == "Europe/Madrid" for slot in slots)


def test_occupied_intervals_remove_overlapping_slots():
    slots = generate_available_slots(
        opening_hours=weekly(monday=[{"start": "09:00", "end": "12:00"}]),
        timezone_name="Europe/Madrid",
        date_from=date(2026, 12, 21),
        date_to=date(2026, 12, 21),
        duration_minutes=60,
        slot_step_minutes=60,
        occupied_intervals=[(
            datetime(2026, 12, 21, 8, 0, tzinfo=timezone.utc),
            datetime(2026, 12, 21, 9, 0, tzinfo=timezone.utc),
        )],
    )
    assert [slot["starts_at"] for slot in slots] == [
        "2026-12-21T09:00:00+00:00",
        "2026-12-21T10:00:00+00:00",
    ]


def test_date_exception_can_close_or_override_weekly_hours():
    slots = generate_available_slots(
        opening_hours=weekly(monday=[{"start": "09:00", "end": "10:00"}]),
        timezone_name="Europe/Madrid",
        date_from=date(2026, 12, 21),
        date_to=date(2026, 12, 22),
        duration_minutes=60,
        exceptions={
            "2026-12-21": [],
            "2026-12-22": [{"start": "13:00", "end": "14:00"}],
        },
    )
    assert [slot["starts_at"] for slot in slots] == [
        "2026-12-22T12:00:00+00:00"
    ]


def test_nonexistent_dst_wall_times_are_not_offered():
    slots = generate_available_slots(
        opening_hours=weekly(sunday=[{"start": "01:00", "end": "04:00"}]),
        timezone_name="Europe/Madrid",
        date_from=date(2027, 3, 28),
        date_to=date(2027, 3, 28),
        duration_minutes=30,
        slot_step_minutes=30,
    )
    local_starts = [
        datetime.fromisoformat(slot["starts_at"]).astimezone(
            ZoneInfo("Europe/Madrid")
        ).strftime("%H:%M")
        for slot in slots
    ]
    assert "02:00" not in local_starts
    assert "02:30" not in local_starts


def test_ambiguous_dst_wall_times_are_not_offered():
    slots = generate_available_slots(
        opening_hours=weekly(sunday=[{"start": "01:00", "end": "04:00"}]),
        timezone_name="Europe/Madrid",
        date_from=date(2026, 10, 25),
        date_to=date(2026, 10, 25),
        duration_minutes=30,
        slot_step_minutes=30,
    )
    local_starts = [
        datetime.fromisoformat(slot["starts_at"]).astimezone(
            ZoneInfo("Europe/Madrid")
        ).strftime("%H:%M")
        for slot in slots
    ]
    assert "02:00" not in local_starts
    assert "02:30" not in local_starts


@pytest.mark.parametrize("kwargs", [
    {"date_from": date(2026, 12, 22), "date_to": date(2026, 12, 21)},
    {"date_from": date(2026, 12, 1), "date_to": date(2027, 1, 1)},
    {"duration_minutes": 0},
    {"slot_step_minutes": 0},
    {"max_slots": 501},
    {"timezone_name": "Mars/Olympus"},
])
def test_rejects_invalid_availability_bounds(kwargs):
    args = {
        "opening_hours": weekly(monday=[{"start": "09:00", "end": "10:00"}]),
        "timezone_name": "Europe/Madrid",
        "date_from": date(2026, 12, 21),
        "date_to": date(2026, 12, 21),
        "duration_minutes": 30,
        **kwargs,
    }
    with pytest.raises(ValueError):
        generate_available_slots(**args)


def test_rejects_naive_occupied_intervals():
    with pytest.raises(ValueError, match="timezone-aware"):
        generate_available_slots(
            opening_hours=weekly(monday=[{"start": "09:00", "end": "10:00"}]),
            timezone_name="Europe/Madrid",
            date_from=date(2026, 12, 21),
            date_to=date(2026, 12, 21),
            duration_minutes=30,
            occupied_intervals=[(
                datetime(2026, 12, 21, 9, 0),
                datetime(2026, 12, 21, 10, 0),
            )],
        )


def test_not_before_excludes_past_slots_without_consuming_result_limit():
    slots = generate_available_slots(
        opening_hours=weekly(monday=[{"start": "09:00", "end": "12:00"}]),
        timezone_name="Europe/Madrid",
        date_from=date(2026, 12, 21),
        date_to=date(2026, 12, 21),
        duration_minutes=60,
        slot_step_minutes=60,
        max_slots=1,
        not_before=datetime(2026, 12, 21, 9, 0, tzinfo=timezone.utc),
    )
    assert [slot["starts_at"] for slot in slots] == [
        "2026-12-21T09:00:00+00:00"
    ]


def test_not_before_must_be_timezone_aware():
    with pytest.raises(ValueError, match="timezone-aware"):
        generate_available_slots(
            opening_hours=weekly(monday=[{"start": "09:00", "end": "10:00"}]),
            timezone_name="Europe/Madrid",
            date_from=date(2026, 12, 21),
            date_to=date(2026, 12, 21),
            duration_minutes=30,
            not_before=datetime(2026, 12, 21, 8, 0),
        )


def test_service_buffers_fit_inside_opening_hours_and_shift_slot_grid():
    slots = generate_available_slots(
        opening_hours=weekly(monday=[{"start": "09:00", "end": "12:00"}]),
        timezone_name="Europe/Madrid",
        date_from=date(2026, 12, 21),
        date_to=date(2026, 12, 21),
        duration_minutes=60,
        slot_step_minutes=30,
        buffer_before_minutes=15,
        buffer_after_minutes=30,
    )
    assert [slot["starts_at"] for slot in slots] == [
        "2026-12-21T08:30:00+00:00",
        "2026-12-21T09:00:00+00:00",
        "2026-12-21T09:30:00+00:00",
    ]


def test_service_buffers_are_checked_against_existing_occupied_intervals():
    slots = generate_available_slots(
        opening_hours=weekly(monday=[{"start": "09:00", "end": "12:00"}]),
        timezone_name="Europe/Madrid",
        date_from=date(2026, 12, 21),
        date_to=date(2026, 12, 21),
        duration_minutes=60,
        slot_step_minutes=30,
        buffer_before_minutes=15,
        buffer_after_minutes=15,
        occupied_intervals=[(
            datetime(2026, 12, 21, 8, 0, tzinfo=timezone.utc),
            datetime(2026, 12, 21, 8, 30, tzinfo=timezone.utc),
        )],
    )
    assert [slot["starts_at"] for slot in slots] == [
        "2026-12-21T09:00:00+00:00",
        "2026-12-21T09:30:00+00:00",
    ]


@pytest.mark.parametrize("kwargs", [
    {"buffer_before_minutes": -1},
    {"buffer_after_minutes": 241},
    {"buffer_before_minutes": True},
])
def test_service_buffer_bounds_are_validated(kwargs):
    with pytest.raises(ValueError):
        generate_available_slots(
            opening_hours=weekly(monday=[{"start": "09:00", "end": "12:00"}]),
            timezone_name="Europe/Madrid",
            date_from=date(2026, 12, 21),
            date_to=date(2026, 12, 21),
            duration_minutes=30,
            **kwargs,
        )


def test_not_before_applies_to_start_of_preparation_buffer():
    slots = generate_available_slots(
        opening_hours=weekly(monday=[{"start": "09:00", "end": "12:00"}]),
        timezone_name="Europe/Madrid",
        date_from=date(2026, 12, 21),
        date_to=date(2026, 12, 21),
        duration_minutes=60,
        slot_step_minutes=15,
        buffer_before_minutes=30,
        not_before=datetime(2026, 12, 21, 8, 30, tzinfo=timezone.utc),
    )
    assert [slot["starts_at"] for slot in slots] == [
        "2026-12-21T09:00:00+00:00",
        "2026-12-21T09:15:00+00:00",
        "2026-12-21T09:30:00+00:00",
        "2026-12-21T09:45:00+00:00",
        "2026-12-21T10:00:00+00:00",
    ]



def test_resource_slot_union_reports_capacity_without_exposing_resource_ids():
    first = generate_available_slots(
        opening_hours=weekly(monday=[{"start": "09:00", "end": "11:00"}]),
        timezone_name="Europe/Madrid",
        date_from=date(2027, 1, 4), date_to=date(2027, 1, 4),
        duration_minutes=60, slot_step_minutes=60,
        occupied_intervals=[(
            datetime(2027, 1, 4, 8, 0, tzinfo=timezone.utc),
            datetime(2027, 1, 4, 9, 0, tzinfo=timezone.utc),
        )],
    )
    second = []
    slots = generate_resource_available_slots(
        resources=[{"id": "tech-a"}, {"id": "tech-b"}],
        occupied_intervals_by_resource={"tech-a": [
            (datetime(2027, 1, 4, 8, 0, tzinfo=timezone.utc),
             datetime(2027, 1, 4, 9, 0, tzinfo=timezone.utc))
        ], "tech-b": []},
        opening_hours=weekly(monday=[{"start": "09:00", "end": "11:00"}]),
        timezone_name="Europe/Madrid",
        date_from=date(2027, 1, 4), date_to=date(2027, 1, 4),
        duration_minutes=60, slot_step_minutes=60,
    )
    assert [slot["starts_at"] for slot in slots] == [
        "2027-01-04T08:00:00+00:00",
        "2027-01-04T09:00:00+00:00",
    ]
    assert [slot["available_resource_count"] for slot in slots] == [1, 2]
    assert all("resource_id" not in slot for slot in slots)


def test_not_before_rejects_non_datetime_values():
    with pytest.raises(ValueError, match="timezone-aware datetime"):
        generate_available_slots(
            opening_hours=weekly(monday=[{"start": "09:00", "end": "10:00"}]),
            timezone_name="Europe/Madrid",
            date_from=date(2026, 12, 21),
            date_to=date(2026, 12, 21),
            duration_minutes=30,
            not_before=date(2026, 12, 21),
        )
