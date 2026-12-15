# API surface (development)

The API is an early development surface, not a production-ready public service. Run it locally with `uvicorn app.main:app --reload` and inspect the generated OpenAPI document at `/docs`.

## Public system routes

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/health` | Liveness |
| GET | `/health/ready` | Database readiness |
| GET | `/api/v1` | API metadata |

## Private routes

All private routes require an active session:

`Authorization: Bearer <access_token>`

The token is resolved against a server-side SHA-256 hash. Expired and revoked sessions are rejected. Tenant IDs in URLs are selectors only; access is granted only after the backend finds a membership for the authenticated user.

| Method | Path | Access |
| --- | --- | --- |
| GET | `/api/v1/me` | Any authenticated user |
| GET | `/api/v1/organizations/{tenant_id}/profile` | Tenant members |
| PATCH | `/api/v1/organizations/{tenant_id}/profile` | Owner/admin |
| GET | `/api/v1/organizations/{tenant_id}/requests` | Tenant members |
| POST | `/api/v1/organizations/{tenant_id}/requests` | Owner/admin/operator |
| PATCH | `/api/v1/organizations/{tenant_id}/requests/{request_id}/status` | Owner/admin/operator |

A tenant that the user does not belong to returns the same 404 response as an unknown tenant. A viewer cannot modify company configuration or create operational requests.

## Profile updates

Only these fields are accepted: `sector`, `language`, `timezone`, `tone`, `public_phone`, `opening_hours`, and `services`. Unknown properties are rejected. Required profile values cannot be cleared with null; `public_phone` can.

## Service requests

The create payload accepts category, description, urgency, optional contact/call IDs and preferred contact time. The backend scopes the operation to the selected tenant and relies on composite foreign keys to reject references owned by another tenant.

An optional `Idempotency-Key` header makes retries safe within one tenant. Reusing the same key with the same request returns the existing request; reusing it with different request data returns 409. The request and its automation outbox event are committed together.

Status changes use the existing state machine; illegal transitions return 409 and requests outside the tenant return 404. Viewers cannot change request state.

List filters support the request statuses `new`, `in_progress`, `waiting`, `resolved`, and `cancelled`; page size is limited to 100.

## Not yet implemented

- Public signup/login, email verification, password recovery and abuse/rate controls.
- Browser session cookie and CSRF strategy.
- Call history API, contact management API and request status mutation endpoint.
- PostgreSQL, versioned migrations, audit log and production deployment.
- LiveKit tool connection, telephony, calendar/CRM integrations and a web dashboard.

Do not expose this API to the public Internet until the production gates in [architecture.md](architecture.md) are completed and independently reviewed.
