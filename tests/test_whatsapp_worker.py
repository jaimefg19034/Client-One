from __future__ import annotations

import asyncio
from types import SimpleNamespace
from uuid import uuid4

from app.whatsapp_worker import WhatsAppOutboundWorker, _configured_poll_interval


class Gateway:
    def __init__(self, job):
        self.job = job
        self.calls = []

    async def service_rpc(self, name, args):
        self.calls.append((name, args))
        if name == "client_one_whatsapp_claim_outbound":
            return [self.job] if self.job else []
        return {"status": "sent"}


class Vault:
    async def resolve(self, tenant_id, phone_number_id):
        return SimpleNamespace(
            tenant_id=tenant_id, phone_number_id=phone_number_id, access_token="X" * 64
        )


class Provider:
    def __init__(self, failure=None):
        self.failure = failure
        self.calls = []

    async def send(self, **kwargs):
        self.calls.append(kwargs)
        if self.failure:
            raise self.failure
        return SimpleNamespace(message_id="wamid.worker-test")


def make_job():
    return {
        "outbound_id": str(uuid4()),
        "lease_token": str(uuid4()),
        "tenant_id": str(uuid4()),
        "phone_number_id": "123456789",
        "recipient_wa_id": "34600111222",
        "send_mode": "service",
        "text_body": "Hola",
        "template_parameters": [],
    }


def test_worker_claims_sends_and_completes_one_job():
    async def run():
        job = make_job()
        gateway = Gateway(job)
        provider = Provider()
        worker = WhatsAppOutboundWorker(gateway, Vault(), provider)
        stats = await worker.run_batch()
        assert stats.claimed == 1 and stats.sent == 1 and stats.failed == 0
        assert provider.calls[0]["expected_tenant_id"] == job["tenant_id"]
        names = [name for name, _ in gateway.calls]
        assert names == [
            "client_one_whatsapp_claim_outbound",
            "client_one_whatsapp_complete_outbound",
        ]
    asyncio.run(run())


def test_worker_does_not_retry_ambiguous_provider_failure():
    from app.whatsapp_provider import WhatsAppProviderError

    async def run():
        job = make_job()
        gateway = Gateway(job)
        provider = Provider(WhatsAppProviderError(
            "provider_outcome_unknown", retryable=False, ambiguous=True
        ))
        worker = WhatsAppOutboundWorker(gateway, Vault(), provider)
        stats = await worker.run_batch()
        assert stats.failed == 1 and stats.sent == 0
        name, args = gateway.calls[-1]
        assert name == "client_one_whatsapp_fail_outbound"
        assert args["p_retryable"] is False
        assert args["p_error_code"] == "provider_outcome_unknown"
    asyncio.run(run())


def test_worker_rejects_out_of_range_batch_limit():
    async def run():
        gateway = Gateway(None)
        worker = WhatsAppOutboundWorker(gateway, Vault(), Provider())
        try:
            await worker.run_batch(26)
        except ValueError:
            pass
        else:
            raise AssertionError("invalid batch size accepted")
        assert gateway.calls == []
    asyncio.run(run())

def test_worker_rejects_invalid_poll_interval_before_starting():
    async def run():
        worker = WhatsAppOutboundWorker(Gateway(None), Vault(), Provider())
        try:
            await worker.run_forever(0)
        except ValueError as exc:
            assert "poll interval" in str(exc)
        else:
            raise AssertionError("invalid poll interval accepted")
        assert worker.gateway.calls == []
    asyncio.run(run())


def test_worker_counts_malformed_claimed_jobs_as_failures_for_backoff():
    async def run():
        gateway = Gateway({"outbound_id": "not-a-uuid"})
        worker = WhatsAppOutboundWorker(gateway, Vault(), Provider())
        stats = await worker.run_batch()
        assert stats.claimed == 1
        assert stats.failed == 1
        assert stats.sent == 0
    asyncio.run(run())



def test_worker_poll_interval_configuration(monkeypatch):
    monkeypatch.delenv("CLIENT_ONE_WHATSAPP_POLL_INTERVAL_SECONDS", raising=False)
    assert _configured_poll_interval() == 2

    monkeypatch.setenv("CLIENT_ONE_WHATSAPP_POLL_INTERVAL_SECONDS", "1.5")
    assert _configured_poll_interval() == 1.5

    monkeypatch.setenv("CLIENT_ONE_WHATSAPP_POLL_INTERVAL_SECONDS", "fast")
    try:
        _configured_poll_interval()
    except RuntimeError as exc:
        assert "must be numeric" in str(exc)
    else:
        raise AssertionError("invalid poll interval accepted")

def test_worker_does_not_count_send_when_completion_rpc_is_not_confirmed():
    async def run():
        job = make_job()

        class UnconfirmedGateway(Gateway):
            async def service_rpc(self, name, args):
                self.calls.append((name, args))
                if name == "client_one_whatsapp_claim_outbound":
                    return [job]
                if name == "client_one_whatsapp_complete_outbound":
                    return {"status": "processing"}
                return {"status": "sent"}

        gateway = UnconfirmedGateway(None)
        provider = Provider()
        worker = WhatsAppOutboundWorker(gateway, Vault(), provider)
        stats = await worker.run_batch()
        assert stats.claimed == 1
        assert stats.sent == 0
        assert stats.completion_pending == 1
        assert provider.calls
    asyncio.run(run())

