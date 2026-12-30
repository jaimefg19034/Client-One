# WhatsApp webhook security primitives

The module `app/whatsapp_security.py` contains independently testable primitives for:
- Meta GET subscription challenge validation with constant-time verify-token comparison.
- `X-Hub-Signature-256` verification over the exact raw request bytes using HMAC-SHA256.
- A 1 MiB default body-size ceiling and fail-closed handling for missing/short secrets or malformed signatures.

The module also normalizes inbound text messages, media references and delivery-status events into bounded typed envelopes. It does not download media, execute message content, trust display names or expose raw payloads. Unknown message types are marked unsupported.

The FastAPI routes expose Meta's GET verification challenge at `GET /webhooks/whatsapp` and signed event reception at `POST /webhooks/whatsapp`. The POST route accepts only `application/json`, enforces the 1 MiB ceiling, verifies the exact raw body, normalizes events and sends them to service-role-only Supabase RPCs. It returns HTTP 200 only after every event in the batch has been persisted; otherwise it returns 503 so Meta can retry. Tenant IDs are never accepted from the webhook. Message bodies, phone numbers, provider IDs, tokens and raw payloads are not logged.

Required server-only configuration: `WHATSAPP_APP_SECRET`, `WHATSAPP_WEBHOOK_VERIFY_TOKEN`, `SUPABASE_SECRET_KEY`, and the WhatsApp storage migration. No real values are configured in this repository. The migration has not been applied, so production ingestion is not yet available.
