# WhatsApp consent ledger — domain rules

## Purpose

`app/whatsapp_consent.py` adds a deterministic consent-history resolver. It does not claim that consent is persisted or that outbound messages can be sent. A future repository implementation must store append-only events and load the complete history for the exact tenant, verified business phone-number binding, recipient and purpose before evaluating a send.

## Event contract

Each consent event requires a unique event ID, tenant ID, verified `phone_number_id`, recipient WhatsApp ID, `opt_in` or `opt_out`, a purpose, source, evidence reference and timezone-aware occurrence timestamp. A phone number in a contact record is not consent evidence.

## Resolution rules

- Scope is exact across tenant, business number, recipient and purpose.
- The latest event controls current state.
- An opt-out wins when opt-in and opt-out timestamps are identical.
- A later explicit opt-in can restore consent after an opt-out.
- No event means no consent.
- Identical duplicate IDs are idempotent; conflicting reuse of an event ID is rejected.
- Future or malformed timestamps and missing evidence are rejected.

This resolver is a domain primitive only. It is not connected to a database table, HTTP endpoint, outbox, Meta API or UI. Do not use it as a substitute for transactional persistence, access control, retention, evidence capture or legal review.
