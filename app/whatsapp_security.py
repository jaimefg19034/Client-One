"""Meta WhatsApp webhook verification primitives.

These helpers deliberately do not accept, persist, or acknowledge webhook events.
A route must only return 200 after tenant binding, idempotency, and durable storage
have succeeded.
"""
from __future__ import annotations

import hashlib
import hmac
import re


MAX_WHATSAPP_WEBHOOK_BYTES = 1_048_576
_SIGNATURE_RE = re.compile(r"sha256=([a-f0-9]{64})\\Z")


class WhatsAppWebhookError(ValueError):
    """A webhook verification input is invalid; messages contain no provider data."""


def verify_meta_webhook_challenge(
    *,
    mode: str | None,
    supplied_token: str | None,
    expected_token: str,
    challenge: str | None,
) -> str:
    """Validate Meta's GET subscription challenge using constant-time token comparison."""
    if not isinstance(expected_token, str) or len(expected_token.encode("utf-8")) < 32:
        raise WhatsAppWebhookError("webhook verification is not configured")
    if mode != "subscribe" or not isinstance(supplied_token, str) or not isinstance(challenge, str):
        raise WhatsAppWebhookError("invalid webhook verification request")
    if not challenge or len(challenge) > 512 or any(ord(char) < 32 for char in challenge):
        raise WhatsAppWebhookError("invalid webhook challenge")
    if not hmac.compare_digest(supplied_token.encode("utf-8"), expected_token.encode("utf-8")):
        raise WhatsAppWebhookError("invalid webhook verification token")
    return challenge


def verify_meta_webhook_signature(
    raw_body: bytes,
    signature_header: str | None,
    app_secret: str,
    *,
    max_bytes: int = MAX_WHATSAPP_WEBHOOK_BYTES,
) -> bool:
    """Verify X-Hub-Signature-256 against the exact, unmodified request bytes."""
    if not isinstance(raw_body, bytes):
        raise WhatsAppWebhookError("invalid webhook body")
    if not isinstance(max_bytes, int) or max_bytes < 1 or len(raw_body) > max_bytes:
        raise WhatsAppWebhookError("webhook payload exceeds size limit")
    if not isinstance(app_secret, str) or len(app_secret.encode("utf-8")) < 32:
        raise WhatsAppWebhookError("webhook signature verification is not configured")
    if not isinstance(signature_header, str):
        raise WhatsAppWebhookError("missing webhook signature")
    match = _SIGNATURE_RE.fullmatch(signature_header.strip())
    if not match:
        raise WhatsAppWebhookError("invalid webhook signature format")
    expected = hmac.new(
        app_secret.encode("utf-8"), raw_body, hashlib.sha256
    ).hexdigest()
    if not hmac.compare_digest(match.group(1), expected):
        raise WhatsAppWebhookError("invalid webhook signature")
    return True
