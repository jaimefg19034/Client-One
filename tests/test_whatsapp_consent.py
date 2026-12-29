from datetime import datetime, timedelta, timezone

import pytest

from app.whatsapp_consent import (
    WhatsAppConsentEvent,
    resolve_whatsapp_consent_state,
)


NOW = datetime(2026, 12, 29, 17, 0, tzinfo=timezone.utc)


def event(event_id, action, *, at=None, tenant="tenant-a", number="number-a",
          recipient="34600000000", purpose="service_updates", evidence=None):
    return WhatsAppConsentEvent(
        event_id=event_id, tenant_id=tenant, phone_number_id=number,
        recipient_wa_id=recipient, action=action, purpose=purpose,
        source="web_form", evidence_ref=(f"evidence:{event_id}" if evidence is None else evidence),
        occurred_at=at or NOW - timedelta(hours=1),
    )


def resolve(events, **scope):
    return resolve_whatsapp_consent_state(
        events, tenant_id="tenant-a", phone_number_id="number-a",
        recipient_wa_id="34600000000", purpose="service_updates",
        now=NOW, **scope,
    )


def test_latest_opt_in_after_opt_out_reactivates_consent():
    result = resolve([
        event("out", "opt_out", at=NOW - timedelta(days=2)),
        event("in", "opt_in", at=NOW - timedelta(hours=1)),
    ])
    assert result.opted_in is True
    assert result.event_id == "in"
    assert result.reason == "latest_event_is_opt_in"


def test_latest_opt_out_suppresses_later_sends():
    result = resolve([
        event("in", "opt_in", at=NOW - timedelta(days=2)),
        event("out", "opt_out", at=NOW - timedelta(hours=1)),
    ])
    assert result.opted_in is False
    assert result.reason == "latest_event_is_opt_out"


def test_opt_out_wins_same_timestamp_tie():
    timestamp = NOW - timedelta(minutes=5)
    result = resolve([
        event("in", "opt_in", at=timestamp),
        event("out", "opt_out", at=timestamp),
    ])
    assert result.opted_in is False


def test_no_event_means_no_consent():
    result = resolve([])
    assert result.opted_in is False
    assert result.reason == "no_recorded_consent"


def test_events_are_scoped_to_exact_tenant_number_recipient_and_purpose():
    unrelated = [
        event("other-tenant", "opt_in", tenant="tenant-b"),
        event("other-number", "opt_in", number="number-b"),
        event("other-recipient", "opt_in", recipient="34611111111"),
        event("other-purpose", "opt_in", purpose="marketing"),
    ]
    assert resolve(unrelated).opted_in is False


def test_duplicate_identical_event_is_idempotent():
    item = event("same", "opt_in")
    result = resolve([item, item])
    assert result.opted_in is True


def test_reused_event_id_with_different_content_is_rejected():
    with pytest.raises(ValueError, match="conflicting duplicate"):
        resolve([event("same", "opt_in"), event("same", "opt_out")])


def test_future_consent_timestamp_is_rejected():
    with pytest.raises(ValueError, match="future"):
        resolve([event("future", "opt_in", at=NOW + timedelta(seconds=1))])


def test_missing_evidence_is_rejected():
    with pytest.raises(ValueError, match="evidence_ref"):
        resolve([event("missing", "opt_in", evidence="")])


def test_naive_now_is_rejected():
    with pytest.raises(ValueError, match="timezone-aware"):
        resolve_whatsapp_consent_state(
            [], tenant_id="tenant-a", phone_number_id="number-a",
            recipient_wa_id="34600000000", purpose="service_updates",
            now=datetime(2026, 12, 29, 17, 0),
        )
