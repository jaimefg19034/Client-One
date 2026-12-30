import hashlib
import hmac

import pytest

from app.whatsapp_security import (
    MAX_WHATSAPP_WEBHOOK_BYTES,
    WhatsAppWebhookError,
    verify_meta_webhook_challenge,
    verify_meta_webhook_signature,
)


APP_SECRET = "meta-app-secret-" + "x" * 40
VERIFY_TOKEN = "client-one-meta-verify-" + "y" * 32


def test_valid_meta_signature_uses_exact_raw_body():
    body = b'{"object":"whatsapp_business_account","entry":[]}'
    signature = hmac.new(APP_SECRET.encode(), body, hashlib.sha256).hexdigest()

    assert verify_meta_webhook_signature(body, "sha256=" + signature, APP_SECRET)


@pytest.mark.parametrize(
    ("body", "header"),
    [
        (b'{"entry":[]}', None),
        (b'{"entry":[]}', "sha256=not-a-digest"),
        (b'{"entry":[]}', "sha256=" + "0" * 64),
        (b'{"entry":[]}', "SHA256=" + "0" * 64),
        (b'{"entry":[]}', "sha256=" + "a" * 64 + " "),
    ],
)
def test_invalid_meta_signatures_are_rejected(body, header):
    with pytest.raises(WhatsAppWebhookError):
        verify_meta_webhook_signature(body, header, APP_SECRET)


def test_signature_is_bound_to_exact_body_bytes():
    body = b'{"a":1}'
    signature = hmac.new(APP_SECRET.encode(), body, hashlib.sha256).hexdigest()

    with pytest.raises(WhatsAppWebhookError):
        verify_meta_webhook_signature(b'{ "a": 1 }', "sha256=" + signature, APP_SECRET)


def test_oversized_meta_webhook_is_rejected_before_signature_processing():
    body = b"x" * (MAX_WHATSAPP_WEBHOOK_BYTES + 1)

    with pytest.raises(WhatsAppWebhookError, match="size limit"):
        verify_meta_webhook_signature(body, "sha256=" + "0" * 64, APP_SECRET)


def test_short_app_secret_fails_closed():
    with pytest.raises(WhatsAppWebhookError, match="not configured"):
        verify_meta_webhook_signature(b"{}", "sha256=" + "0" * 64, "short")


def test_valid_meta_get_challenge_returns_exact_challenge():
    challenge = "random-challenge-123"

    assert verify_meta_webhook_challenge(
        mode="subscribe",
        supplied_token=VERIFY_TOKEN,
        expected_token=VERIFY_TOKEN,
        challenge=challenge,
    ) == challenge


@pytest.mark.parametrize(
    ("mode", "supplied", "expected", "challenge"),
    [
        ("unsubscribe", VERIFY_TOKEN, VERIFY_TOKEN, "abc"),
        ("subscribe", "wrong-token", VERIFY_TOKEN, "abc"),
        ("subscribe", VERIFY_TOKEN, "short", "abc"),
        ("subscribe", VERIFY_TOKEN, VERIFY_TOKEN, ""),
        ("subscribe", VERIFY_TOKEN, VERIFY_TOKEN, "x" * 513),
        (None, VERIFY_TOKEN, VERIFY_TOKEN, "abc"),
    ],
)
def test_invalid_meta_get_challenges_are_rejected(mode, supplied, expected, challenge):
    with pytest.raises(WhatsAppWebhookError):
        verify_meta_webhook_challenge(
            mode=mode,
            supplied_token=supplied,
            expected_token=expected,
            challenge=challenge,
        )



def _meta_payload(value):
    import json

    return json.dumps({
        "object": "whatsapp_business_account",
        "entry": [{
            "id": "business-account-1",
            "changes": [{"field": "messages", "value": value}],
        }],
    }, separators=(",", ":")).encode("utf-8")


def test_parse_meta_whatsapp_text_message_into_minimal_envelope():
    from app.whatsapp_security import parse_meta_whatsapp_payload

    raw = _meta_payload({
        "metadata": {"phone_number_id": "1234567890"},
        "messages": [{
            "id": "wamid.HBgLM...",
            "from": "34600111222",
            "timestamp": "1798400000",
            "type": "text",
            "text": {"body": "Necesito una cita"},
            "profile": {"name": "Untrusted display name"},
        }],
    })

    messages, statuses = parse_meta_whatsapp_payload(raw)

    assert len(messages) == 1
    assert messages[0].phone_number_id == "1234567890"
    assert messages[0].provider_message_id == "wamid.HBgLM..."
    assert messages[0].sender_wa_id == "34600111222"
    assert messages[0].text_body == "Necesito una cita"
    assert messages[0].message_type == "text"
    assert statuses == ()


def test_parse_meta_whatsapp_media_keeps_provider_reference_not_download_url():
    from app.whatsapp_security import parse_meta_whatsapp_payload

    raw = _meta_payload({
        "metadata": {"phone_number_id": "1234567890"},
        "messages": [{
            "id": "wamid.media-1",
            "from": "34600111222",
            "timestamp": "1798400001",
            "type": "image",
            "image": {"id": "media-123", "mime_type": "image/jpeg", "sha256": "abc"},
        }],
    })

    messages, _ = parse_meta_whatsapp_payload(raw)

    assert messages[0].message_type == "image"
    assert messages[0].media_id == "media-123"
    assert messages[0].media_mime_type == "image/jpeg"
    assert messages[0].text_body is None
    assert not hasattr(messages[0], "download_url")


def test_parse_meta_whatsapp_delivery_status_separately_from_message():
    from app.whatsapp_security import parse_meta_whatsapp_payload

    raw = _meta_payload({
        "metadata": {"phone_number_id": "1234567890"},
        "statuses": [{
            "id": "wamid.outbound-1",
            "status": "failed",
            "timestamp": "1798400002",
            "recipient_id": "34600111222",
            "errors": [{"code": 131047, "title": "outside service window"}],
        }],
    })

    messages, statuses = parse_meta_whatsapp_payload(raw)

    assert messages == ()
    assert len(statuses) == 1
    assert statuses[0].status == "failed"
    assert statuses[0].error_code == 131047


@pytest.mark.parametrize(
    "raw",
    [
        b'{"object":"page","entry":[]}',
        b'{"object":"whatsapp_business_account","entry":{}}',
        b'{"object":"whatsapp_business_account","entry":[{"changes":[{"field":"messages","value":{}}]}]}',
        b'{"object":"whatsapp_business_account","entry":[{"changes":[{"field":"messages","value":{"metadata":{"phone_number_id":"x"},"messages":[]}}]}]}',
        b'{"object":"whatsapp_business_account","entry":[{"changes":[{"field":"messages","value":{"metadata":{"phone_number_id":"123"},"messages":[{"id":"x","from":"not-a-number","timestamp":"1","type":"text","text":{"body":"hi"}}]}}]}]}',
        b'not-json',
    ],
)
def test_parse_meta_whatsapp_rejects_malformed_or_unbound_event_shapes(raw):
    from app.whatsapp_security import parse_meta_whatsapp_payload

    with pytest.raises(WhatsAppWebhookError):
        parse_meta_whatsapp_payload(raw)


def test_parse_meta_whatsapp_rejects_oversized_body():
    from app.whatsapp_security import parse_meta_whatsapp_payload

    with pytest.raises(WhatsAppWebhookError, match="size limit"):
        parse_meta_whatsapp_payload(b"x" * (MAX_WHATSAPP_WEBHOOK_BYTES + 1))


def test_parse_meta_whatsapp_does_not_trust_unknown_message_types():
    from app.whatsapp_security import parse_meta_whatsapp_payload

    raw = _meta_payload({
        "metadata": {"phone_number_id": "1234567890"},
        "messages": [{
            "id": "wamid.unknown-1",
            "from": "34600111222",
            "timestamp": "1798400003",
            "type": "future_provider_type",
            "future_provider_type": {"arbitrary": "ignored"},
        }],
    })

    messages, _ = parse_meta_whatsapp_payload(raw)

    assert messages[0].message_type == "unsupported"
    assert messages[0].text_body is None
    assert messages[0].media_id is None



def test_parse_meta_whatsapp_rejects_non_string_delivery_status_without_server_error():
    from app.whatsapp_security import parse_meta_whatsapp_payload

    raw = _meta_payload({
        "metadata": {"phone_number_id": "1234567890"},
        "statuses": [{
            "id": "wamid.outbound-1",
            "status": ["delivered"],
            "timestamp": "1798400002",
            "recipient_id": "34600111222",
        }],
    })

    with pytest.raises(WhatsAppWebhookError):
        parse_meta_whatsapp_payload(raw)


def test_parse_meta_whatsapp_rejects_future_timestamp_that_could_extend_service_window():
    from app.whatsapp_security import parse_meta_whatsapp_payload
    import time

    raw = _meta_payload({
        "metadata": {"phone_number_id": "1234567890"},
        "messages": [{
            "id": "wamid.future-1",
            "from": "34600111222",
            "timestamp": str(int(time.time()) + 301),
            "type": "text",
            "text": {"body": "Necesito una cita"},
        }],
    })

    with pytest.raises(WhatsAppWebhookError, match="future provider event timestamp"):
        parse_meta_whatsapp_payload(raw)


def test_parse_meta_whatsapp_rejects_future_delivery_status_timestamp():
    from app.whatsapp_security import parse_meta_whatsapp_payload
    import time

    raw = _meta_payload({
        "metadata": {"phone_number_id": "1234567890"},
        "statuses": [{
            "id": "wamid.outbound-future",
            "status": "delivered",
            "timestamp": str(int(time.time()) + 301),
            "recipient_id": "34600111222",
        }],
    })

    with pytest.raises(WhatsAppWebhookError, match="future provider event timestamp"):
        parse_meta_whatsapp_payload(raw)
