from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.main import WhatsAppOutboundCreate


def test_service_message_payload_is_normalized():
    payload = WhatsAppOutboundCreate(
        mode="service",
        text_body="  Hola, hemos recibido tu solicitud.  ",
        idempotency_key="reply:conversation:123",
    )
    assert payload.text_body == "Hola, hemos recibido tu solicitud."
    assert payload.mode == "service"


def test_template_payload_requires_valid_name_and_language():
    payload = WhatsAppOutboundCreate(
        mode="template",
        template_name="appointment_reminder",
        template_language="es_ES",
        purpose="utility",
        template_parameters=[{"type": "text", "text": "mañana"}],
        idempotency_key="template:appointment:123",
    )
    assert payload.template_name == "appointment_reminder"
    assert payload.template_language == "es_ES"


@pytest.mark.parametrize("name", ["UpperCase", "bad-name", "x" * 129, ""])
def test_invalid_template_name_is_rejected(name: str):
    with pytest.raises(ValidationError):
        WhatsAppOutboundCreate(
            mode="template", template_name=name, template_language="es",
            purpose="utility", idempotency_key="template:12345678",
        )


@pytest.mark.parametrize("language", ["ES_es", "es-ES", "en_US_extra", ""])
def test_invalid_template_language_is_rejected(language: str):
    with pytest.raises(ValidationError):
        WhatsAppOutboundCreate(
            mode="template", template_name="valid_name", template_language=language,
            purpose="utility", idempotency_key="template:12345678",
        )


def test_oversized_template_parameters_are_rejected():
    with pytest.raises(ValidationError):
        WhatsAppOutboundCreate(
            mode="template", template_name="valid_name", template_language="es",
            purpose="utility", template_parameters=[{"value": "x" * 9000}],
            idempotency_key="template:12345678",
        )


def test_unexpected_payload_fields_are_rejected():
    with pytest.raises(ValidationError):
        WhatsAppOutboundCreate(
            mode="service", text_body="Hola", idempotency_key="reply:12345678",
            recipient_wa_id="34600000000",
        )

def test_service_payload_rejects_template_fields():
    with pytest.raises(ValidationError):
        WhatsAppOutboundCreate(
            mode="service", text_body="Hola", template_name="valid_template",
            idempotency_key="reply:12345678",
        )


def test_service_payload_rejects_template_parameters():
    with pytest.raises(ValidationError):
        WhatsAppOutboundCreate(
            mode="service", text_body="Hola", template_parameters=[{"type": "text", "text": "x"}],
            idempotency_key="reply:12345678",
        )


def test_template_payload_requires_all_template_fields():
    with pytest.raises(ValidationError):
        WhatsAppOutboundCreate(
            mode="template", template_name="valid_template", template_language="es",
            idempotency_key="template:12345678",
        )


def test_service_text_allows_newlines_but_rejects_other_control_characters():
    valid = WhatsAppOutboundCreate(
        mode="service", text_body="Hola\n¿En qué podemos ayudarte?",
        idempotency_key="reply:12345678",
    )
    assert "\n" in valid.text_body
    with pytest.raises(ValidationError):
        WhatsAppOutboundCreate(
            mode="service", text_body="Hola\x01",
            idempotency_key="reply:12345678",
        )


from datetime import datetime, timezone

from app.main import WhatsAppConsentCreate


def valid_consent_payload(**overrides):
    values = {
        "phone_number_id": "123456789",
        "customer_wa_id": "34600111222",
        "purpose": "utility",
        "decision": "opt_in",
        "source": "web_form",
        "evidence_ref": "form-submission:abc123",
        "idempotency_key": "consent:abc12345",
        "occurred_at": datetime(2026, 12, 30, 9, 0, tzinfo=timezone.utc),
    }
    values.update(overrides)
    return values


def test_consent_payload_accepts_explicit_timezone_aware_evidence():
    payload = WhatsAppConsentCreate(**valid_consent_payload())
    assert payload.decision == "opt_in"
    assert payload.purpose == "utility"
    assert payload.occurred_at.tzinfo is not None


@pytest.mark.parametrize("field,value", [
    ("phone_number_id", "not-a-number"),
    ("customer_wa_id", "123"),
    ("evidence_ref", "  "),
    ("idempotency_key", "short"),
])
def test_consent_payload_rejects_invalid_identifiers_and_evidence(field, value):
    with pytest.raises(ValidationError):
        WhatsAppConsentCreate(**valid_consent_payload(**{field: value}))


def test_consent_payload_rejects_naive_timestamps():
    with pytest.raises(ValidationError):
        WhatsAppConsentCreate(**valid_consent_payload(occurred_at=datetime(2026, 12, 30, 9, 0)))


def test_consent_payload_rejects_unexpected_fields():
    with pytest.raises(ValidationError):
        WhatsAppConsentCreate(**valid_consent_payload(tenant_id="another-tenant"))


from app.main import WhatsAppCredentialProvision


def test_whatsapp_credential_payload_redacts_secret_in_repr():
    token = "A" * 64
    payload = WhatsAppCredentialProvision(access_token=token)
    assert payload.access_token.get_secret_value() == token
    assert token not in repr(payload)


@pytest.mark.parametrize("token", ["short", "x" * 8193, "bad" + chr(10) + "x" * 60])
def test_whatsapp_credential_payload_rejects_invalid_tokens(token):
    with pytest.raises(ValidationError):
        WhatsAppCredentialProvision(access_token=token)


def test_whatsapp_credential_payload_rejects_extra_fields():
    with pytest.raises(ValidationError):
        WhatsAppCredentialProvision(access_token="A" * 64, tenant_id="other-tenant")
