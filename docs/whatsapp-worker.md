# WhatsApp outbound worker

The worker is a separate opt-in process, not part of FastAPI startup. It claims up to 25 jobs through the service-only database RPC, resolves a credential bound to the exact tenant and phone-number ID, sends via the Meta adapter, and completes/fails using the matching lease token.

## Safety behavior

- It cannot claim jobs unless Supabase server credentials and the AES-256-GCM vault key are configured.
- The database claim RPC remains responsible for conversation state, active phone binding, 24-hour service window, template approval, consent and opt-out checks.
- Inbound message timestamps and delivery-receipt timestamps more than five minutes in the future are rejected both by the webhook parser and at the relevant database write boundary. This prevents a forged or malformed provider clock from extending the customer-service window or advancing delivery history.
- Delivery receipts are reconciled safely when Meta events arrive out of order: `read` is highest, `delivered` can supersede an earlier `failed`, and a late `failed` cannot downgrade `delivered`/`read`. A `sent` receipt cannot revive a failed message. Provider error codes are recorded only while the effective state remains `failed`.
- The provider adapter independently checks that the resolved credentials match the claimed tenant and phone.
- A provider timeout, 5xx or malformed success response is ambiguous and non-retryable. Explicit HTTP 429 can be retried under the database backoff.
- If Meta accepts a message but the completion RPC fails, the worker does not send it again. It leaves the lease for the database's ambiguous-expiry handling.
- Logs contain only generic operational messages, not recipient numbers, message bodies, access tokens, ciphertext, exception payloads or provider response bodies. Transient batch-level infrastructure failures are retried after the configured polling delay; process cancellation is allowed to propagate for clean shutdown.

## Explicit activation

The process is disabled unless `CLIENT_ONE_WHATSAPP_WORKER_ENABLED=true`. Required server-only configuration:

- `SUPABASE_URL`
- `SUPABASE_PUBLISHABLE_KEY`
- `SUPABASE_SECRET_KEY`
- `CLIENT_ONE_WHATSAPP_ENCRYPTION_KEY` (base64url 32-byte key)
- `CLIENT_ONE_WHATSAPP_KEY_VERSION`
- `WHATSAPP_GRAPH_API_VERSION` (explicitly pinned)
- `CLIENT_ONE_WHATSAPP_POLL_INTERVAL_SECONDS` (optional; defaults to `2`, accepted range `0.1`–`300`)

No production secret or Meta credential is present in the repository. The worker has not been started and must not be enabled until Meta onboarding, a verified business number, encrypted token provisioning, delivery-status webhook reconciliation and operational monitoring are ready.
Template payloads are validated again by the Meta adapter immediately before the HTTP request. The current supported parameter shape is deliberately limited to text parameters with a non-empty bounded string; unexpected keys, media parameter types, control characters and oversized values are rejected before network I/O.

A successful provider HTTP response is not counted as a completed send until the database completion RPC confirms `status=sent`. If Meta accepts the message but completion cannot be confirmed, the worker leaves the lease untouched; the database later marks the outcome ambiguous instead of risking a duplicate send.
