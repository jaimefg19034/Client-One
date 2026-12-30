"""Meta WhatsApp webhook verification primitives.

These helpers deliberately do not accept, persist, or acknowledge webhook events.
A route must only return 200 after tenant binding, idempotency, and durable storage
have succeeded.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import re
import time
from dataclasses import dataclass


MAX_WHATSAPP_WEBHOOK_BYTES = 1_048_576
_SIGNATURE_RE = re.compile(r"sha256=([a-f0-9]{64})\Z")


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
    match = _SIGNATURE_RE.fullmatch(signature_header)
    if not match:
        raise WhatsAppWebhookError("invalid webhook signature format")
    expected = hmac.new(
        app_secret.encode("utf-8"), raw_body, hashlib.sha256
    ).hexdigest()
    if not hmac.compare_digest(match.group(1), expected):
        raise WhatsAppWebhookError("invalid webhook signature")
    return True


@dataclass(frozen=True)
class WhatsAppInboundMessage:
    """Minimal normalized inbound event; message content remains untrusted user input."""

    phone_number_id: str
    provider_message_id: str
    sender_wa_id: str
    timestamp: int
    message_type: str
    text_body: str | None = None
    media_id: str | None = None
    media_mime_type: str | None = None
    media_filename: str | None = None


@dataclass(frozen=True)
class WhatsAppDeliveryStatus:
    """A provider delivery update; acceptance is not equivalent to delivery."""

    phone_number_id: str
    provider_message_id: str
    recipient_wa_id: str
    timestamp: int
    status: str
    error_code: int | None = None


def _provider_id(value: object, *, field: str, max_length: int = 128) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9._:-]{1," + str(max_length - 2) + r"}={0,2}", value):
        raise WhatsAppWebhookError("invalid provider event identifier")
    return value


def _timestamp(value: object) -> int:
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{1,12}", value):
        raise WhatsAppWebhookError("invalid provider event timestamp")
    parsed = int(value)
    if parsed <= 0:
        raise WhatsAppWebhookError("invalid provider event timestamp")
    # Future inbound timestamps would incorrectly extend the 24-hour service window.
    if parsed > int(time.time()) + 300:
        raise WhatsAppWebhookError("future provider event timestamp")
    return parsed


def parse_meta_whatsapp_payload(
    raw_body: bytes,
) -> tuple[tuple[WhatsAppInboundMessage, ...], tuple[WhatsAppDeliveryStatus, ...]]:
    """Parse only supported, bounded WhatsApp message/status fields; never return raw payloads.

    Call this only after verify_meta_webhook_signature succeeds. The caller must
    resolve phone_number_id to a verified tenant binding and persist each event
    idempotently before acknowledging the webhook.
    """
    if not isinstance(raw_body, bytes) or len(raw_body) > MAX_WHATSAPP_WEBHOOK_BYTES:
        raise WhatsAppWebhookError("webhook payload exceeds size limit")
    try:
        payload = json.loads(raw_body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError) as exc:
        raise WhatsAppWebhookError("invalid webhook JSON") from exc
    if not isinstance(payload, dict) or payload.get("object") != "whatsapp_business_account":
        raise WhatsAppWebhookError("unsupported webhook object")
    entries = payload.get("entry")
    if not isinstance(entries, list) or len(entries) > 100:
        raise WhatsAppWebhookError("invalid webhook entries")

    inbound: list[WhatsAppInboundMessage] = []
    statuses: list[WhatsAppDeliveryStatus] = []
    for entry in entries:
        if not isinstance(entry, dict):
            raise WhatsAppWebhookError("invalid webhook entry")
        changes = entry.get("changes", [])
        if not isinstance(changes, list) or len(changes) > 100:
            raise WhatsAppWebhookError("invalid webhook changes")
        for change in changes:
            if not isinstance(change, dict):
                raise WhatsAppWebhookError("invalid webhook change")
            if change.get("field") != "messages":
                continue
            value = change.get("value")
            if not isinstance(value, dict):
                raise WhatsAppWebhookError("invalid WhatsApp event value")
            metadata = value.get("metadata")
            if not isinstance(metadata, dict):
                raise WhatsAppWebhookError("missing WhatsApp phone metadata")
            phone_number_id = metadata.get("phone_number_id")
            if not isinstance(phone_number_id, str) or not re.fullmatch(r"[0-9]{1,32}", phone_number_id):
                raise WhatsAppWebhookError("invalid WhatsApp phone binding identifier")

            messages = value.get("messages", [])
            if not isinstance(messages, list) or len(messages) > 100:
                raise WhatsAppWebhookError("invalid WhatsApp messages")
            for message in messages:
                if not isinstance(message, dict):
                    raise WhatsAppWebhookError("invalid WhatsApp message")
                message_id = _provider_id(message.get("id"), field="message id", max_length=256)
                sender = message.get("from")
                if not isinstance(sender, str) or not re.fullmatch(r"[0-9]{6,20}", sender):
                    raise WhatsAppWebhookError("invalid WhatsApp sender identifier")
                timestamp = _timestamp(message.get("timestamp"))
                message_type = message.get("type")
                if not isinstance(message_type, str) or message_type not in {
                    "text", "image", "document", "audio", "video", "sticker",
                    "interactive", "button", "location", "contacts", "reaction",
                }:
                    message_type = "unsupported"

                text_body: str | None = None
                media_id: str | None = None
                media_mime_type: str | None = None
                media_filename: str | None = None
                if message_type == "text":
                    text_data = message.get("text")
                    body = text_data.get("body") if isinstance(text_data, dict) else None
                    if not isinstance(body, str) or len(body) > 4096:
                        raise WhatsAppWebhookError("invalid WhatsApp text message")
                    text_body = body
                elif message_type in {"image", "document", "audio", "video", "sticker"}:
                    media_data = message.get(message_type)
                    if not isinstance(media_data, dict):
                        raise WhatsAppWebhookError("invalid WhatsApp media message")
                    media_id = _provider_id(media_data.get("id"), field="media id", max_length=256)
                    mime = media_data.get("mime_type")
                    if mime is not None:
                        if not isinstance(mime, str) or len(mime) > 120 or "/" not in mime or any(ord(ch) < 32 for ch in mime):
                            raise WhatsAppWebhookError("invalid WhatsApp media type")
                        media_mime_type = mime
                    filename = media_data.get("filename")
                    if filename is not None:
                        if not isinstance(filename, str) or len(filename) > 255 or any(ord(ch) < 32 for ch in filename):
                            raise WhatsAppWebhookError("invalid WhatsApp media filename")
                        media_filename = filename

                inbound.append(WhatsAppInboundMessage(
                    phone_number_id=phone_number_id,
                    provider_message_id=message_id,
                    sender_wa_id=sender,
                    timestamp=timestamp,
                    message_type=message_type,
                    text_body=text_body,
                    media_id=media_id,
                    media_mime_type=media_mime_type,
                    media_filename=media_filename,
                ))

            provider_statuses = value.get("statuses", [])
            if not isinstance(provider_statuses, list) or len(provider_statuses) > 100:
                raise WhatsAppWebhookError("invalid WhatsApp statuses")
            for item in provider_statuses:
                if not isinstance(item, dict):
                    raise WhatsAppWebhookError("invalid WhatsApp delivery status")
                status_value = item.get("status")
                if not isinstance(status_value, str) or status_value not in {"sent", "delivered", "read", "failed"}:
                    raise WhatsAppWebhookError("invalid WhatsApp delivery status")
                recipient = item.get("recipient_id")
                if not isinstance(recipient, str) or not re.fullmatch(r"[0-9]{6,20}", recipient):
                    raise WhatsAppWebhookError("invalid WhatsApp recipient identifier")
                error_code = None
                errors = item.get("errors", [])
                if not isinstance(errors, list) or len(errors) > 10:
                    raise WhatsAppWebhookError("invalid WhatsApp delivery errors")
                if errors:
                    first_error = errors[0]
                    if not isinstance(first_error, dict):
                        raise WhatsAppWebhookError("invalid WhatsApp delivery error")
                    code = first_error.get("code")
                    if code is not None:
                        if not isinstance(code, int) or isinstance(code, bool) or code < 0:
                            raise WhatsAppWebhookError("invalid WhatsApp delivery error code")
                        error_code = code
                statuses.append(WhatsAppDeliveryStatus(
                    phone_number_id=phone_number_id,
                    provider_message_id=_provider_id(item.get("id"), field="message id", max_length=256),
                    recipient_wa_id=recipient,
                    timestamp=_timestamp(item.get("timestamp")),
                    status=status_value,
                    error_code=error_code,
                ))

    return tuple(inbound), tuple(statuses)
