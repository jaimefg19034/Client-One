# Scheduling and availability contract

This document records the current scheduling implementation and the boundaries that remain before resource-aware, agent-driven production booking.

## Current capability boundary

The appointment API stores concrete intervals, prevents tenant-wide overlaps, supports idempotent creation, rescheduling and cancellation, and emits transactional outbox events.

Implemented in `app/scheduling.py`:
- Pure deterministic slot calculation from the validated weekly opening-hours profile.
- IANA timezone conversion; returned instants are UTC ISO-8601 plus the tenant timezone name.
- Bounded date ranges (maximum 31 calendar days), duration, step and result count.
- Dated overrides persisted per tenant in `calendar_exceptions`: an empty interval list closes a date; a non-empty list replaces that day's weekly hours. Changes retain creator/updater audit metadata.
- Exclusion of occupied intervals.
- Nonexistent and ambiguous DST wall times are omitted rather than silently shifted.

Implemented: tenant-scoped persistence and authenticated CRUD API for dated calendar exceptions (`GET /calendar/exceptions`, `PUT /calendar/exceptions/{date}`, `DELETE /calendar/exceptions/{date}`). Only owners/admins can change overrides; all members can read their own tenant's entries. Date ranges are limited to 31 calendar days and edits preserve creation audit fields. Implemented: authenticated `GET /calendar/availability` and active-call-only `GET /internal/v1/livekit/builder/availability` previews using the requested duration, weekly opening hours, persisted date overrides, scheduled tenant-wide appointments and a current-time cutoff. The Builder endpoint derives tenant identity from the trusted room header and refuses finished calls. Both return UTC slots and explicitly mark them as previews requiring booking confirmation. Appointment creation and rescheduling now re-check configured weekly hours and dated overrides inside the same `BEGIN IMMEDIATE` transaction as the booking, so a concurrent calendar edit cannot slip between validation and commit. Ambiguous DST wall times and appointments crossing a local day or offset transition are rejected. For legacy organizations whose weekly hours are still empty/unconfigured, manual booking retains the previous behaviour; availability APIs return a configuration error and never offer slots. Implemented: tenant-scoped service catalogue with validated duration and pre/post buffers, owner/admin management, soft deactivation and audit metadata. Authenticated availability accepts either a legacy explicit duration or an active `service_id`; when a service is selected, duration and buffers are derived server-side. Trusted Builder availability requires an active `service_id` from the company context and does not accept a model-supplied duration. Booking accepts `service_id`, checks exact configured duration, snapshots service parameters, enforces buffers against opening hours and existing bookings, and repeats all checks inside the booking transaction. Rescheduling retains the original duration and buffer snapshot. Not yet implemented: resources and staff calendars, resource-specific concurrency, and real end-to-end voice testing in LiveKit Builder. The trusted Builder appointment endpoint is implemented but is not yet configured as an HTTP tool in the LiveKit project. The calculation engine is a preview, not a reservation. The booking transaction independently re-checks tenant-wide conflicts, service buffers and configured business hours. Resource-specific assignment and calendars are still pending.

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

The availability API contract is:
1. Require an authenticated tenant or a trusted LiveKit room binding. Tenant identity is resolved server-side, never accepted from model-generated tool arguments.
2. Require a bounded local date range (maximum 31 days), a known active service, and a positive configured duration.
3. Convert each local opening interval into candidate instants using the tenant's IANA timezone.
4. Exclude closed dates, persisted exceptions, holidays and dates outside the service's booking horizon.
5. Exclude intervals occupied by active appointments for the same schedulable resource.
6. Apply service-specific duration, pre/post buffers, and resource eligibility before returning slots. The preparation buffer must fit inside opening hours and begin after the current-time cutoff; the cleanup buffer must also fit before closing.
7. Return timezone-aware ISO-8601 timestamps plus the timezone name and duration. Display labels are informational; the instant is authoritative.
8. Return no more than a bounded number of slots and never expose other tenants' appointments or customer details.

## Daylight-saving time

The calculation engine detects wall-time validity using round-trip conversion for both folds:
- Nonexistent local times are not offered.
- Ambiguous local times are not offered until the product exposes a clear offset/fold choice.
- Slots whose start/end offsets differ or whose elapsed duration differs from the requested duration are omitted.
- Persisted appointment instants remain normalized to UTC; the tenant timezone is retained for presentation and future recurrence calculations.

## Booking and race safety

Availability is advisory because another caller may book a slot after it is displayed. The booking transaction repeats overlap and configured opening-hours/date-exception checks while holding SQLite's `BEGIN IMMEDIATE` serialization lock. For service bookings, the preparation window must still be in the future, and both buffers must fit inside the applicable business-hours interval. A slot is confirmed only after the database commit succeeds. Legacy organizations without configured weekly hours are not constrained by an opening-hours policy until they configure it.

The current overlap scope is tenant-wide. The target model is resource-specific:
- A booking consumes one eligible resource (technician, room, vehicle or generic capacity unit).
- Two appointments may overlap when they use different resources and business policy allows it.
- A resource cannot be double-booked, including through simultaneous API requests.
- Resource assignment, appointment interval and outbox event must commit atomically.

## Exceptions and lifecycle

Dated overrides (special opening hours and closures) are persisted and auditable through the calendar API. The broader model must still support staff leave, service pauses, cancellation cutoffs, booking lead time, maximum advance booking, and manual resource blocks. Every override must remain tenant-scoped and auditable.

Appointment lifecycle events remain:
- `appointment.created`
- `appointment.rescheduled`
- `appointment.cancelled`

Events must be written in the same transaction as the state change and contain only the minimum operational data required by downstream automations. Delivery remains asynchronous and at-least-once; consumers deduplicate by event ID.

## Rollout order

1. Validate and normalize weekly opening hours. **Implemented.**
2. Add a pure timezone-safe availability engine with DST, occupancy and dated-override tests. **Implemented and exposed through authenticated and trusted-room preview endpoints.**
3. Persisted dated exceptions with tenant isolation and owner/admin controls. **Implemented.**
4. Re-check configured opening hours and dated exceptions atomically during create/reschedule. **Implemented for tenant-wide scheduling.**
5. **Add tenant-scoped service definitions with durations and buffers. Implemented.**
6. **Enforce service-aware availability and booking. Implemented:** active service ID required for Builder availability and service-based appointment creation; duration/buffers derived server-side, snapshotted on booking, and checked atomically.
7. Add schedulable resources and tenant-scoped resource calendars.
8. **Expose safe appointment creation and confirmation to the trusted Alex tool bridge. Implemented:** `POST /internal/v1/livekit/builder/appointments` accepts service ID, start instant and optional notes; tenant/call are room-derived and duration/end are server-derived. Confirmation is returned only after transaction commit.
9. Add resource-specific concurrent booking guarantees and tests.
10. Test complete call flows before enabling appointment tools in LiveKit Builder.

No external calendar, email, SMS, telephony or paid scheduling service is required for the initial local implementation.


## Schedulable resource catalogue (foundation)

Implemented in `app/resource_catalog.py`:
- Tenant-scoped resources for `technician`, `room`, `vehicle`, `equipment` and generic `capacity` units.
- Owner/admin-only authenticated API for create, update and soft deactivation; all tenant members can list resources.
- Audit metadata records creator/updater and timestamps. Resources are deactivated, not hard-deleted, so later booking history can retain stable references.
- Services can have an explicit eligible-resource set through `PUT /api/v1/organizations/{tenant_id}/services/{service_id}/resources`; read it through the matching GET endpoint.
- Eligibility replacement is transactional. A resource must be active and belong to the same tenant; a service or resource from another tenant is indistinguishable from a missing record.
- Without an explicit mapping, only active technicians are eligible by default. Rooms, vehicles and equipment must be explicitly assigned to a service.

Important boundary: this is the resource catalogue and service-eligibility layer only. Service-based appointments now persist an automatically selected eligible resource and can be booked concurrently across distinct resources. Resource-specific working hours and absence calendars are not yet implemented; all resources currently inherit company opening hours and dated company exceptions. The caller/LLM cannot choose a resource.


## Resource-aware booking and availability

The resource catalogue is now connected to service appointment creation:
- When a tenant has active schedulable resources and a service booking is created, the store selects the least-loaded eligible resource whose calendar is free (with a stable name/ID tie-break) for the full interval including preparation and cleanup buffers.
- Explicit service-resource mappings restrict candidates. Without an explicit mapping, active technicians in that tenant are eligible by default; rooms, vehicles and equipment must be explicitly assigned to a service.
- Allocation, overlap checks and appointment insert run inside the same `BEGIN IMMEDIATE` transaction. Two simultaneous callers cannot claim the same resource interval; separate eligible resources can serve the same time.
- Existing legacy/unassigned appointments block every resource. New service appointments receive a `resource_id` snapshot; the LLM and public booking payload cannot choose or override it.
- Rescheduling preserves the original resource assignment and checks that resource calendar plus legacy unassigned appointments. It does not silently move a confirmed booking to another technician.
- The availability preview fans out over eligible resource calendars, merges duplicate customer-facing times, and returns `available_resource_count` without exposing internal resource IDs. Booking always rechecks and allocates transactionally; preview does not reserve a slot.
- Tenants with no active resources retain the legacy tenant-wide calendar while configuring their resource pool. If active resources exist but none are eligible/free, a service booking is rejected rather than silently falling back to an arbitrary resource.

The allocator prefers the eligible resource with the fewest currently scheduled appointments, using a stable name/ID tie-break. It is a simple load-balancing heuristic, not an optimization across travel distance, skill level or shift preference. Resource-specific weekly shifts, personal holidays/absences, travel time, geographic routing, skills/certifications and a fairness/least-loaded allocator remain future enhancements. Generic duration-only previews and legacy `service_name` bookings remain tenant-wide.


Resource assignment is currently one schedulable unit per appointment. A service that simultaneously requires a technician plus a vehicle or room cannot yet reserve that combination as a multi-resource bundle. To model a room or vehicle today, explicitly include it as an eligible alternative for that service; do not treat that as a guarantee that a technician is also reserved. Multi-resource requirements and atomic bundle allocation remain a separate future feature.


## Supabase PostgreSQL allocator

The dashboard's v2 appointment API uses the PostgreSQL `create_appointment`, `reschedule_appointment` and `cancel_appointment` RPCs. Creation is transaction-scoped, uses a tenant/resource advisory lock, picks the least-loaded active eligible technician, honors service buffers and relies on GiST exclusion constraints as a final concurrency guard. If no active technician exists, the allocator uses a tenant-wide unassigned capacity mode; if technicians exist but none is free/eligible, it rejects the booking. Rescheduling preserves the original duration and the same resource; conflicting changes are rejected by the exclusion constraint. The current allocator does not yet evaluate individual working hours, holidays, travel time or calendar exceptions.


## Resource management API

Tenant owners/admins can create, edit and activate/deactivate technicians, rooms, vehicles, equipment and capacity resources through the Supabase v2 `/resources` endpoints. Members can read the resource list. Deactivation is used instead of hard deletion so historical appointment references remain valid. The current scheduler uses active technicians for automatic assignment; it does not yet support individual shifts, holidays, absences or travel-time windows.


## Supabase calendar closures

The Supabase-backed calendar supports full-day closure exceptions in `calendar_exceptions`. Owners/admins can add and remove dates in the dashboard; all members can read them. An empty interval array means closed for the whole local business date. A database trigger validates every appointment insert and reschedule against the tenant's configured weekly opening hours and date exception, using the business profile's IANA timezone. An exception overrides the weekly hours for that date and blocks booking even when no weekly schedule has been configured. If no exception exists and no weekly schedule is configured, the trigger does not invent one; the LiveKit availability tool separately refuses to quote slots until a complete weekly schedule exists. Partial-day exception windows are not yet exposed in the dashboard.


## Per-service technician eligibility

Owners/admins can set the eligible technician set for each service from the service catalogue. The change is atomic: existing eligibility rows are replaced in one database transaction, and the database rejects inactive, non-technician or cross-tenant resource IDs. An empty selection means any active technician is eligible. If no eligibility rows exist, the scheduler preserves the same default behavior. The assignment engine still chooses the least-loaded eligible technician and prevents overlapping appointments.


## Dashboard weekly agenda navigation

The dashboard agenda presents the active appointments returned by the authenticated API for the selected Monday-to-Sunday week. Each day tile shows its appointment count and can be selected to filter the list to that date; selecting the active day again clears the filter. The “Toda la semana” control restores the full weekly list, and “Esta semana” returns to the current week after browsing another week. Previous/next week navigation clears the day filter so a selection from an earlier week cannot silently carry into a different date range. Cancelled and completed appointments are excluded from this operational view; the API remains the source of truth for appointment state and cancellation.
