# Architecture decisions

## Product boundary

Client One is a multi-tenant product. The core is shared; each company has its own business profile, sector, services, opening hours, receptionist identity and dialogue context, voice policy and integrations. The first commercial pilot can focus on HVAC/service businesses in Spain without hard-coding that sector into the platform.

## Source of truth

- **LiveKit** transports the voice session and runs the voice agent.
- **The Client One backend** is the source of truth for tenants, contacts, calls, requests, permissions and business state.
- **The automation outbox** records events in the same transaction as the business operation.
- **n8n (optional adapter)** may consume outbox events and orchestrate external services such as email, calendars and CRMs.
- **The dashboard** reads and changes state through authenticated backend APIs only.

The model may interpret what a caller means and propose a tool action. It must not be trusted as proof that an action succeeded. The backend validates inputs, authorization, tenant scope and state transitions; only then may the agent report success.

## Why an outbox instead of direct n8n calls

Calling n8n synchronously from a voice turn would make response time and successful request creation depend on a third-party workflow being available. Instead, a business transaction writes an event to `automation_events` atomically. A separate worker can claim pending events, deliver them, retry temporary failures and mark permanent failures.

Events should contain references and the minimum fields needed for the workflow, not call transcripts, full contact records or other unnecessary personal data. Delivery must be authenticated, tenant-scoped, idempotent and observable. The receiving workflow must also be idempotent because retries can cause redelivery.

## Current local persistence milestone

SQLite is used only to keep local development free and simple. The current store provides:
- organizations and one business profile per organization, including tenant-specific receptionist name, greeting, special business instructions and after-hours message;
- tenant-scoped contacts, calls and appointments;
- service requests and appointments with tenant-aware foreign keys;
- appointment booking with serialized overlap checks, idempotency and transactional events;
- guarded request and call state transitions;
- request idempotency keys;
- a transactional automation outbox with retry state.

Every business query requires a `tenant_id`. Composite foreign keys prevent a request from referencing another tenant's contact or call. The API now exposes a small authenticated profile surface: `GET /api/v1/me`, plus tenant-scoped profile read/update routes. The requested tenant ID is never accepted as proof of access; the server resolves the authenticated user from a hashed session token and checks their membership in that tenant. Owners/admins may update the profile; other roles are read-only. Unknown profile fields are rejected.

## LiveKit bridge and agent capability boundary

The backend now includes a signed webhook receiver at `POST /webhooks/livekit`. It uses the official `livekit-api` SDK to validate the JWT and SHA-256 hash against the exact raw request body, rejects oversized payloads, and fails closed when project credentials are absent. A globally unique `livekit_room_bindings` table maps each room to one tenant and call. Webhook event IDs are persisted for idempotency; concurrent retries are serialized. A verified `room_finished` event can finalize only the call mapped to that room. Unknown room names are recorded but never assigned to a tenant.

The backend also includes `AgentOperations`, a narrow service object bound to a trusted server-side room name. It resolves company context through the room mapping and can create service requests without accepting tenant or call IDs from the model. Requests and outbox events are committed atomically, tool retries are idempotent, finished calls reject new actions, and a per-call request cap contains accidental tool loops.

These are backend capabilities, not a completed voice integration. The Alex agent does not yet register these methods as LiveKit function tools. Client One does not yet create rooms, dispatch Alex, mint caller tokens, receive phone calls, or configure a public webhook URL. Those steps require a secure deployment and a verified end-to-end test.

## Authentication foundation and production gate

The current code now includes an account/owner registration service, scrypt password hashes, opaque random bearer sessions stored only as SHA-256 hashes, 12-hour expiry, server-side session revocation, and an authenticated password-change endpoint that rotates all sessions atomically. Registration creates the company, owner membership and first session in one database transaction. The API supports explicit logout and prunes sessions expired or revoked for more than 30 days at startup, while preserving active sessions.

These are service-layer foundations plus a private password-change operation. There are deliberately no public signup/login routes yet. The first private profile routes now use the session service and check tenant membership/role on every request. Before exposing public signup/login, add email verification, rate limiting and abuse controls, secure cookie/CSRF strategy for browser sessions, session rotation and recovery flows, and audit events. Extend the same authorization pattern to every new endpoint.

The API response middleware also applies `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, a strict referrer policy, a conservative permissions policy and `Cross-Origin-Opener-Policy`. Private API, internal agent and webhook responses are explicitly non-cacheable. These are defence-in-depth controls, not a substitute for HTTPS, deployment-level security headers, authorization or rate limiting.

Before exposing customer data:
1. Continue resolving tenant scope from the authenticated identity and selected membership, never from an arbitrary client-supplied tenant ID.
2. Enforce and test role-based authorization for every read and write; the initial profile endpoints are only the first implementation.
3. Move production data to PostgreSQL with versioned migrations and tenant isolation tests.
4. Configure secrets, webhook signatures, rate limits, audit logs, backups and restore drills.
5. Add retention and deletion controls for personal data, plus GDPR/LOPDGDD review.
6. Run end-to-end tests for voice intake, persistence, retries and failure messaging.

## Account verification and recovery tokens

The local auth service now supports the security primitives needed before public account creation is enabled:

- Email verification tokens and password-reset tokens are random, high-entropy values returned only to the caller that must hand them to a trusted delivery adapter. The database stores SHA-256 token hashes, never raw tokens.
- Tokens are purpose-scoped, expire, are single-use, and a newly issued token invalidates an older unused token for the same user and purpose.
- Password reset changes the scrypt password hash in the same transaction that consumes the token and revokes every active session for that account.
- Unknown email addresses produce no reset token. A future public endpoint must still return the same generic response and use rate limits/abuse controls so it does not become an account-enumeration oracle.
- Expired and consumed records are pruned by the API startup cleanup.
- A local SQLite fixed-window limiter hashes bucket identifiers and updates counters atomically. It is a development primitive only; production needs a shared atomic limiter and edge-level throttling.

These methods are service-layer primitives only. There is no email provider, no public verification/reset endpoint and no outbound email delivery configured. Do not expose them until a trusted mail adapter, rate limiting, generic responses, origin-safe links, monitoring and abuse controls exist. Raw tokens must never appear in application logs, analytics, error reports or support tooling.

## n8n decision

Do not make n8n a runtime dependency for core reception. The signed webhook adapter is optional: it can target a trusted, customer-managed n8n instance or another automation endpoint. Client One must continue to work if that endpoint is down.

The licensing distinction matters for this SaaS:
- Under n8n's Sustainable Use License, the official FAQ says an organization may build and run workflows for clients on its own instance when clients only receive outputs and cannot access or change workflow logic.
- If customers build or configure their own automations through n8n's editor, Client One's own interface, API, MCP or an AI agent, n8n says a commercial/Enterprise license is required.
- Hosting n8n as a service or white-labelling it also requires a commercial license.
- n8n says installing and managing it on a client's own server is permitted under the FAQ's stated conditions; the client chooses the applicable license.

Therefore, the safest zero-license-cost route is not to bundle a shared n8n instance into Client One or expose workflow-building features powered by it. We can support a customer's own n8n instance as an optional integration, or operate our own internal workflows after reviewing the license. If Client One later wants a hosted, customer-configurable automation builder, budget for a commercial agreement or build those native automation features ourselves. Self-hosting still has infrastructure, monitoring, security and maintenance costs.


## Outbound account email adapter

The API now has an isolated SMTP adapter in `app/email_delivery.py` for verification and password-reset links. It is deliberately inactive unless all required `CLIENT_ONE_SMTP_*`, `CLIENT_ONE_EMAIL_FROM` and `CLIENT_ONE_APP_URL` settings are supplied. It requires STARTTLS or implicit TLS, validates the application origin (HTTPS except localhost), limits SMTP timeouts, escapes HTML, and never logs or returns provider response bodies or one-time tokens. The adapter is synchronous and must be called from async request handlers through `asyncio.to_thread` so SMTP latency cannot block the event loop.

This does not activate email delivery or expose public auth routes. No SMTP account or provider has been configured, and no messages are sent during development or tests. A future route must create a token, enqueue or send the message without returning the raw token to the browser, return generic responses for unknown email addresses, apply shared production rate limits, and handle delivery failure without leaving an account in a misleading partially activated state. For production, prefer a durable email outbox over sending SMTP inline; retries must be idempotent and token links must be redacted from logs and analytics.


## Supabase v2 cutover status

The dashboard now uses Supabase-backed `/api/v2/*` routes for company profile, contacts, calls (safe read fields), service requests, service catalog and appointments. Supabase Auth verifies bearer sessions; tenant membership is checked from PostgreSQL and RLS remains active because the user's JWT is forwarded to PostgREST. The Next.js `/auth/` flow handles sign-in, opt-in signup, recovery and initial tenant provisioning. Signup is disabled by default until the production Auth redirect allow-list and SMTP delivery are configured.

PostgreSQL now owns request state transitions and appointment allocation. Request creation/status changes and appointment creation/rescheduling/cancellation use transactional RPCs and write to the private Supabase outbox. Appointment allocation uses advisory locks, least-loaded eligible active technicians, service buffers, and GiST exclusion constraints. Direct authenticated table writes to requests and appointments are revoked; only role-checked RPCs can mutate them. A trigger protects the last owner membership.

This is not yet a full production cutover. The legacy `/api/v1/*` routes, LiveKit room bindings/webhooks/session dispatch, and current automation worker still use SQLite. The Supabase outbox is written but not yet consumed by a PostgreSQL-aware worker. Rate limits are currently backed by the local SQLite store. Tokens are still held in sessionStorage; production should move to HttpOnly cookies and CSRF protection. No public backend deployment, production SMTP, telephone number, or LiveKit deployment has been activated.
