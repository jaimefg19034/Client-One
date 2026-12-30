# WhatsApp consent ledger

The Client One Supabase migration creates an append-only, tenant-scoped consent evidence ledger. Each event stores the verified phone-number binding, recipient WhatsApp ID, purpose (`utility` or `marketing`), decision (`opt_in` or `opt_out`), source, evidence reference, idempotency key and event timestamp. It intentionally does not store message bodies or infer consent from a contact phone number.

## Security and integrity

- Tenant identity is resolved only from an active server-managed WhatsApp phone-number binding.
- Only the server's Supabase `service_role` can append through `client_one_whatsapp_record_consent`.
- Authenticated tenant members receive read-only access filtered by the organization-membership RLS helper. Anonymous users have no access.
- Application roles cannot update or delete evidence; an immutable update trigger and narrow service-role grants enforce this.
- Tenant deletion can still cascade through its owned records; no direct delete grant is exposed to application roles.
- Idempotency keys are unique within a tenant. Replaying an identical event returns the original event; conflicting reuse fails.
- Event timestamps more than five minutes in the future or older than ten years are rejected.

## Effective consent

The ledger is an event history, not a mutable boolean. The `public.whatsapp_effective_consents` view exposes the latest event per tenant, business number, recipient and purpose using `security_invoker=true`, so underlying RLS remains in force. The effective decision for a tenant, phone binding, recipient and purpose is the newest event ordered by `occurred_at`, then `recorded_at`. An opt-out remains effective until a later explicit opt-in. Service-window eligibility is separate and must never be treated as marketing consent.

## Current integration boundary

The migrations are applied and RLS/grant/function permissions plus the security-invoker view were verified against the live Client-One database. The Python policy helper and ledger are not yet wired into an authenticated outbound-message endpoint or Meta Cloud API worker. No WhatsApp messages can be sent by this change. Before enabling sends, the backend must load effective consent and inbound timestamps for the exact tenant/recipient, evaluate policy immediately before enqueue, and persist outbound intent transactionally with idempotency and suppression checks.
