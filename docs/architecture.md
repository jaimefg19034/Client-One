# Architecture decisions

## Product boundary

Client One is a multi-tenant product. The core is shared; each company has its own business profile, sector, services, opening hours, voice policy and integrations. The first commercial pilot can focus on HVAC/service businesses in Spain without hard-coding that sector into the platform.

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
- organizations and one business profile per organization;
- tenant-scoped contacts and calls;
- service requests with tenant-aware foreign keys;
- guarded request and call state transitions;
- request idempotency keys;
- a transactional automation outbox with retry state.

Every business query requires a `tenant_id`. Composite foreign keys prevent a request from referencing another tenant's contact or call. This is a useful foundation, not a complete security boundary: the API currently does not expose tenant data endpoints.

## Required before exposing customer data

1. Authentication and verified organization membership.
2. Resolve tenant scope from the authenticated identity, never from an arbitrary client-supplied tenant ID.
3. Authorization checks for every read and write.
4. Production database (PostgreSQL) with migrations and tenant isolation tests.
5. Secret management, webhook signatures, rate limits, audit log and backup/restore.
6. Retention and deletion controls for personal data, plus GDPR/LOPDGDD review.
7. End-to-end tests for voice intake, successful persistence, retries and failure messaging.

## n8n decision

Do not make n8n a runtime dependency for core reception. Keep an adapter boundary so customers can use n8n, a native Client One worker, or another provider. Self-hosting n8n may avoid a per-execution subscription, but it still requires compute, updates, monitoring and security operations. Review n8n's current license before embedding it in a commercial multi-tenant hosted product; a customer's separately operated instance and Client One's hosted offering are different licensing scenarios.
