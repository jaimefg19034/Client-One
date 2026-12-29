from datetime import datetime, timedelta, timezone

import pytest

from app.whatsapp_policy import evaluate_whatsapp_send_policy


NOW = datetime(2026, 12, 29, 15, 0, tzinfo=timezone.utc)


def test_service_reply_allowed_inside_24_hour_window():
    decision = evaluate_whatsapp_send_policy(
        mode="service", now=NOW, last_inbound_at=NOW - timedelta(hours=23, minutes=59)
    )
    assert decision.allowed is True
    assert decision.reason == "inside_customer_service_window"


def test_service_reply_denied_at_or_after_24_hour_boundary():
    for age in (timedelta(hours=24), timedelta(hours=24, seconds=1)):
        decision = evaluate_whatsapp_send_policy(
            mode="service", now=NOW, last_inbound_at=NOW - age
        )
        assert decision.allowed is False
        assert decision.reason == "service_window_expired"


def test_service_reply_denied_without_customer_message():
    decision = evaluate_whatsapp_send_policy(mode="service", now=NOW)
    assert decision.allowed is False
    assert decision.reason == "missing_customer_message"


def test_service_reply_denied_when_customer_timestamp_is_in_future():
    decision = evaluate_whatsapp_send_policy(
        mode="service", now=NOW, last_inbound_at=NOW + timedelta(seconds=1)
    )
    assert decision.allowed is False
    assert decision.reason == "customer_message_timestamp_in_future"


def test_approved_template_requires_recorded_opt_in():
    decision = evaluate_whatsapp_send_policy(
        mode="template", now=NOW, template_name="appointment_reminder",
        template_approved=True,
    )
    assert decision.allowed is False
    assert decision.reason == "missing_recorded_opt_in"


def test_approved_template_allowed_with_active_opt_in():
    decision = evaluate_whatsapp_send_policy(
        mode="template", now=NOW, template_name="appointment_reminder",
        template_approved=True, opted_in_at=NOW - timedelta(days=2),
    )
    assert decision.allowed is True


def test_unapproved_or_malformed_template_is_denied():
    unapproved = evaluate_whatsapp_send_policy(
        mode="template", now=NOW, template_name="appointment_reminder",
        template_approved=False, opted_in_at=NOW - timedelta(days=1),
    )
    malformed = evaluate_whatsapp_send_policy(
        mode="template", now=NOW, template_name="Appointment Reminder",
        template_approved=True, opted_in_at=NOW - timedelta(days=1),
    )
    assert not unapproved.allowed
    assert unapproved.reason == "template_not_approved"
    assert not malformed.allowed
    assert malformed.reason == "invalid_template_name"


def test_opt_out_blocks_service_and_template_messages():
    for mode in ("service", "template"):
        decision = evaluate_whatsapp_send_policy(
            mode=mode, now=NOW, last_inbound_at=NOW - timedelta(minutes=5),
            opted_in_at=NOW - timedelta(days=2), opted_out_at=NOW - timedelta(days=1),
            template_name="appointment_reminder", template_approved=True,
        )
        assert decision.allowed is False
        assert decision.reason == "recipient_opted_out"


def test_new_opt_in_after_opt_out_reactivates_template_permission():
    decision = evaluate_whatsapp_send_policy(
        mode="template", now=NOW, template_name="appointment_reminder",
        template_approved=True, opted_in_at=NOW - timedelta(hours=1),
        opted_out_at=NOW - timedelta(days=1),
    )
    assert decision.allowed is True


def test_naive_datetime_fails_closed_as_configuration_error():
    with pytest.raises(ValueError):
        evaluate_whatsapp_send_policy(
            mode="service", now=datetime(2026, 12, 29, 15, 0),
            last_inbound_at=NOW - timedelta(minutes=5),
        )


def test_service_window_cannot_be_extended_beyond_24_hours():
    with pytest.raises(ValueError):
        evaluate_whatsapp_send_policy(
            mode="service", now=NOW, last_inbound_at=NOW,
            service_window=timedelta(hours=25),
        )
