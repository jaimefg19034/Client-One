# Scheduling and availability contract

This document defines the scheduling rules that must be enforced by the backend before an appointment can be offered or confirmed. It is a contract for implementation, not a claim that availability search is already active.

## Current capability boundary

The current appointment API stores concrete intervals, prevents tenant-wide overlaps, supports idempotent creation, rescheduling and cancellation, and emits transactional outbox events. It does **not** yet calculate openings from business hours, services, staff calendars, travel time, holidays or external calendars. Until that work is implemented, callers must not infer that a time is available merely because an appointment-create request might succeed.

## Weekly opening-hours format

The profile field `opening_hours` will use an explicit local-time format:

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
- Keys are lowercase English weekday names, all seven keys are required once this format is enabled.
- Each value is a list of zero or more intervals. An empty list means closed.
- Times use strict 24-hour `HH:MM` local wall-clock notation.
- Each interval must satisfy start < end and remain within one local calendar day.
- Intervals for a day must be sorted and must not overlap. Adjacent intervals are valid.
- Unknown keys, missing days, duplicate/overlapping intervals, malformed times and implicit overnight intervals are rejected.
- Business timezone comes from the validated IANA `business_profiles.timezone`; the browser or caller must never choose the authoritative timezone.

## Slot search contract

A future availability query must:
1. Require an authenticated tenant or a trusted LiveKit room binding. Tenant identity is resolved server-side, never accepted from model-generated tool arguments.
2. Require a bounded local date range (maximum 31 days), a known service, and a positive duration.
3. Convert each local opening interval into candidate instants using the tenant's IANA timezone.
4. Exclude closed dates, configured exceptions, holidays and dates outside the service's booking horizon.
5. Exclude intervals occupied by active appointments for the same schedulable resource.
6. Apply service-specific duration, pre/post buffers, and resource eligibility before returning slots.
7. Return timezone-aware ISO-8601 timestamps plus the timezone name and duration. Display labels are informational; the instant is authoritative.
8. Return no more than a bounded number of slots and never expose other tenants' appointments or customer details.

## Daylight-saving time

Local wall times can be ambiguous or nonexistent when clocks change. The implementation must detect these cases rather than silently shifting an appointment:
- Nonexistent local times are not offered.
- Ambiguous local times must be represented by an explicit UTC offset/fold choice, or omitted from availability until the product exposes a clear disambiguation.
- Persisted appointment instants remain normalized to UTC; the tenant timezone is retained for presentation and future recurrence calculations.

## Booking and race safety

Availability is advisory because another caller may book a slot after it is displayed. The booking transaction must repeat every conflict check while holding the database's serialization lock (or an equivalent PostgreSQL constraint/transaction). A slot is confirmed only after the database commit succeeds.

The overlap scope must eventually be resource-specific, not merely tenant-wide:
- A booking consumes one eligible resource (technician, room, vehicle or generic capacity unit).
- Two appointments may overlap when they use different resources and business policy allows it.
- A resource cannot be double-booked, including through simultaneous API requests.
- Resource assignment, appointment interval and outbox event must commit atomically.

## Exceptions and lifecycle

The model must support dated overrides (special opening hours, closures, holidays), staff leave, service pauses, cancellation cutoffs, booking lead time, maximum advance booking, and manual blocks. Every override must be tenant-scoped and auditable.

Appointment lifecycle events remain:
- `appointment.created`
- `appointment.rescheduled`
- `appointment.cancelled`

Events must be written in the same transaction as the state change and contain only the minimum operational data required by downstream automations. Delivery remains asynchronous and at-least-once; consumers deduplicate by event ID.

## Rollout order

1. Validate and normalize the weekly-hours schema.
2. Add dated exceptions and service definitions with durations and buffers.
3. Add resources and tenant-scoped resource calendars.
4. Implement deterministic slot generation with timezone/DST tests.
5. Add resource-aware atomic booking and concurrency tests.
6. Expose read-only availability and booking operations to the trusted Alex tool bridge.
7. Test complete call flows before enabling the tools in LiveKit Builder.

No external calendar, email, SMS, telephony or paid scheduling service is required for the initial local implementation.
