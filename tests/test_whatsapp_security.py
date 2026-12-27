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
