# WhatsApp Cloud API adapter

The module app/whatsapp_provider.py is a narrow Meta Cloud API transport adapter. It accepts a credential object for one tenant on each send; it does not load a shared/global token from environment variables and does not persist credentials.

## Contract

- The caller must obtain WhatsAppTenantCredentials from a future encrypted, tenant-scoped secret resolver. No resolver or credential storage is included yet, so the adapter is not wired to the queue and cannot send production messages.
- Pin the supported Graph API version explicitly when constructing the client. Do not silently use latest.
- Text and approved-template payloads are mapped to the Cloud API message schema.
- The provider response is reduced to a validated message ID. Provider response bodies, access tokens and raw transport exceptions are never returned as error text.
- Explicit HTTP 429/5xx responses are retryable. A timeout, network failure or malformed success response is treated as ambiguous and non-retryable because Meta may have accepted the message. Reconcile delivery status before any manual retry.
- Redirects are disabled so a bearer token cannot be forwarded to another host.
- The database claim RPC remains the authoritative final policy gate. The adapter does not replace the 24-hour window, approved-template, consent, opt-out or tenant-binding checks.

## Not enabled

There is no credential vault, worker process, Meta app, verified business number or live send. Do not instantiate this adapter in the API request path or mark queued messages as sent. Production activation requires encrypted per-tenant secret storage and rotation, a resolver that checks the tenant/phone binding, a worker with lease-safe completion/failure handling, webhook reconciliation and real provider tests.
