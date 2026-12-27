# WhatsApp webhook security primitives

The module `app/whatsapp_security.py` contains independently testable primitives for:
- Meta GET subscription challenge validation with constant-time verify-token comparison.
- `X-Hub-Signature-256` verification over the exact raw request bytes using HMAC-SHA256.
- A 1 MiB default body-size ceiling and fail-closed handling for missing/short secrets or malformed signatures.

The module also normalizes inbound text messages, media references and delivery-status events into bounded typed envelopes. It does not download media, execute message content, trust display names or expose raw payloads. Unknown message types are marked unsupported.

These functions do not expose an HTTP endpoint and do not acknowledge or persist events. The production route must additionally resolve a verified tenant binding, enforce idempotency, persist the event durably, and only then return HTTP 200. This is intentional: signature verification alone is not sufficient to accept a business event.
