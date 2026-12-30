# WhatsApp outbound queue

Client One now has a tenant-scoped outbound intent queue in Supabase. It is not a live sender.

## API

`POST /api/v2/organizations/{tenant_id}/whatsapp/conversations/{conversation_id}/messages` accepts an authenticated owner, admin or operator. The body is either:
- `mode: "service"` with `text_body`, or
- `mode: "template"` with an approved template name, language, purpose and bounded template parameters.

Every request requires an idempotency key. A replay of the same intent returns the original queue item; conflicting reuse fails. The API creates an intent only and never calls Meta.

## Database policy

The enqueue RPC derives recipient and phone binding from the stored open conversation and requires an active verified binding. It enforces:
- service text only when the latest inbound customer message is strictly inside the 24-hour service window;
- template mode only for a server-managed template marked approved and an active purpose-specific opt-in;
- latest global opt-out blocks automated sends;
- the same policy is checked again when a worker claims the queue item;
- tenant composite foreign keys, RLS read isolation and service-only writes.

Template metadata is server-managed; the customer-facing API cannot approve or create templates. No UI or Meta sync currently populates approved templates.

## Worker lifecycle

The database exposes service-role-only RPCs to claim up to 25 jobs with a 90-second lease, complete a provider-accepted send, or record a failure. Claims use row locks with `SKIP LOCKED`, increment attempt counters, and re-check conversation, binding, consent, template approval and the service window. Explicit retryable failures use capped exponential backoff; attempts are bounded.

An expired in-flight lease is marked failed with `delivery_unknown_after_lease_expiry`, not retried automatically. This avoids duplicate sends when the provider may have accepted a request before a worker crash. The API also exposes tenant-scoped queue state at `GET /api/v2/organizations/{tenant_id}/whatsapp/outbound`. The provider may have accepted the message before the worker crashed, so automatic retry could send a duplicate. This requires manual reconciliation.

## Not yet live

There is no background worker, Meta Cloud API adapter, per-tenant encrypted credential vault, template synchronization, webhook-to-outbound reconciliation, or real end-to-end send. Do not enable the queue in production or show a message as sent until those pieces and provider tests exist. No credentials or paid services were activated by this work.
