# Scheduling and availability contract

This document distinguishes the implemented calculation engine from the still-pending persistence, API and booking integration.

## Current capability boundary

The appointment API stores concrete intervals, prevents tenant-wide overlaps, supports idempotent creation, rescheduling and cancellation, and emits transactional outbox events.

Implemented in `app/scheduling.py`:
- Pure deterministic slot calculation from the validated weekly opening-hours profile.
- IANA timezone conversion; returned instants are UTC ISO-8601 plus the tenant timezone name.
- Bounded date ranges (maximum 31 calendar days), duration, step and result count.
- Dated overrides persisted per tenant in `calendar_exceptions`: an empty interval list closes a date; a non-empty list replaces that day's weekly hours. Changes retain creator/updater audit metadata.
- Exclusion of occupied intervals.
- Nonexistent and ambiguous DST wall times are omitted rather than silently shifted.

Implemented: tenant-scoped persistence and authenticated CRUD API for dated calendar exceptions (`GET /calendar/exceptions`, `PUT /calendar/exceptions/{date}`, `DELETE /calendar/exceptions/{date}`). Only owners/admins can change overrides; all members can read their own tenant's entries. Date ranges are limited to 31 calendar days and edits preserve creation audit fields. Implemented: authenticated `GET /calendar/availability` and active-call-only `GET /internal/v1/livekit/builder/availability` previews using the requested duration, weekly opening hours, persisted date overrides, scheduled tenant-wide appointments and a current-time cutoff. The Builder endpoint derives tenant identity from the trusted room header and refuses finished calls. Both return UTC slots and explicitly mark them as previews requiring booking confirmation. Not yet implemented: service catalogue/durations/buffers, resources and staff calendars, atomic enforcement of opening hours during booking, and trusted Alex availability/booking tools. The calculation function is not yet a production booking guarantee. Until those layers are connected, callers must not infer that a time is available merely because an appointment-create request might succeed.

## Weekly opening-hours format

The profile field `opening_hours` uses explicit local-time intervals:

```json
{
  "monday": [{"start": "09:00", "end": "13:30"}, {"start": "15:00", "end": "18:00"}],
  "tuesday": [{"start": "09:00", "end": "18:00"}],
  "wednesday": [],
  "thursday": [{"start": "09:00", "end": "18:00"}],
  "friday": [{"start": "09:00", "end": "15:00"}],
  "saturday": [],
  "sunday": []
}
```

Rules:
- Keys are lowercase English weekday names; all seven keys are required.
- Each value is a list of zero or more intervals. An empty list means closed.
- Times use strict 24-hour `HH:MM` local wall-clock notation.
- Each interval must satisfy start < end and remain within one local calendar day.
- Intervals for a day must be sorted and must not overlap. Adjacent intervals are valid.
- Unknown keys, missing days, duplicate/overlapping intervals, malformed times and implicit overnight intervals are rejected.
- Business timezone comes from the validated IANA `business_profiles.timezone`; the browser or caller must never choose the authoritative timezone.

## Slot search contract

A future availability API must:
1. Require an authenticated tenant or a trusted LiveKit room binding. Tenant identity is resolved server-side, never accepted from model-generated tool arguments.
2. Require a bounded local date range (maximum 31 days), a known active service, and a positive configured duration.
3. Convert each local opening interval into candidate instants using the tenant's IANA timezone.
4. Exclude closed dates, persisted exceptions, holidays and dates outside the service's booking horizon.
5. Exclude intervals occupied by active appointments for the same schedulable resource.
6. Apply service-specific duration, pre/post buffers, and resource eligibility before returning slots.
7. Return timezone-aware ISO-8601 timestamps plus the timezone name and duration. Display labels are informational; the instant is authoritative.
8. Return no more than a bounded number of slots and never expose other tenants' appointments or customer details.

## Daylight-saving time

The calculation engine detects wall-time validity using round-trip conversion for both folds:
- Nonexistent local times are not offered.
- Ambiguous local times are not offered until the product exposes a clear offset/fold choice.
- Slots whose start/end offsets differ or whose elapsed duration differs from the requested duration are omitted.
- Persisted appointment instants remain normalized to UTC; the tenant timezone is retained for presentation and future recurrence calculations.

## Booking and race safety

Availability is advisory because another caller may book a slot after it is displayed. The booking transaction must repeat every conflict check while holding the database's serialization lock (or an equivalent PostgreSQL constraint/transaction). A slot is confirmed only after the database commit succeeds.

The current overlap scope is tenant-wide. The target model is resource-specific:
- A booking consumes one eligible resource (technician, room, vehicle or generic capacity unit).
- Two appointments may overlap when they use different resources and business policy allows it.
- A resource cannot be double-booked, including through simultaneous API requests.
- Resource assignment, appointment interval and outbox event must commit atomically.

## Exceptions and lifecycle

The calculation function accepts date overrides in memory, but persistence and administration are still pending. The full model must support dated overrides (special opening hours, closures, holidays), staff leave, service pauses, cancellation cutoffs, booking lead time, maximum advance booking, and manual blocks. Every override must be tenant-scoped and auditable.

Appointment lifecycle events remain:
- `appointment.created`
- `appointment.rescheduled`
- `appointment.cancelled`

Events must be written in the same transaction as the state change and contain only the minimum operational data required by downstream automations. Delivery remains asynchronous and at-least-once; consumers deduplicate by event ID.

## Rollout order

1. Validate and normalize weekly opening hours. **Implemented.**
2. Add a pure timezone-safe availability engine with DST, occupancy and dated-override tests. **Implemented; not yet exposed by API.**
3. Persisted dated exceptions with tenant isolation and owner/admin controls. **Implemented.**
4. Add service definitions with durations and buffers.
5. Add service definitions with durations and buffers, then schedulable resources and tenant-scoped resource calendars.
6. Expose read-only availability and booking operations to the trusted Alex tool bridge.
7. Re-check availability atomically during booking and test concurrent requests.
8. Test complete call flows before enabling the tools in LiveKit Builder.

No external calendar, email, SMS, telephony or paid scheduling service is required for the initial local implementation.
