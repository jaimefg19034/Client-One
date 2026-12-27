# WhatsApp Business channel — implementation contract

## Product decision

Client One has exactly two planned plans:

- **Mensajes — 149 €/month:** WhatsApp Business reception, company profile, contacts, message history and service requests.
- **Omnicanal — 299 €/month:** everything in Mensajes plus an incoming phone receptionist connected to the same company context, contacts, requests, scheduling and automation layer.

These are provisional software subscription prices, not active checkout offers. Meta messaging charges, phone/SIP minutes, model usage and other provider consumption are not included and must be measured and disclosed separately.

## Required architecture

WhatsApp is a channel adapter, not a separate assistant or customer database.

`WhatsApp Cloud API → verified webhook → normalized channel event → tenant-aware conversation service → shared Client One tools → shared contacts / requests / appointments / automation outbox`

The voice agent must use the same domain services and authorization rules. A message may request an action, but the backend validates it and only a persisted successful operation may be described as confirmed.

## Inbound webhook requirements

1. Meta GET verification uses a server-side verify token, constant-time comparison, and exact `hub.mode`, `hub.verify_token`, `hub.challenge` handling.
2. POST verification checks `X-Hub-Signature-256` against the exact raw body with HMAC-SHA256 and the Meta app secret. Missing or invalid signatures fail closed.
3. Enforce a strict body-size limit and JSON content-type.
4. Resolve the tenant only from a server-managed, verified `phone_number_id` binding. Never trust a tenant ID in message text or webhook payload metadata.
5. Deduplicate provider message IDs with a database uniqueness constraint. Delivery-status webhooks are also idempotent.
6. Acknowledge only after the event has been durably accepted. Retries must not create duplicate contacts, requests, appointments or replies.
7. Do not log message bodies, access tokens, phone numbers, app secrets or raw webhook payloads.

## Shared conversation contract

Normalize provider events to a narrow internal envelope:

- provider and channel;
- provider event/message ID;
- verified tenant binding;
- sender phone in E.164 format;
- message type (text, image, document, interactive, status);
- minimal content reference and provider media ID;
- provider timestamp;
- consent/opt-in evidence reference where applicable.

Keep raw provider payloads out of general logs and analytics. Media must be downloaded only after authorization, scanned/validated, size-limited, and stored with private access and retention rules. Do not treat image/document content as trusted instructions.

## Cross-channel customer continuity

Phone numbers are normalized to E.164. A verified matching number may suggest or locate an existing contact within the same tenant. It must not merge records across tenants or use display names as identity proof. If identity is ambiguous, ask for confirmation or create an unlinked conversation until a human resolves it.

Conversation history is shared by tenant and contact, with channel labels and provider message IDs. The agent sees only the minimum context required for the current task.

## Outbound messaging and policy

- Respect opt-in, opt-out and suppression state.
- Enforce Meta's current customer-service window and approved-template requirements at send time.
- Use approved templates for business-initiated messages where required.
- Record accepted, sent, delivered, read and failed states without treating an API acceptance as delivery.
- Make retries idempotent and avoid sending duplicate confirmations.
- Provide human handoff and a clear way to stop automated messaging.
- Apply per-tenant rate limits, usage quotas and cost alerts.

## Tenant configuration and secrets

Each tenant needs a verified WhatsApp Business phone-number binding, channel status, locale, operating rules, allowed templates and opt-in policy. Provider credentials must be encrypted at rest and never exposed to the browser or returned by configuration APIs. Secret rotation and revocation must be supported. A shared Meta app may serve multiple customers only after the correct Meta business onboarding/embedded-signup and permission model is implemented.

## Rollout gates

WhatsApp must remain unavailable in production until all of these are complete:

- Meta business/app setup and applicable review/permissions;
- phone-number onboarding and tenant binding;
- secret storage and rotation;
- signed webhook verification and replay/idempotency controls;
- persistent inbound/outbound message model;
- shared conversation orchestration and safe domain-tool access;
- template/window/opt-in enforcement;
- media privacy and retention;
- usage metering, per-tenant limits and cost visibility;
- end-to-end tests with a real test business number;
- clear UI state distinguishing disconnected, pending verification, connected, degraded and disabled.

## Security implementation progress

The repository now includes independently testable Meta webhook verification primitives in `app/whatsapp_security.py`: GET challenge validation with constant-time token comparison, HMAC-SHA256 validation over the exact raw body, and a 1 MiB default size limit. The same module also parses bounded inbound text/media references and delivery-status events into minimal typed envelopes; unknown message types are marked unsupported, and raw payloads are not returned. Their unit tests are in `tests/test_whatsapp_security.py`. They are not yet wired to an HTTP endpoint and do not accept or acknowledge webhook events. A production route must also resolve a verified tenant binding, deduplicate provider events, persist them durably, and only then return HTTP 200. See `docs/whatsapp-webhook-security.md`.

## Implementation status — conversation storage and read API

The SQLite development adapter now includes tenant-scoped phone-number bindings, conversations, inbound message records, delivery-event idempotency records, inbox queries and message-history queries. Inbound messages are deduplicated by provider message ID inside the tenant; media is stored as a provider reference only, never downloaded automatically. Contact matching is exact phone-digit matching within one tenant and never trusts a WhatsApp profile display name. Database triggers reject a conversation or event whose phone-number binding belongs to another tenant.

The Supabase migration `20261227213000_whatsapp_conversation_storage.sql` adds the corresponding PostgreSQL tables, composite tenant foreign keys, membership-only read policies and service-role-only writes. It has been committed but **has not been applied** to the Supabase project. The authenticated read API is implemented at `GET /api/v2/organizations/{tenant_id}/whatsapp/conversations` and `GET /api/v2/organizations/{tenant_id}/whatsapp/conversations/{conversation_id}/messages`. It is not usable until the migration is applied.

The signed GET/POST webhook routes and service-role-only atomic PostgreSQL RPCs are now implemented in code. The Supabase migration is committed but not applied, and no Meta app, verified business number or server secrets are configured; therefore production ingestion is not yet available. The outbound send pipeline, opt-in and 24-hour/template enforcement, media download/virus scanning, human handoff and end-to-end Meta tests remain unimplemented. Do not mark the channel connected.


## Current repository status

This document defines the integration contract and product boundary. It does **not** mean a Meta account, WhatsApp number, webhook, token, outbound messaging or live AI conversation has been configured. No credentials or paid services have been activated. Build the channel in gated increments and do not display a connected status until the provider handshake and end-to-end tests pass.
