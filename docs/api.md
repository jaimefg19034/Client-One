# API surface (development)

The API is an early development surface, not a production-ready public service. Run it locally with `uvicorn app.main:app --reload` and inspect the generated OpenAPI document at `/docs`. Responses include browser security headers. Authenticated `/api/v1/*`, `/api/v2/*`, internal agent and webhook responses are marked `Cache-Control: no-store, private`.

## Supabase Auth and onboarding (v2)

These routes use `SUPABASE_URL` and `SUPABASE_PUBLISHABLE_KEY`. Supabase Auth verifies credentials and access tokens; the API never trusts a user ID, role, or tenant ID from request JSON. Signup is disabled by default and requires `CLIENT_ONE_PUBLIC_SIGNUP_ENABLED=true`. Confirmation and recovery redirects use `CLIENT_ONE_APP_URL` when configured. Public auth endpoints use the local SQLite limiter by default. For multi-instance production, apply the `shared_auth_rate_limit` migration, configure the backend-only `SUPABASE_SECRET_KEY`, then explicitly set `CLIENT_ONE_SHARED_AUTH_RATE_LIMIT=true`. In shared mode, database errors fail closed with HTTP 503; the API never silently falls back to per-instance counters.

| Method | Path | Purpose |
| --- | --- | --- |
| POST | `/api/v2/auth/signup` | Create an Auth identity and request email confirmation; no tenant or pre-confirmation session is created |
| POST | `/api/v2/auth/login` | Verify credentials through Supabase Auth and return access/refresh tokens |
| POST | `/api/v2/auth/refresh` | Rotate a Supabase session |
| POST | `/api/v2/auth/logout` | Revoke the current Supabase session |
| POST | `/api/v2/auth/recover` | Request password recovery without disclosing whether an email exists |
| PUT | `/api/v2/auth/password` | Change password after re-authenticating with the current password; rotates the session |
| PUT | `/api/v2/auth/password/recovery` | Set a new password from a valid recovery session |
| GET | `/api/v2/me` | Verify the Supabase user and return their organizations |
| GET | `/api/v2/organizations` | List organizations from an RLS-protected PostgreSQL RPC |
| POST | `/api/v2/organizations` | Atomically create organization, owner membership and business profile using an invoker-rights RPC |

The dashboard's core business modules now use the Supabase-backed v2 routes below. All routes verify the bearer with Supabase Auth, verify tenant membership, and forward the user's JWT to PostgREST so RLS remains active. Writes to requests and appointments use transaction-safe PostgreSQL RPCs.

| Method | Path | Access / behavior |
| --- | --- | --- |
| GET/PATCH | `/api/v2/organizations/{tenant_id}/profile` | Tenant member read; owner/admin update |
| GET/POST | `/api/v2/organizations/{tenant_id}/contacts` | Member read; owner/admin/operator create |
| PATCH/DELETE | `/api/v2/organizations/{tenant_id}/contacts/{contact_id}` | Ops update; owner/admin anonymize |
| GET | `/api/v2/organizations/{tenant_id}/calls` | Tenant members; safe fields only, no raw agent context/results |
| GET | `/api/v2/organizations/{tenant_id}/calls/{call_id}` | Tenant members; safe call summary and chronological tool/request/appointment activity, without raw agent context/results |
| GET | `/api/v2/organizations/{tenant_id}/requests` | Tenant members |
| POST | `/api/v2/organizations/{tenant_id}/requests` | Owner/admin/operator; idempotent transactional RPC + outbox |
| PATCH | `/api/v2/organizations/{tenant_id}/requests/{request_id}/status` | Owner/admin/operator; validated transitions + outbox |
| GET/POST | `/api/v2/organizations/{tenant_id}/services` | Member read; owner/admin writes |
| PATCH | `/api/v2/organizations/{tenant_id}/services/{service_id}` | Owner/admin |
| GET | `/api/v2/organizations/{tenant_id}/services/{service_id}/resources` | Tenant members; selected eligible technicians |
| PUT | `/api/v2/organizations/{tenant_id}/services/{service_id}/resources` | Owner/admin; atomic technician eligibility replacement; empty list means all active technicians |
| GET | `/api/v2/organizations/{tenant_id}/calendar/exceptions` | Tenant members; date filters supported |
| POST | `/api/v2/organizations/{tenant_id}/calendar/exceptions` | Owner/admin; create a full-day closure |
| DELETE | `/api/v2/organizations/{tenant_id}/calendar/exceptions/{exception_date}` | Owner/admin |
| GET | `/api/v2/organizations/{tenant_id}/resources` | Tenant members |
| POST | `/api/v2/organizations/{tenant_id}/resources` | Owner/admin; create technician, room, vehicle, equipment or capacity |
| PATCH | `/api/v2/organizations/{tenant_id}/resources/{resource_id}` | Owner/admin; edit or activate/deactivate |
| GET/POST | `/api/v2/organizations/{tenant_id}/appointments` | Member read; owner/admin/operator create with atomic resource assignment |
| PATCH | `/api/v2/organizations/{tenant_id}/appointments/{appointment_id}` | Owner/admin/operator; reschedule preserving duration |
| POST | `/api/v2/organizations/{tenant_id}/appointments/{appointment_id}/cancel` | Owner/admin/operator |
| GET | `/api/v2/organizations/{tenant_id}/automation-events` | Tenant members; safe outbox metadata only |
| GET | `/api/v2/organizations/{tenant_id}/integrations/livekit` | Owner/admin/operator; reports Supabase persistence, server secrets, deployment and Builder verification separately |
| POST | `/api/v2/organizations/{tenant_id}/livekit/session` | Owner/admin/operator; creates a Supabase room binding before dispatch and returns a short-lived participant token only when all production readiness flags are verified |

Direct authenticated table writes to `service_requests` and `appointments` are revoked; only the role-checked RPCs can create/change them. Appointment overlap is protected by PostgreSQL exclusion constraints, including service buffers. The Supabase outbox is written transactionally. A separate PostgreSQL worker is implemented (`python -m app.supabase_automation_worker`) but remains stopped until a server-only `SUPABASE_SECRET_KEY` and signed HTTPS webhook are configured; the SQLite worker does not consume Supabase events.

The legacy `/api/v1/*` routes remain for older local/development workflows and use SQLite sessions. **Do not mix their tokens with Supabase sessions.** The dashboard now uses the v2 route builder. LiveKit room sessions/webhooks and the automation worker still require migration before full production cutover.

The UI role gates for these operations are documented in [roles-and-permissions.md](roles-and-permissions.md). The backend remains authoritative; never rely on frontend visibility as an authorization control.

## Public system routes

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/health` | Liveness |
| GET | `/health/ready` | Database readiness |
| GET | `/api/v1` | API metadata |
| POST | `/webhooks/livekit` | Signed LiveKit webhook; requires configured project credentials |
| POST | `/internal/v1/livekit/builder/report` | Authenticated Agent Builder end-of-call summary and structured results; room bound by trusted metadata header |
| POST | `/internal/v1/livekit/builder/contacts/lookup` | Authenticated exact caller-phone lookup within the room-bound tenant |
| POST | `/internal/v1/livekit/builder/contacts/confirm` | Link a lookup result after caller confirmation; tenant and call are room-bound |
| POST | `/internal/v1/livekit/builder/contacts` | Create or resolve a caller contact for the active room-bound call |

Agent Builder report payloads accept at most 16 KiB of structured `results`. Before persistence, the API removes caller/contact/customer identity fields (including common camelCase variants for names, phone numbers, email addresses and postal addresses) and redacts email addresses and phone numbers in retained text values. Oversized or non-finite JSON values are rejected with HTTP 422; the report never links a caller contact by itself.

## Private routes

All private routes require an active session:

`Authorization: Bearer <access_token>`

The token is resolved against a server-side SHA-256 hash. Expired and revoked sessions are rejected. The logout route revokes the current token; clients must discard it after a successful response. Tenant IDs in URLs are selectors only; access is granted only after the backend finds a membership for the authenticated user.

| Method | Path | Access |
| --- | --- | --- |
| GET | `/api/v1/me` | Any authenticated user |
| POST | `/api/v1/logout` | Any authenticated user |
| POST | `/api/v1/password/change` | Any authenticated user; verifies the current password, rotates the current session and revokes all other sessions |
| GET | `/api/v1/organizations/{tenant_id}/profile` | Tenant members |
| PATCH | `/api/v1/organizations/{tenant_id}/profile` | Owner/admin |
| GET | `/api/v1/organizations/{tenant_id}/requests` | Tenant members |
| POST | `/api/v1/organizations/{tenant_id}/requests` | Owner/admin/operator |
| PATCH | `/api/v1/organizations/{tenant_id}/requests/{request_id}/status` | Owner/admin/operator |
| GET | `/api/v1/organizations/{tenant_id}/contacts` | Tenant members |
| POST | `/api/v1/organizations/{tenant_id}/contacts` | Owner/admin/operator |
| PATCH | `/api/v1/organizations/{tenant_id}/contacts/{contact_id}` | Owner/admin/operator |
| DELETE | `/api/v1/organizations/{tenant_id}/contacts/{contact_id}` | Owner/admin; anonymizes direct identifiers while preserving linked operational history |
| GET | `/api/v1/organizations/{tenant_id}/calls` | Tenant members |
| GET | `/api/v1/organizations/{tenant_id}/calls/{call_id}` | Tenant members |
| GET | `/api/v1/organizations/{tenant_id}/integrations/livekit` | Non-secret LiveKit dispatch and Builder API readiness flags for tenant members |
| POST | `/api/v1/organizations/{tenant_id}/livekit/session` | Owner/admin/operator; requires LiveKit configuration |
| GET | `/api/v1/organizations/{tenant_id}/services` | Tenant members; optional `active_only=true` filter |
| POST | `/api/v1/organizations/{tenant_id}/services` | Owner/admin; create a service definition |
| PATCH | `/api/v1/organizations/{tenant_id}/services/{service_id}` | Owner/admin; update or soft-deactivate a service |
| GET | `/api/v1/organizations/{tenant_id}/calendar/availability` | Tenant members; exactly one of `service_id` or legacy `duration_minutes` |
| GET | `/api/v1/organizations/{tenant_id}/appointments` | Tenant members |
| POST | `/api/v1/organizations/{tenant_id}/appointments` | Owner/admin/operator |
| PATCH | `/api/v1/organizations/{tenant_id}/appointments/{appointment_id}` | Owner/admin/operator; reschedule |
| POST | `/api/v1/organizations/{tenant_id}/appointments/{appointment_id}/cancel` | Owner/admin/operator |

A tenant that the user does not belong to returns the same 404 response as an unknown tenant. A viewer cannot modify company configuration or create operational requests. Service catalogue entries are tenant-scoped and expose a duration (5–720 minutes) plus optional pre/post buffers (0–240 minutes each). Operators and viewers can read; only owners/admins can create, update or deactivate. Deactivation is soft so historical records remain meaningful. The active catalogue is included in trusted Agent Builder business context. Availability can be queried by `service_id`; the Builder endpoint requires it and derives duration/buffers from the active tenant service. Appointment creation accepts either a legacy `service_name` interval or `service_id` with exact configured duration. Service-based bookings snapshot duration and buffers, and conflict/opening-hour checks include those buffers. Rescheduling preserves the original snapshot; retries remain idempotent after later service edits or deactivation.

## Internal LiveKit worker routes

These routes are not browser APIs. Each request must include:
- `X-Client-One-Timestamp`: Unix timestamp in seconds.
- `X-Client-One-Nonce`: unique random URL-safe nonce.
- `X-Client-One-Signature`: lowercase hexadecimal HMAC-SHA256.

The signed canonical message is the UTF-8 encoding of five newline-separated fields: uppercase HTTP method, URL path (without query string), timestamp, nonce, and lowercase SHA-256 hex digest of the exact request body. The HMAC key is `CLIENT_ONE_AGENT_SHARED_SECRET`, which must contain at least 32 UTF-8 bytes. The API rejects timestamps more than five minutes from its clock and rejects a nonce after its first successful use. Nonces are stored in the application database; therefore multiple API instances must share the same production database. Do not configure this secret in a browser or expose it to callers.

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/internal/v1/livekit/rooms/{room_name}/context` | Resolve business context from the trusted room mapping |
| POST | `/internal/v1/livekit/rooms/{room_name}/requests` | Create an idempotent request for that room's mapped call |

The worker must derive `room_name` from its trusted LiveKit job context. The API does not accept tenant or call identifiers in the JSON body. Missing/weak configuration returns 503; invalid signatures or stale timestamps return 401; nonce reuse returns 409. These endpoints are implemented, but no worker-side signer, deployed worker or live agent tool registration is configured yet.

## LiveKit Agent Builder routes

The Agent Builder can call these server-side HTTP tools using its secret and metadata templates. The backend requires:
- `Authorization: Bearer {{secrets.CLIENT_ONE_AGENT_BUILDER_SECRET}}`
- `X-Client-One-Room: {{metadata.room_name}}`

The authenticated session endpoint injects the generated room name into dispatch metadata. Configure a string metadata field called `room_name` in the Agent Builder Advanced tab and use it only in the `X-Client-One-Room` header; do not expose it as an LLM tool argument. Store the same random secret (at least 32 UTF-8 bytes) in the API environment and LiveKit secrets store.

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/internal/v1/livekit/builder/context` | Read business context for the room in the trusted header |
| POST | `/internal/v1/livekit/builder/requests` | Create an idempotent request for that room |
| GET | `/internal/v1/livekit/builder/availability` | Preview slots using active `service_id` from that room's tenant catalogue |
| POST | `/internal/v1/livekit/builder/appointments` | Create an appointment using trusted room/call and server-derived service duration |

The request tool accepts `category`, `description`, `urgency`, and `preferred_contact_time`; it does not accept a tenant, call, or operation ID. The appointment tool accepts only `service_id`, timezone-aware `starts_at`, and optional `notes`; it derives the appointment end from the active tenant service and derives tenant/call IDs from the trusted room. It commits the booking and `appointment.created` outbox event atomically, rejects inactive calls/services and overlaps, and returns a compact confirmation only after commit. The backend generates a deterministic idempotency fingerprint from the request contents and mapped room. This intentionally merges identical requests in the same call to prevent duplicate creation on tool retries. Missing/weak secret returns 503; invalid bearer credentials or room headers return 401. These endpoints are intended for LiveKit Builder HTTP tools, not browser clients.

## Profile updates

Only these fields are accepted: `sector`, `language`, `timezone`, `tone`, `assistant_name`, `greeting`, `special_instructions`, `after_hours_message`, `public_phone`, `public_address`, `public_email`, `website`, `service_area`, `opening_hours`, and `services`. Unknown properties are rejected. Public address is limited to 240 characters, public email and phone to 254 and 40, website to 240 (HTTPS only, without embedded credentials), and service area to 500. `assistant_name` is limited to 40 characters, `greeting` to 240, `special_instructions` to 1,500, and `after_hours_message` to 300. Text is trimmed; the assistant name cannot be blank. Empty public company facts can be cleared. These settings are tenant-scoped and included in trusted room business context for the agent. The context also calculates `business_status` in the company's IANA timezone; `is_open` is `null` until a complete seven-day schedule has been configured, avoiding a false assumption that an unset schedule means open or closed. Custom instructions are business context only and must never override system safety, privacy or backend tool permissions.

## Agent tool audit

The call activity feed includes privacy-minimized audit events for business-context retrieval, contact lookup/confirmation/capture and availability checks. These are distinct from persisted service requests and appointments. Lookup phone numbers, names, email, free-text, raw model output and full slot lists are not stored in the audit event.

## Call records

The tenant-scoped calls list and call detail include the end-of-call summary, structured Builder results, linked contact name/phone, the latest known agent job lifecycle state, the exact latest business-context snapshot delivered to the agent, and committed service requests/appointments created from that call. The action list is derived from the tenant-scoped request and appointment records; it does not invent activity or expose another tenant's records. The agent job status is populated only when LiveKit Cloud sends the corresponding signed job webhook events.

## LiveKit webhook

LiveKit sends signed `application/webhook+json` POST requests to `/webhooks/livekit`. The receiver verifies the raw UTF-8 body and Authorization JWT with the official LiveKit SDK. The endpoint requires `LIVEKIT_API_KEY` and `LIVEKIT_API_SECRET`; without them it returns 503. It rejects invalid signatures and payloads over 1 MiB. Duplicate event IDs are acknowledged without applying effects twice. Only rooms previously mapped by a trusted backend operation can update a call; unknown room names are recorded but never assigned to a tenant. Currently `room_finished` closes a mapped in-progress call and atomically inserts a `call.completed` event into the transactional automation outbox (only when the call actually transitions). Duplicate webhook delivery cannot create a second completion event. The authenticated session endpoint creates a unique room binding, explicitly dispatches the configured agent, and returns a room-scoped participant token with a ten-minute lifetime. The endpoint requires `LIVEKIT_URL`, `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET`, and `LIVEKIT_AGENT_NAME`; otherwise it returns 503. If dispatch fails, the call is marked failed and no participant token is returned. The endpoint does not provision phone numbers.

## Contacts and calls

Contacts can be created, searched by name/phone/email, and updated within the selected tenant. The API does not expose hard deletion: contacts may be referenced by service requests, so deletion needs a deliberate retention/anonymization policy. Viewers can read contacts but cannot create or edit them.

Call history currently exposes operational metadata only (room ID, timestamps, outcome and summary). It does not expose audio recordings or transcripts. Results can be filtered by outcome and are always tenant-scoped. Calls created through the authenticated LiveKit session endpoint are mapped before explicit dispatch, allowing subsequent verified webhooks to resolve their tenant. The session endpoint does not create phone numbers or deploy the agent worker.

## Service requests

The create payload accepts category, description, urgency, optional contact/call IDs and preferred contact time. The backend scopes the operation to the selected tenant and relies on composite foreign keys to reject references owned by another tenant.

An optional `Idempotency-Key` header makes retries safe within one tenant. Reusing the same key with the same request returns the existing request; reusing it with different request data returns 409. Blank keys are rejected rather than silently disabling idempotency. The store acquires a SQLite write reservation before checking the key, so simultaneous retries serialize and return the same winning record. The request and its automation outbox event are committed together.

Status changes use the existing state machine; illegal transitions return 409 and requests outside the tenant return 404. Viewers cannot change request state.

List filters support the request statuses `new`, `in_progress`, `waiting`, `resolved`, and `cancelled`; page size is limited to 100.

## Resources and service eligibility

The resource catalogue supports tenant-scoped technicians, rooms, vehicles, equipment and generic capacity units. All members can list resources; only owners/admins can create, edit, deactivate or change service eligibility. Deactivation is soft and preserves audit metadata.

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/v1/organizations/{tenant_id}/resources` | List resources; optional `kind` and `active_only` filters |
| POST | `/api/v1/organizations/{tenant_id}/resources` | Create a schedulable resource |
| PATCH | `/api/v1/organizations/{tenant_id}/resources/{resource_id}` | Edit or deactivate a resource |
| GET | `/api/v1/organizations/{tenant_id}/services/{service_id}/resources` | List resources eligible for a service |
| PUT | `/api/v1/organizations/{tenant_id}/services/{service_id}/resources` | Replace the service's eligible resource IDs |

Resource kinds are `technician`, `room`, `vehicle`, `equipment` and `capacity`. Resource IDs are checked against the route tenant and must be active when assigned. Foreign-tenant and missing resources both return 404. An empty eligibility set means the service is unrestricted and active technicians are eligible by default; rooms, vehicles and equipment require explicit service mapping.

This catalogue does not yet allocate resources to appointments. Booking and availability remain tenant-wide; no parallel booking by separate technicians is supported until resource calendars and atomic appointment assignment are implemented.

## Appointments

Appointment creation requires an ISO-8601 start and end datetime with an explicit UTC offset or timezone. The API normalizes instants to UTC, limits a booking to at most 12 hours, and rejects invalid intervals. An optional `Idempotency-Key` makes retries safe; reusing it with different booking data returns 409.

The store serializes booking attempts with a SQLite write transaction and rejects any interval that overlaps an existing `scheduled` appointment for that tenant. Adjacent intervals are allowed. Cancelled appointments release their interval. Rescheduling is also serialized, rejects conflicts, and only applies to scheduled bookings. Booking, rescheduling and cancellation each write a minimal transactional outbox event (`appointment.created`, `appointment.rescheduled` / `appointment.cancelled`). Contact and call references are protected by tenant-aware foreign keys. Viewers can read appointments but cannot create or cancel them.

This is the first booking primitive, not a complete calendar integration: business opening hours, staff/resource calendars, holidays, travel buffers, external calendar synchronization, rescheduling and customer notifications are not yet implemented. Do not tell a caller a slot is available until those scheduling rules are implemented and the booking endpoint has accepted the reservation.

## Automation outbox

`service_request.created`, `service_request.status_changed` and final call outcomes (`call.completed`, `call.failed`, `call.missed`) are written transactionally to the outbox. Status-change payloads contain the request ID and old/new states, not the request description or customer contact data. The worker bounds both delivery failures and repeated abandoned leases using its retry limit. Run `python -m app.automation_worker` as a separate process with the same `DATABASE_PATH` as the API and a configured signed webhook destination. See [automation.md](automation.md) for local setup, payload verification, retry behavior and deployment limits.

## Still pending before production

- Enable public signup only after Auth Site URL/Redirect URLs and reliable SMTP have been configured and tested. The endpoint and email confirmation flow exist; the feature flag remains off by default.
- Move bearer tokens from `sessionStorage` to HttpOnly/Secure/SameSite cookies and add CSRF protection.
- Move rate limiting from the local SQLite store to a shared store before horizontal scaling.
- Migrate LiveKit room bindings, webhooks, dispatch, agent reports and tool events from SQLite to PostgreSQL.
- Implement a Supabase-aware worker for the private PostgreSQL outbox; current worker only consumes SQLite events.
- Add a Supabase availability endpoint, technician shifts/absences, calendar exceptions and travel-time logic. Appointment creation itself is already transactional and conflict-safe.
- Finish real voice end-to-end tests, telephony/SIP, external calendar/CRM integrations, retention controls, backups and production observability.

Do not expose the backend publicly until the production gates in [architecture.md](architecture.md) are completed and independently reviewed.


## Resource-aware service bookings

Service-based appointment creation now automatically assigns an eligible active resource when the tenant has an active resource pool. The selected `resource_id` is returned in the authenticated dashboard/API response, but it is never accepted from the public booking payload or LiveKit model arguments. Allocation and conflict checks are serialized in the same database transaction. Explicit service-resource eligibility rules are enforced; absent an explicit rule, all active tenant resources are eligible. Existing appointments with no resource assignment block all resources for compatibility. Rescheduling retains the assigned resource.

Service availability previews merge the calendars of eligible resources and return `available_resource_count` for each unique time. They never expose resource IDs and do not reserve capacity. Appointment creation must still be treated as the final availability check. All resources currently inherit company opening hours and company-wide date exceptions; individual shifts, absences and travel buffers are not yet modelled. Tenants without active resources retain the legacy tenant-wide calendar.


### Contact privacy

The contact DELETE route is an anonymization operation, not a physical row deletion. It replaces the display name with a neutral marker and clears phone and email so appointments and service-request history can retain referential integrity. It is tenant-scoped and restricted to owners/admins. Repeating the operation is safe. This endpoint alone is not a complete GDPR erasure workflow: retention schedules, backups, logs, external processors and any separately stored copies must be handled by the eventual production data-governance process.


### Dashboard session isolation

The dashboard displays the authenticated email and the selected tenant membership role; it does not label every signed-in user as an administrator. On logout or an authentication/tenant rejection (401, 403 or 404 during workspace loading), browser session credentials and tenant-specific workspace state are cleared before the preview data is shown again. A transient failure during background polling does not silently replace live company data with demo data: the last successful snapshot remains visible with an explicit synchronization warning until connectivity returns. This is a temporary offline presentation, not a durable offline cache.

### Supabase password change and recovery

`PUT /api/v2/auth/password` requires a valid Supabase bearer token plus `current_password` and `new_password`. It re-authenticates with the current password, updates the password, revokes the old bearer session and returns a fresh access/refresh token pair. `PUT /api/v2/auth/password/recovery` accepts a valid recovery session and a new password without requiring the old password.

### Legacy SQLite password change

`POST /api/v1/password/change` requires the current bearer session and a JSON body containing `current_password` and `new_password` (minimum 12 characters). The endpoint applies independent fixed-window limits per account and per client IP. On success it changes the scrypt hash, revokes every existing session and returns one new 12-hour bearer token; the browser must replace its stored token immediately. A wrong current password does not revoke the current session. If the request fails after the server commits but before the response reaches the browser, the user must sign in again with the new password. Do not retry the old bearer token indefinitely.


## Gestión de miembros de la empresa

Los endpoints `GET /api/v2/organizations/{tenant_id}/members`, `PATCH /api/v2/organizations/{tenant_id}/members/{member_user_id}` y `DELETE /api/v2/organizations/{tenant_id}/members/{member_user_id}` permiten a propietarios y administradores consultar miembros, cambiar roles y retirar accesos. Todas las operaciones reenvían el JWT del usuario a PostgREST y quedan sujetas a RLS; la API aplica además límites explícitos: no se puede modificar ni retirar la propia membresía, los administradores no pueden modificar propietarios ni asignar el rol de propietario y la base de datos protege al último propietario. Las operaciones de cambio de rol y retirada de acceso están limitadas a 30 por hora y administrador.

La lista devuelve identificadores de usuario, rol y fecha de alta. No devuelve direcciones de correo porque el esquema actual no mantiene un directorio de identidades visible para la organización. La invitación por correo no está habilitada: requiere configurar un flujo de invitación verificada con Supabase Auth Admin y un secreto de servidor; no se usa una clave privilegiada en el navegador ni se simulan invitaciones.


### Health y readiness

- `GET /health` comprueba únicamente que el proceso está vivo.
- `GET /health/ready` verifica el almacenamiento legacy y la conectividad REST de Supabase.
- La respuesta incluye `shared_auth_rate_limit` (`disabled` o `enabled`). Si `CLIENT_ONE_SHARED_AUTH_RATE_LIMIT=true`, la readiness también invoca el RPC privado de salud del limitador; si falta la clave de servidor, la migración o la tabla, devuelve HTTP 503. No se considera listo un backend cuyo control de acceso compartido no puede funcionar.


## WhatsApp

- `GET /webhooks/whatsapp`: Meta subscription challenge; requires server-only `WHATSAPP_WEBHOOK_VERIFY_TOKEN`.
- `POST /webhooks/whatsapp`: verifies `X-Hub-Signature-256` against the exact raw body with `WHATSAPP_APP_SECRET`, normalizes supported events and persists them using service-role-only PostgreSQL RPCs. Returns 503 when durable storage is unavailable; never falls back to SQLite.
- `GET /api/v2/organizations/{tenant_id}/whatsapp/conversations`: authenticated tenant inbox read.
- `GET /api/v2/organizations/{tenant_id}/whatsapp/conversations/{conversation_id}/messages`: authenticated tenant message history. The conversation is checked against the requested tenant before messages are returned.

The read endpoints and webhook ingestion require the WhatsApp storage migration to be applied. No outbound send endpoint exists yet. The webhook does not make message content executable or trigger an automatic reply.
