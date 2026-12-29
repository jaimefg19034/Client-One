"""Durable-consent domain primitives for WhatsApp outbound messaging.

This module is deliberately storage/provider agnostic. The caller must load the
complete consent history for one verified tenant + business number + recipient.
Missing, malformed, conflicting or future evidence fails closed.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Iterable, Literal


ConsentAction = Literal["opt_in", "opt_out"]


@dataclass(frozen=True)
class WhatsAppConsentEvent:
    event_id: str
    tenant_id: str
    phone_number_id: str
    recipient_wa_id: str
    action: ConsentAction
    purpose: str
    source: str
    evidence_ref: str
    occurred_at: datetime


@dataclass(frozen=True)
class WhatsAppConsentState:
    opted_in: bool
    effective_at: datetime | None
    event_id: str | None
    reason: str


def _validate_event(event: WhatsAppConsentEvent) -> None:
    for field_name in ("event_id", "tenant_id", "phone_number_id",
                       "recipient_wa_id", "purpose", "source", "evidence_ref"):
        value = getattr(event, field_name)
        if not isinstance(value, str) or not value.strip() or len(value) > 512:
            raise ValueError(f"{field_name} must be a non-empty bounded string")
    if event.action not in ("opt_in", "opt_out"):
        raise ValueError("unsupported consent action")
    if not isinstance(event.occurred_at, datetime) or event.occurred_at.tzinfo is None or event.occurred_at.utcoffset() is None:
        raise ValueError("occurred_at must be timezone-aware")


def resolve_whatsapp_consent_state(
    events: Iterable[WhatsAppConsentEvent],
    *,
    tenant_id: str,
    phone_number_id: str,
    recipient_wa_id: str,
    purpose: str,
    now: datetime,
) -> WhatsAppConsentState:
    """Resolve the latest evidenced decision for one exact WhatsApp identity.

    Duplicate event IDs with identical payloads are idempotent. Reuse of an ID
    with different content is treated as corruption. Opt-out wins timestamp ties.
    Events for other tenants/numbers/recipients/purposes are never considered.
    """
    if not isinstance(now, datetime) or now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("now must be timezone-aware")
    scope = (tenant_id, phone_number_id, recipient_wa_id, purpose)
    if any(not isinstance(value, str) or not value.strip() for value in scope):
        raise ValueError("consent scope values must be non-empty")

    seen: dict[str, WhatsAppConsentEvent] = {}
    relevant: list[WhatsAppConsentEvent] = []
    for event in events:
        _validate_event(event)
        previous = seen.get(event.event_id)
        if previous is not None:
            if previous != event:
                raise ValueError("conflicting duplicate consent event ID")
            continue
        seen[event.event_id] = event
        event_scope = (event.tenant_id, event.phone_number_id,
                       event.recipient_wa_id, event.purpose)
        if event_scope != scope:
            continue
        if event.occurred_at > now:
            raise ValueError("future consent event timestamp")
        relevant.append(event)

    if not relevant:
        return WhatsAppConsentState(False, None, None, "no_recorded_consent")

    # Opt-out wins a same-instant tie, preventing ambiguous evidence from
    # accidentally authorizing a send.
    latest = max(relevant, key=lambda item: (
        item.occurred_at, item.action == "opt_out", item.event_id
    ))
    if latest.action == "opt_out":
        return WhatsAppConsentState(False, latest.occurred_at, latest.event_id,
                                    "latest_event_is_opt_out")
    return WhatsAppConsentState(True, latest.occurred_at, latest.event_id,
                                "latest_event_is_opt_in")
