# LiveKit integration contract

Status: Supabase PostgreSQL room bindings and server-only LiveKit RPCs, authenticated API v2 session provisioning, room-scoped Agent Builder HTTP-tool endpoints, caller consent/confirmation, availability and appointment operations, signed webhook processing, and end-of-call reporting are implemented. The LiveKit Builder configuration and deployment remain pending: no public HTTPS API deployment, Builder secret/tool URLs, or LiveKit webhook URL is configured. The older SQLite/HMAC path is retained only as a local-development compatibility adapter.

## Implemented now

- `POST /webhooks/livekit` accepts only `application/webhook+json`, limits the body to 1 MiB, preserves raw UTF-8 bytes, and verifies the JWT/body hash with the official `livekit-api` SDK.
- The endpoint fails closed with 503 when project credentials are absent and 401 for invalid signatures.
- Production-path room-to-tenant/call bindings, webhook event IDs, call context snapshots, tool audit events and call reports are stored in Supabase PostgreSQL. The SQLite implementation is used only when the Supabase gateway is absent in local development.
- Duplicate event IDs with identical event type and room are acknowledged without applying effects again. Reusing an event ID with a different event type or room is rejected with HTTP 409. Unknown room names are recorded but never assigned to a tenant.
- A verified `room_finished` event closes a mapped in-progress call once and inserts a `call.completed` outbox event in the same transaction. Other verified event types are recorded without changing call state.
- Webhook receipt and HMAC nonce tables are pruned at startup: webhook deduplication records are retained for 90 days and expired replay-protection nonces are removed. Raw payloads are never stored.
- Automated tests cover signed success, duplicate and concurrent duplicate delivery, conflicting event-ID reuse, body tampering, wrong project secret, unknown rooms, content type, missing configuration, global room-name uniqueness, retention cleanup, and a race between backend finalization and a `room_finished` webhook. The race must leave exactly one terminal call outcome and one matching outbox event.

The receiver is not publicly reachable until Client One has a secure HTTPS deployment and the webhook URL is configured in LiveKit Cloud. `POST /api/v2/organizations/{tenant_id}/livekit/session` creates the room binding through the Supabase service-role RPC bridge, loads the tenant's business context, explicitly dispatches the configured `LIVEKIT_AGENT_NAME`, and returns a ten-minute participant token scoped to that room. It requires an authenticated Supabase owner, admin or operator. Dispatch or context failures attempt to mark the persisted call as failed; no token is returned on failure. The route remains closed until the Supabase server-only secret, four LiveKit settings, Builder shared secret, deployed-agent verification and Builder-cloud-configuration verification are all present.

## Verified webhook protocol

LiveKit sends HTTP POST requests with content type `application/webhook+json`. The request body must be preserved as raw UTF-8 text for verification. The `Authorization` header contains a signed JWT whose `sha256` claim is the base64-encoded SHA-256 digest of the exact request body.

Use LiveKit's official Python server SDK `WebhookReceiver` with `TokenVerifier` to validate and decode the event. Do not replace this with a hand-written JWT parser or compare only an unsigned room ID. Keep the API key and secret in server-side environment secrets, never in the browser or repository.

Official implementation reference:
- [LiveKit Webhooks & events](https://docs.livekit.io/intro/basics/rooms-participants-tracks/webhooks-events/)
- [Official Python SDK webhook receiver](https://github.com/livekit/python-sdks/blob/main/livekit-api/livekit/api/webhook.py)
- [Official Python SDK webhook example](https://github.com/livekit/python-sdks/blob/main/examples/webhook.py)

## Event delivery and idempotency

LiveKit retries transient webhook failures, but delivery is not guaranteed. The receiver must therefore:
1. Verify the JWT and raw-body hash before parsing or acting on the event.
2. Persist the LiveKit event ID under a unique constraint before applying effects.
3. Return success for a previously processed event ID only when its event type and room match the stored receipt; reject conflicting reuse with HTTP 409.
4. Commit the event receipt and call-state update atomically.
5. Keep processing fast; enqueue slow downstream work in the existing transactional outbox.
6. Avoid assuming global ordering. Agent job events can arrive out of order; use the event's job-state update timestamp where applicable.

Relevant room and participant events include `room_started`, `room_finished`, `participant_joined`, and `participant_left`. Agent job events are available in LiveKit Cloud, with SDK-version requirements documented by LiveKit.

## Tenant binding

Never trust a tenant ID supplied in an unsigned request body, participant identity, room name, or browser parameter.

Before a room can affect business data, Client One must create a server-side mapping from a generated LiveKit room identifier to exactly one tenant and one call record. Enforce global uniqueness of the LiveKit room identifier. Webhook processing must look up this mapping after signature verification; unknown rooms are acknowledged safely and recorded for investigation, not attached to a tenant by guesswork.

The session provisioning path writes this mapping to `private.livekit_room_bindings` in Supabase before dispatching the agent or allowing a caller to join. LiveKit's explicit dispatch API creates the room when needed. Dispatch metadata includes the generated room name (not a tenant ID) so Agent Builder can inject it into a server-side HTTP-tool header. If dispatch fails, the call is marked failed and a `call.failed` outbox event is created. The participant token is signed on the server and is limited to one room, publish/subscribe access, and a ten-minute lifetime.

## Event-to-domain behavior

- `room_finished`: finalize a mapped in-progress call as `completed` once and atomically enqueue `call.completed`. A room closing does not prove a booking or customer notification occurred.
- `agent_job_pending`: marks the mapped call's agent job as pending; `agent_job_started` marks it running; `agent_job_ended` marks that job attempt as ended. The job ID and `job.state.updated_at` are stored, and older/out-of-order updates are ignored. Only the generic lifecycle state is stored; raw job error text, worker identifiers and agent identifiers are not retained.
- The Calls view displays the latest known agent lifecycle state. This is webhook-driven and will only populate after the relevant agent job webhook events are enabled in LiveKit Cloud and delivered to the configured HTTPS endpoint.
- Agent Builder tool activity records privacy-minimized success and failure outcomes for context, contact, availability, service-request and appointment operations. Error events contain only a coarse outcome (`error`, `conflict`, or `invalid_input`); idempotent request and booking retries use `already_exists`. Audit-write failures log only the tool name and exception class, never raw exception text or caller-supplied personal/business content. Audit persistence is best-effort and must not change the result of the underlying reception operation.
- Other verified room/participant events remain recorded for idempotency but do not change business state. Do not infer caller identity from an arbitrary participant.

## Privacy and retention

Do not store raw webhook bodies indefinitely. Persist the minimum event ID, event type, room mapping, timestamps, verification outcome, and sanitized processing result needed for idempotency and support. Retain webhook receipts for 90 days, then prune them automatically; remove expired HMAC nonces during the same startup cleanup. Never log the Authorization header, API secret, raw phone numbers, transcripts, or complete webhook payloads.

Call summaries are trimmed, limited to 2,000 characters, and reject control characters before persistence. They still need a production retention schedule and role-aware access. Any future transcripts need separate explicit retention rules and stricter access. Audio recording must remain disabled until a separate consent, retention, access-control, and legal review is complete.

## Implementation gates

- [x] Add the official `livekit-api` Python dependency with a bounded version range and CI verification.
- [x] Add a unique LiveKit room mapping and webhook receipt table.
- [x] Implement raw-body signature verification using the official SDK.
- [x] Add idempotent webhook receipt processing and tenant-bound call updates.
- [x] Track LiveKit agent job pending/running/ended state using the provider's state-update timestamp to reject out-of-order events.
- [x] Add authenticated session provisioning, Supabase-backed room-scoped participant tokens, and explicit agent dispatch.
- [x] Add room-scoped Agent Builder HTTP-tool endpoints and a server-injected room-name metadata header contract.
- [x] Add the Supabase service-role RPC bridge for room creation, context, contact consent/confirmation, requests, appointments, audit events, webhooks and end-of-call reports.
- [x] Gate API v2 session dispatch on Supabase secret readiness, Builder secret readiness, and explicit verification flags for deployment and cloud tool configuration.
- [x] Add exact tenant-scoped caller lookup by caller-supplied phone number.
- [x] Add an authenticated, idempotent Agent Builder end-of-call report endpoint that persists summary and structured results onto the room-bound call.
- [x] Add a signed HMAC bridge and Python client for a custom worker, if the Builder path is not used.
- [x] Test valid signature, invalid signature, body tampering, duplicate delivery, unknown room, and cross-tenant room mapping.
- [ ] Configure the `room_name` metadata field, HTTP tools for business context, caller lookup/confirmation, consent-based contact capture, service requests, availability and appointments, and `CLIENT_ONE_AGENT_BUILDER_SECRET` in LiveKit Agent Builder.
- [ ] Configure the Agent Builder end-of-call summary endpoint to `POST /internal/v1/livekit/builder/report` with the same Bearer secret and `X-Client-One-Room: {{metadata.room_name}}` header.
- [ ] Run an end-to-end voice call and verify context retrieval, contact capture/linking, request creation, availability and appointment booking.
- [ ] Configure a LiveKit Cloud webhook URL only after a secure HTTPS deployment exists; subscribe to `room_finished`, `agent_job_pending`, `agent_job_started` and `agent_job_ended` so call completion and agent lifecycle reach the dashboard.

No LiveKit credentials, webhook URLs, or external services are configured by this document.

## Realtime transcript in browser test

The browser voice test registers a handler for LiveKit's `lk.transcription` text stream topic and renders caller and receptionist speech as it arrives when the Builder agent publishes that topic. This uses the current text-stream API rather than the deprecated `TranscriptionReceived` event. If the selected realtime model/Builder configuration does not publish transcription streams, the live transcript area remains empty while audio can still work. The transcript exists only in the browser test session and is not persisted; LiveKit text streams are realtime transport, not long-term storage. Production phone calls are not joined by the dashboard browser, so their durable interface record remains the authenticated end-of-call summary and structured results until a separate server-side transcript pipeline is designed and privacy-reviewed.

## Browser voice test

The authenticated dashboard can request a short-lived participant token from `POST /api/v2/organizations/{tenant_id}/livekit/session` and connect from the browser using the LiveKit JavaScript SDK. The v2 route uses Supabase Auth and Supabase-backed room persistence; it does not silently fall back to SQLite when the Supabase service key is missing. The browser never receives the LiveKit API key or API secret. Starting a test is an explicit user action, requires microphone permission, and may consume LiveKit inference credits. It is a browser voice session, not a telephone call.

The dashboard reads `GET /api/v2/organizations/{tenant_id}/integrations/livekit` to show non-secret readiness flags. `session_dispatch_ready` is true only when the Supabase server key, LiveKit dispatch settings, Builder shared secret, deployment-verification flag and Builder-cloud-configuration-verification flag are all present. `builder_tools_ready_on_api` confirms only the server-side API and secret prerequisites; it does not prove that the deployed Builder agent actually calls the tools. Those remain unverified until a real end-to-end call succeeds.

## Agent tool audit trail

Successful business-context retrievals, contact lookup/confirmation/capture and availability tool calls append a tenant-bound event to the active call. Events contain only an allowlisted tool name, coarse outcome and minimal non-personal metadata. Caller phone numbers, names, email, free-text, raw model output and full slot lists are deliberately excluded. The call detail joins these events to requests and appointments so operators can distinguish an attempted lookup from a committed business action.

## Exact business context snapshot

When the Builder calls `get_business_context`, Client One stores the exact JSON context returned to the agent on the room-bound call record. If the context is refreshed after a business-profile change, the stored snapshot is replaced with the latest delivered version and its timestamp. The availability endpoint reads only the required schedule and timezone from the trusted call context; it does not invoke model-context delivery or overwrite this snapshot. The Calls view exposes this snapshot so an operator can see which company facts, hours, instructions, service catalogue and business status were supplied. Snapshot storage is best-effort: oversize context or a storage failure is logged and does not block a valid context response.

## Client One interface synchronization

- The authenticated Calls API now returns each call's Builder summary and structured `agent_results`.
- The dashboard refreshes its operational datasets every 10 seconds while the browser tab is visible, so requests, appointments, contacts and call reports created by the agent appear without a manual reload.
- The Calls view exposes the generated summary and an expandable structured-results panel. This is an end-of-call report, not a live transcript or audio recording.
- Agent business context includes the company public phone, public address, public email, website, service area, sector, locale, opening hours, live open/closed calculation, receptionist configuration and active service catalogue. These values are tenant-managed profile facts; blank fields are omitted or empty and must never be guessed by the agent. Caller identity is looked up only on demand by exact phone match within the room-bound tenant, then linked only after the caller confirms. When a caller consents to leave callback details, the Builder can create a new contact during the call; new contacts are linked immediately and earlier requests/bookings are backfilled. The full contact directory is never sent to the model.
- Actual realtime transcript streaming, call audio, and live agent status are separate capabilities and are intentionally not enabled by this integration.

