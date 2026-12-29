"""Fail-closed WhatsApp outbound policy checks.

This module decides whether a message may be submitted to Meta. It does not
send messages, store consent, or replace provider-side policy enforcement.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timedelta


_TEMPLATE_NAME = re.compile(r"[a-z0-9_]{1,128}\Z")


@dataclass(frozen=True)
class WhatsAppSendDecision:
    allowed: bool
    reason: str


def _aware(value: datetime | None, field: str) -> datetime | None:
    if value is None:
        return None
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field} must be a timezone-aware datetime")
    return value


def evaluate_whatsapp_send_policy(
    *,
    mode: str,
    now: datetime,
    last_inbound_at: datetime | None = None,
    opted_in_at: datetime | None = None,
    opted_out_at: datetime | None = None,
    template_name: str | None = None,
    template_approved: bool = False,
    service_window: timedelta = timedelta(hours=24),
) -> WhatsAppSendDecision:
    """Evaluate a free-form service reply or an approved business template.

    A customer message opens a rolling service window. Business-initiated
    templates require recorded opt-in and approval. A later opt-out always
    blocks automated sending. Missing or malformed evidence fails closed.
    """
    now = _aware(now, "now")
    last_inbound_at = _aware(last_inbound_at, "last_inbound_at")
    opted_in_at = _aware(opted_in_at, "opted_in_at")
    opted_out_at = _aware(opted_out_at, "opted_out_at")
    if service_window <= timedelta(0) or service_window > timedelta(hours=24):
        raise ValueError("service_window must be greater than zero and at most 24 hours")

    if opted_out_at is not None and (opted_in_at is None or opted_out_at >= opted_in_at):
        return WhatsAppSendDecision(False, "recipient_opted_out")

    if mode == "service":
        if last_inbound_at is None:
            return WhatsAppSendDecision(False, "missing_customer_message")
        age = now - last_inbound_at
        if age < timedelta(0):
            return WhatsAppSendDecision(False, "customer_message_timestamp_in_future")
        if age >= service_window:
            return WhatsAppSendDecision(False, "service_window_expired")
        return WhatsAppSendDecision(True, "inside_customer_service_window")

    if mode == "template":
        if not isinstance(template_name, str) or not _TEMPLATE_NAME.fullmatch(template_name):
            return WhatsAppSendDecision(False, "invalid_template_name")
        if not template_approved:
            return WhatsAppSendDecision(False, "template_not_approved")
        if opted_in_at is None:
            return WhatsAppSendDecision(False, "missing_recorded_opt_in")
        if opted_in_at > now:
            return WhatsAppSendDecision(False, "opt_in_timestamp_in_future")
        return WhatsAppSendDecision(True, "approved_template_with_active_opt_in")

    return WhatsAppSendDecision(False, "unsupported_send_mode")
