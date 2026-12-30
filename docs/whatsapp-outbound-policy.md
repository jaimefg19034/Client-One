# WhatsApp outbound policy gate

## Scope

`app/whatsapp_policy.py` is a pure, fail-closed policy decision helper. It does not call Meta, queue a message, store consent or claim delivery. It is designed to be called by the future authenticated outbound service immediately before enqueue/send, with consent and inbound timestamps loaded from tenant-scoped PostgreSQL records.

## Rules enforced

- Free-form service replies require a known customer inbound message timestamp within a rolling 24-hour window.
- Business-initiated template messages require a syntactically valid template name, an approval flag sourced from the provider configuration, and a recorded opt-in timestamp.
- A later opt-out blocks both modes until a newer opt-in is recorded.
- Missing timestamps, future timestamps, invalid template names, unknown modes and invalid window configuration are rejected.
- All timestamps must be timezone-aware. Callers must normalize stored UTC timestamps before evaluating the rule.

## Important integration boundary

The helper is not yet wired to an HTTP send endpoint or a durable consent ledger. Before enabling outbound messages, add:
1. tenant-scoped consent records with source, timestamp, purpose, evidence reference and opt-out history;
2. a verified phone-number credential store with encryption and rotation;
3. a transactional outbound outbox with idempotency keys and per-tenant limits;
4. a Meta Cloud API adapter with HTTPS, bounded timeouts and safe error mapping;
5. provider status reconciliation and webhook idempotency;
6. human handoff and suppression controls;
7. tests against a Meta test number and current provider policy.

Do not infer marketing consent from a phone number being present in a contact record, and do not treat an inbound message as blanket permission for future promotional messages. The 24-hour service window is a customer-service reply window, not a marketing opt-in.
