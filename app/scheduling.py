"""Deterministic, timezone-safe availability calculation."""
from __future__ import annotations
import re
from datetime import date, datetime, time, timedelta, timezone
from typing import Iterable, Mapping
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from app.storage import WEEKDAYS, validate_opening_hours

def _minutes(value: str) -> int:
    if not isinstance(value, str) or not re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", value):
        raise ValueError("opening intervals must use strict HH:MM")
    return int(value[:2]) * 60 + int(value[3:])

def _valid_local_instant(local_value: datetime, zone: ZoneInfo) -> datetime | None:
    candidates: dict[datetime, datetime] = {}
    for fold in (0, 1):
        aware = local_value.replace(tzinfo=zone, fold=fold)
        instant = aware.astimezone(timezone.utc)
        if instant.astimezone(zone).replace(tzinfo=None) == local_value:
            candidates[instant] = aware
    if len(candidates) != 1:
        return None
    return next(iter(candidates.values()))

def _normalize_intervals(intervals: object) -> list[tuple[int, int]]:
    if not isinstance(intervals, list):
        raise ValueError("date exception must be a list of intervals")
    normalized: list[tuple[int, int]] = []
    previous_end = -1
    for item in intervals:
        if not isinstance(item, dict) or set(item) != {"start", "end"}:
            raise ValueError("each interval must contain only start and end")
        start, end = _minutes(item["start"]), _minutes(item["end"])
        if start >= end or start < previous_end:
            raise ValueError("intervals must be ordered, non-overlapping and within one day")
        normalized.append((start, end))
        previous_end = end
    return normalized

def generate_available_slots(
    *, opening_hours: Mapping[str, object], timezone_name: str,
    date_from: date, date_to: date, duration_minutes: int,
    occupied_intervals: Iterable[tuple[datetime, datetime]] = (),
    exceptions: Mapping[str, object] | None = None,
    slot_step_minutes: int = 15, max_slots: int = 100,
    not_before: datetime | None = None,
    buffer_before_minutes: int = 0, buffer_after_minutes: int = 0,
) -> list[dict[str, str]]:
    """Generate free UTC slots from local opening hours; omit ambiguous DST times.

    exceptions maps ISO dates to replacement intervals; an empty list closes a date.
    """
    if not isinstance(date_from, date) or isinstance(date_from, datetime) or not isinstance(date_to, date) or isinstance(date_to, datetime):
        raise ValueError("date range must use date values")
    if date_to < date_from or (date_to - date_from).days > 30:
        raise ValueError("date range must be between 1 and 31 calendar days")
    if not isinstance(duration_minutes, int) or isinstance(duration_minutes, bool) or not 1 <= duration_minutes <= 720:
        raise ValueError("duration_minutes must be between 1 and 720")
    if not isinstance(slot_step_minutes, int) or isinstance(slot_step_minutes, bool) or not 1 <= slot_step_minutes <= 240:
        raise ValueError("slot_step_minutes must be between 1 and 240")
    if not isinstance(max_slots, int) or isinstance(max_slots, bool) or not 1 <= max_slots <= 500:
        raise ValueError("max_slots must be between 1 and 500")
    for name, value in (("buffer_before_minutes", buffer_before_minutes), ("buffer_after_minutes", buffer_after_minutes)):
        if not isinstance(value, int) or isinstance(value, bool) or not 0 <= value <= 240:
            raise ValueError(f"{name} must be between 0 and 240")
    try:
        zone = ZoneInfo(timezone_name)
    except (ZoneInfoNotFoundError, TypeError, ValueError) as exc:
        raise ValueError("timezone_name must be a valid IANA timezone") from exc
    normalized_hours = validate_opening_hours(dict(opening_hours))
    exception_intervals: dict[date, list[tuple[int, int]]] = {}
    for raw_day, intervals in (exceptions or {}).items():
        try:
            exception_day = date.fromisoformat(raw_day)
        except (TypeError, ValueError) as exc:
            raise ValueError("exception keys must be ISO dates") from exc
        exception_intervals[exception_day] = _normalize_intervals(intervals)
    cutoff: datetime | None = None
    if not_before is not None:
        if (
            not isinstance(not_before, datetime)
            or not_before.tzinfo is None
            or not_before.utcoffset() is None
        ):
            raise ValueError("not_before must be a timezone-aware datetime")
        cutoff = not_before.astimezone(timezone.utc)

    occupied: list[tuple[datetime, datetime]] = []
    for start, end in occupied_intervals:
        if not isinstance(start, datetime) or not isinstance(end, datetime):
            raise ValueError("occupied intervals must contain datetimes")
        if start.tzinfo is None or start.utcoffset() is None or end.tzinfo is None or end.utcoffset() is None:
            raise ValueError("occupied intervals must be timezone-aware")
        start_utc, end_utc = start.astimezone(timezone.utc), end.astimezone(timezone.utc)
        if end_utc <= start_utc:
            raise ValueError("occupied interval end must be after start")
        occupied.append((start_utc, end_utc))
    results: list[dict[str, str]] = []
    current_day = date_from
    duration = timedelta(minutes=duration_minutes)
    while current_day <= date_to and len(results) < max_slots:
        weekday = WEEKDAYS[current_day.weekday()]
        intervals = exception_intervals[current_day] if current_day in exception_intervals else _normalize_intervals(normalized_hours[weekday])
        for interval_start, interval_end in intervals:
            candidate_minute = interval_start + ((buffer_before_minutes + slot_step_minutes - 1) // slot_step_minutes) * slot_step_minutes
            while candidate_minute + duration_minutes + buffer_after_minutes <= interval_end and len(results) < max_slots:
                local_start = datetime.combine(current_day, time(candidate_minute // 60, candidate_minute % 60))
                local_end = local_start + duration
                local_reserved_start = local_start - timedelta(minutes=buffer_before_minutes)
                local_reserved_end = local_end + timedelta(minutes=buffer_after_minutes)
                aware_start = _valid_local_instant(local_start, zone)
                aware_end = _valid_local_instant(local_end, zone)
                aware_reserved_start = _valid_local_instant(local_reserved_start, zone)
                aware_reserved_end = _valid_local_instant(local_reserved_end, zone)
                if all(value is not None for value in (
                    aware_start, aware_end, aware_reserved_start, aware_reserved_end
                )):
                    start_utc, end_utc = aware_start.astimezone(timezone.utc), aware_end.astimezone(timezone.utc)
                    reserved_start = aware_reserved_start.astimezone(timezone.utc)
                    reserved_end = aware_reserved_end.astimezone(timezone.utc)
                    offsets = {
                        aware_start.utcoffset(), aware_end.utcoffset(),
                        aware_reserved_start.utcoffset(), aware_reserved_end.utcoffset(),
                    }
                    if (end_utc - start_utc == duration and len(offsets) == 1
                        and (cutoff is None or reserved_start >= cutoff)
                        and not any(reserved_start < busy_end and reserved_end > busy_start for busy_start, busy_end in occupied)):
                        results.append({"starts_at": start_utc.isoformat(), "ends_at": end_utc.isoformat(), "timezone": timezone_name})
                candidate_minute += slot_step_minutes
        current_day += timedelta(days=1)
    return results



def generate_resource_available_slots(
    *,
    resources: Iterable[Mapping[str, object]],
    occupied_intervals_by_resource: Mapping[str, Iterable[tuple[datetime, datetime]]],
    opening_hours: Mapping[str, object],
    timezone_name: str,
    date_from: date,
    date_to: date,
    duration_minutes: int,
    exceptions: Mapping[str, object] | None = None,
    slot_step_minutes: int = 15,
    max_slots: int = 100,
    not_before: datetime | None = None,
    buffer_before_minutes: int = 0,
    buffer_after_minutes: int = 0,
) -> list[dict[str, object]]:
    """Return unique customer-facing slots that at least one eligible resource can serve.

    Internal resource IDs are intentionally not returned. Booking performs a fresh,
    transactional allocation; this is a preview and never reserves capacity.
    """
    resource_items = list(resources)
    if not resource_items:
        return []
    by_start: dict[str, dict[str, object]] = {}
    for resource in resource_items:
        resource_id = resource.get("id")
        if not isinstance(resource_id, str) or not resource_id:
            raise ValueError("each resource must have a valid id")
        slots = generate_available_slots(
            opening_hours=opening_hours,
            timezone_name=timezone_name,
            date_from=date_from,
            date_to=date_to,
            duration_minutes=duration_minutes,
            occupied_intervals=occupied_intervals_by_resource.get(resource_id, ()),
            exceptions=exceptions,
            slot_step_minutes=slot_step_minutes,
            max_slots=500,
            not_before=not_before,
            buffer_before_minutes=buffer_before_minutes,
            buffer_after_minutes=buffer_after_minutes,
        )
        for slot in slots:
            starts_at = slot["starts_at"]
            existing = by_start.get(starts_at)
            if existing is None:
                by_start[starts_at] = {
                    "starts_at": slot["starts_at"],
                    "ends_at": slot["ends_at"],
                    "timezone": slot["timezone"],
                    "available_resource_count": 1,
                }
            else:
                existing["available_resource_count"] = int(
                    existing["available_resource_count"]
                ) + 1
    ordered = [by_start[key] for key in sorted(by_start)]
    return ordered[:max_slots]
