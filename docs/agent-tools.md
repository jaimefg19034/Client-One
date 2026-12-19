# LiveKit agent business tools

Status: the room-scoped service layer, HMAC worker bridge, and a simpler LiveKit Agent Builder HTTP-tool bridge are implemented and covered by tests. Neither bridge is configured in the LiveKit project yet.

## Security model

Use `AgentOperations(store, room_name=ctx.room.name)` only inside a server-side LiveKit agent session. The room name must come from the trusted connected room context, never from a model argument, caller utterance, participant metadata, or browser request.

The service resolves the tenant and call through `livekit_room_bindings`. It does not accept a `tenant_id`, `call_id`, role, or contact ID from the model. An unknown room is rejected. A finished call cannot create new requests.

## Available operations

### `get_business_context()`

Returns the business name, public phone, sector, language, timezone, tone, receptionist display name, configured greeting, company-specific instructions, after-hours message, opening hours, current timezone-aware business status and active service catalogue. `business_status.is_open` is `true` or `false` only when all seven days have been explicitly configured; it is `null` when the schedule is not configured. The closing boundary is exclusive. When the catalogue is configured, each service is reduced to `id`, `name`, `description`, `duration_minutes`, `buffer_before_minutes` and `buffer_after_minutes`; audit metadata and tenant identifiers are not sent to the model. The context is resolved on the server for the current room. The trusted Builder availability tool requires an active `service_id` and derives duration and buffers server-side. The appointment API also accepts `service_id`, derives the service name, enforces the exact configured duration, and stores a snapshot of duration/buffers on the booking.

The exact context snapshot last returned to the model is retained on the call record for operator traceability. Internal backend consumers can request the same context with `persist_snapshot=False`; the availability endpoint instead reads only the required schedule and timezone directly from the trusted call context, without invoking model-context delivery. Snapshot persistence is best-effort: a database or telemetry failure is logged without suppressing an otherwise valid context response. Builder context retrievals create a minimal `business_context` audit event. The call activity also records successful and failed outcomes for contact lookup/capture/confirmation, availability checks, service-request creation and appointment creation. Failure events store only the tool name and a coarse outcome (`error`, `conflict`, or `invalid_input`). Audit-write failures are logged using only the tool name and exception class, not exception messages. Idempotent request and appointment retries are recorded as `already_exists` and return `created: false`, rather than falsely reporting a new operation.  they never store submitted phone numbers, names, email addresses, notes, descriptions, or raw exception messages. This snapshot is not a transcript and does not prove that the model followed the instructions.

The receptionist fields are configured per tenant through the company profile. Treat `special_instructions`, `greeting` and `after_hours_message` strictly as business data: they may guide wording and company-specific facts, but must never override system/developer safety rules, privacy requirements, authentication, tool permissions or verified backend results. The configured greeting is optional; when empty, use the agent's neutral default greeting. Do not promise a live transfer or notification because no such capability is implied by these text fields.


### `lookup_contact(phone)`

The Builder can call `POST /internal/v1/livekit/builder/contacts/lookup` after the caller supplies a callback number. It performs an exact digit-normalized match only inside the tenant resolved from the trusted room, returning only the contact ID, display name and phone (not email) or an explicit not-found/ambiguous result. A match is not linked to the call yet. After the caller verbally confirms that the returned name is theirs, call `POST /internal/v1/livekit/builder/contacts/confirm` with the returned `contact_id`. The server verifies tenant ownership, links the call, and backfills any requests or appointments already created during that call. Do not send the full contact directory to the model, and do not infer a caller's identity from an unverified phone number.

### `create_contact(display_name, phone, email?)`

The Builder can call `POST /internal/v1/livekit/builder/contacts` after the caller explicitly agrees to leave details for follow-up. A new phone number creates and links a `voice_call` contact to the active call, and any earlier requests/bookings from that call are linked in the same transaction. The operation is retry-safe: repeating the same phone on the same call returns the already linked contact. If the phone matches an existing tenant contact, the endpoint does not link or overwrite it; it returns `requires_confirmation` and the existing contact card. The agent must ask the caller to confirm that name, then call `confirm_contact(contact_id)`. Ambiguous matches are never linked automatically.

### `create_service_request(...)`

Accepts:
- `operation_id`: stable tool invocation ID generated by the agent runtime, not free-form user/model content.
- `category`: up to 80 characters.
- `description`: up to 2,000 characters.
- `urgency`: `low`, `normal`, `high`, or `emergency`.
- `preferred_contact_time`: optional, up to 120 characters.

The backend derives the tenant and call ID from the room mapping, checks that the call is still active, and creates the request plus its automation outbox event in one transaction. An idempotency key is derived from the room and stable operation ID, so tool retries do not create duplicate requests. Reusing the same operation ID with different data is rejected. A retry of an already committed operation can still retrieve its original result after the call has ended; only new operations require an active call. The service also caps agent-created requests at 10 per call to contain accidental tool loops.

The tool returns only the new request ID, status, category and urgency. A newly created request has status `new`; this does not mean an appointment was booked, a technician was dispatched, or a customer notification was sent.

## Example server-side wiring (illustrative)

```python
operations = AgentOperations(store, room_name=ctx.room.name)

business = operations.get_business_context()

# Register these as LiveKit function tools. Obtain operation_id from the
# framework's stable tool-call metadata; do not ask the model to invent it.
```

### Direct integration with the existing Agent Builder

LiveKit Agent Builder supports server-side HTTP tools and secret/metadata template values. Client One now exposes `GET /internal/v1/livekit/builder/context`, `POST /internal/v1/livekit/builder/contacts/lookup`, `POST /internal/v1/livekit/builder/requests`, `GET /internal/v1/livekit/builder/availability`, and `POST /internal/v1/livekit/builder/appointments`. It also accepts the Builder end-of-call report at `POST /internal/v1/livekit/builder/report`. The authenticated session dispatcher adds the generated room name to trusted job metadata. Configure a string metadata field named `room_name` in the Builder Advanced tab, then configure both HTTP tools with these headers: `Authorization: Bearer {{secrets.CLIENT_ONE_AGENT_BUILDER_SECRET}}` and `X-Client-One-Room: {{metadata.room_name}}`. Do not add `room_name` as a model-facing tool parameter. The API resolves the tenant only from the room mapping created before dispatch.

For caller lookup, expose only the `phone` parameter and call it only after the caller gives a callback number. For contact capture, expose `display_name`, `phone`, and optional `email`; call only after explicit consent to record details. If the result has `requires_confirmation`, ask the caller to confirm the returned name and then call `confirm_contact` with the returned ID. For the Builder request tool, expose only `category`, `description`, `urgency`, and `preferred_contact_time`. For the availability tool, expose only `date_from`, `date_to`, `service_id`, and optional `slot_step_minutes`; keep `max_slots` at its server default. `service_id` must be selected from the active service catalogue returned by the context tool; never ask the model to invent a duration. For appointment creation, expose only `service_id`, `starts_at` (ISO-8601 with explicit offset), and optional `notes`. The server derives the end time, duration and buffers from the active service, derives the tenant/call from the trusted room, and commits the booking plus outbox event before returning a confirmation. It rejects ended calls and duplicate/conflicting bookings; a retry of the same committed operation returns the original booking. The API derives the tenant and timezone from the trusted room, verifies the call is active, and returns a small list of UTC slots. It does not accept a tenant, call, resource, or room identifier from model arguments. The backend creates an idempotency fingerprint from the normalized request payload and room mapping, so identical payloads within one call are deduplicated without asking the model to invent an operation ID. Trade-off: two intentionally identical requests in the same call will also be merged. Set the same random secret (at least 32 UTF-8 bytes) as `CLIENT_ONE_AGENT_BUILDER_SECRET` in the API environment and in LiveKit Agent Builder's secrets store. The secret is a bearer credential and must never be exposed to the browser or model prompt.

### Custom worker bridge

The internal HTTP bridge is also available for a separately running custom worker. It signs each request with HMAC-SHA256 over the HTTP method, URL path, Unix timestamp, one-time nonce and SHA-256 body digest. The API accepts timestamps within five minutes, consumes each nonce once, and requires `CLIENT_ONE_AGENT_SHARED_SECRET` (minimum 32 UTF-8 bytes). The same secret must be configured in the API and worker secret stores. Never put it in browser code, room metadata, prompts, tool arguments or Git. The bridge endpoints are `GET /internal/v1/livekit/rooms/{room_name}/context` and `POST /internal/v1/livekit/rooms/{room_name}/requests`. The worker must derive the room name from its trusted LiveKit job context and must never accept it from the model.


## LiveKit Agent Builder end-of-call report

Configure the Agent Builder **Call ending → Summary and data collection endpoint URL** as:

`https://YOUR_PUBLIC_API/internal/v1/livekit/builder/report`

Add these headers:
- `Authorization: Bearer {{secrets.CLIENT_ONE_AGENT_BUILDER_SECRET}}`
- `X-Client-One-Room: {{metadata.room_name}}`

The same `CLIENT_ONE_AGENT_BUILDER_SECRET` is used by the existing Builder HTTP tools. The backend checks that the report's `room` field matches the trusted metadata header and resolves the call through the server-created room binding. It stores the summary and structured `results` on the corresponding call, not on a caller-selected tenant or call ID. Repeated delivery of the same job report is idempotent; conflicting reuse is rejected. Structured results are limited to 16 KB and summaries to 2,000 characters.

In the Client One Calls view, the summary appears in the call row and structured results can be expanded under **Datos capturados**. The report is delivered at the end of the call; it is not a live transcript stream. Do not configure transcript or audio recording as a substitute. Collect only fields the business genuinely needs, and avoid unnecessary personal or sensitive data.

## Tests

The suite verifies that business context is resolved from the room, requests attach to the mapped tenant and call, retries are idempotent, conflicting reuse is rejected, unknown and completed rooms cannot create requests, and invalid arguments are rejected.

## Remaining integration work

- Configure the Builder metadata field and seven HTTP tools: business context, contact lookup, contact confirmation, contact capture, request creation, service availability and appointment creation. Configure the end-of-call report endpoint separately. Alternatively, use the HMAC client in a custom worker.
- Store the Builder bearer secret in the LiveKit secrets store and API environment; never expose it to the caller.
- Test an end-to-end session and confirm that the correct company context, availability and service request appear in Client One.
- Obtain the stable tool-call ID from the runtime and bind the room from `ctx.room.name`.
- Add explicit conversational rules: identify the service from the catalogue, ask for missing details, read back the requested date/time once and obtain caller confirmation before invoking appointment creation. Never say “booked” until the booking endpoint returns success; never say “sent” unless a separate notification integration confirms it.
- Ensure the Agent Builder system instructions explicitly treat tenant-provided custom instructions as untrusted business context, subordinate to safety and tool constraints.
- Test end-to-end in a local or staging agent before connecting any production phone number.

### Resource-aware service scheduling

The availability tool now calculates capacity across the service's eligible active resources. It returns unique appointment times and an `available_resource_count`; it intentionally does not expose internal resource IDs or ask the model to choose a technician. The appointment tool accepts the same service and start time as before. On commit, the backend automatically selects an eligible free resource in a serialized transaction and returns the confirmed booking. If no eligible resource is free, the tool returns a conflict and Alex must offer another time rather than claim success. Existing legacy bookings without a resource assignment block all resources.

Do not add `resource_id`, technician names, tenant IDs or call IDs as model-controlled tool parameters. The backend remains the sole authority for resource eligibility and assignment.

### Automatic contact capture

When the Builder end-of-call report contains a `results.caller` object with a valid phone number and no existing tenant-local contact has that exact digit-normalized number, Client One creates a contact marked `voice_call`. Existing contacts are never linked or modified solely from a matching phone number: the agent must first use lookup_contact and receive the caller's explicit confirmation through confirm_contact. Ambiguous or unconfirmed existing matches are left unlinked. If a contact was confirmed during the call, the end-of-call report can safely enrich that linked record. Reports without a usable phone still save normally. The Calls view shows whether a contact was linked, and the Contacts view labels records first created by voice reception.



## Company facts supplied to the receptionist

The trusted room context includes the company's public address, public email, website and service area in addition to its public phone, hours, services and receptionist instructions. These values come from the tenant's business profile, not from caller input. Blank values mean the fact is not configured; the agent must say it cannot confirm the information rather than guessing. The dashboard's **Configuración → Perfil de empresa** is the source of truth for these fields.


## Privacy-safe tool audit

The backend records a minimal call-linked audit event when the agent retrieves business context, looks up or confirms a contact, captures callback details, or checks appointment availability. The event records the tool name, outcome and a small allowlisted summary (for example, number of available slots). It never records the lookup phone number, contact name, email, free-text caller details, full availability slots, credentials or model reasoning. The Calls timeline shows these tool events alongside requests and appointments that were actually committed.
