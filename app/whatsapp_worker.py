"""Opt-in WhatsApp outbound queue worker.

This process is separate from the public API. It claims only database-authorized
jobs, resolves one tenant-bound token, sends through the Meta adapter and
completes/fails the matching lease. It is disabled unless explicitly enabled.
"""
from __future__ import annotations

import asyncio
import logging
import math
import os
import time
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from app.supabase_gateway import SupabaseGateway, SupabaseSettings
from app.whatsapp_credentials import WhatsAppCredentialVault, WhatsAppCredentialVaultError
from app.whatsapp_provider import WhatsAppMetaClient, WhatsAppProviderError

logger = logging.getLogger("client_one.whatsapp_worker")


@dataclass(frozen=True)
class WhatsAppWorkerStats:
    claimed: int = 0
    sent: int = 0
    failed: int = 0
    suppressed_or_empty: int = 0
    completion_pending: int = 0


class WhatsAppOutboundWorker:
    def __init__(
        self,
        gateway: SupabaseGateway,
        vault: WhatsAppCredentialVault,
        provider: WhatsAppMetaClient,
    ) -> None:
        self.gateway = gateway
        self.vault = vault
        self.provider = provider

    @staticmethod
    def _required_text(job: dict[str, Any], key: str) -> str:
        value = job.get(key)
        if not isinstance(value, str) or not value:
            raise ValueError("invalid claimed WhatsApp job")
        return value

    async def _fail(self, outbound_id: str, lease_token: str, code: str, retryable: bool) -> None:
        await self.gateway.service_rpc(
            "client_one_whatsapp_fail_outbound",
            {
                "p_outbound_id": outbound_id,
                "p_lease_token": lease_token,
                "p_error_code": code[:80],
                "p_retryable": retryable,
            },
        )

    async def run_batch(self, limit: int = 10) -> WhatsAppWorkerStats:
        if not 1 <= limit <= 25:
            raise ValueError("worker batch limit must be between 1 and 25")
        claimed = await self.gateway.service_rpc(
            "client_one_whatsapp_claim_outbound", {"p_limit": limit}
        )
        if claimed is None:
            jobs: list[Any] = []
        elif isinstance(claimed, list):
            jobs = claimed
        else:
            raise RuntimeError("WhatsApp claim RPC returned an invalid batch")

        sent = failed = completion_pending = 0
        for job in jobs:
            if not isinstance(job, dict):
                logger.error("Skipping malformed WhatsApp queue item")
                failed += 1
                continue
            try:
                outbound_id = str(UUID(self._required_text(job, "outbound_id")))
                lease_token = str(UUID(self._required_text(job, "lease_token")))
                tenant_id = str(UUID(self._required_text(job, "tenant_id")))
                phone_number_id = self._required_text(job, "phone_number_id")
                recipient = self._required_text(job, "recipient_wa_id")
                send_mode = self._required_text(job, "send_mode")
                if send_mode not in {"service", "template"}:
                    raise ValueError("invalid claimed WhatsApp send mode")
            except (ValueError, TypeError):
                logger.error("Skipping malformed WhatsApp queue item")
                failed += 1
                continue

            try:
                credentials = await self.vault.resolve(tenant_id, phone_number_id)
            except WhatsAppProviderError as exc:
                await self._fail(outbound_id, lease_token, exc.code, False)
                failed += 1
                continue
            except WhatsAppCredentialVaultError as exc:
                await self._fail(
                    outbound_id, lease_token, exc.code, exc.retryable
                )
                failed += 1
                continue

            try:
                parameters = job.get("template_parameters") or []
                if not isinstance(parameters, list) or any(not isinstance(item, dict) for item in parameters):
                    raise WhatsAppProviderError("invalid_template_payload", retryable=False)
                receipt = await self.provider.send(
                    credentials=credentials,
                    expected_tenant_id=tenant_id,
                    expected_phone_number_id=phone_number_id,
                    recipient_wa_id=recipient,
                    send_mode=send_mode,
                    text_body=job.get("text_body"),
                    template_name=job.get("template_name"),
                    template_language=job.get("template_language"),
                    template_parameters=parameters,
                )
            except WhatsAppProviderError as exc:
                await self._fail(outbound_id, lease_token, exc.code, exc.retryable)
                failed += 1
                continue

            # If completion fails after Meta accepted the send, leave the lease
            # untouched. The database will mark it ambiguous at lease expiry and
            # will not automatically send it again.
            try:
                completion = await self.gateway.service_rpc(
                    "client_one_whatsapp_complete_outbound",
                    {
                        "p_outbound_id": outbound_id,
                        "p_lease_token": lease_token,
                        "p_provider_message_id": receipt.message_id,
                        "p_provider_timestamp": int(time.time()),
                    },
                )
                if not isinstance(completion, dict) or completion.get("status") != "sent":
                    completion_pending += 1
                    logger.error("WhatsApp provider accepted a message but completion was not confirmed")
                    continue
                sent += 1
            except Exception:
                completion_pending += 1
                logger.error("WhatsApp provider accepted a message but lease completion is pending")

        return WhatsAppWorkerStats(
            claimed=len(jobs), sent=sent, failed=failed,
            suppressed_or_empty=max(0, limit - len(jobs)),
            completion_pending=completion_pending,
        )

    async def run_forever(self, poll_interval: float = 2.0) -> None:
        """Keep the worker alive across transient infrastructure failures.

        Cancellation is intentionally not swallowed so process supervisors can
        stop the worker cleanly. Polling slows after empty/error-heavy batches
        to avoid a hot loop when a provider or database is unhealthy.
        """
        if (
            isinstance(poll_interval, bool)
            or not isinstance(poll_interval, (int, float))
            or not math.isfinite(poll_interval)
            or not 0.1 <= poll_interval <= 300
        ):
            raise ValueError("poll interval must be between 0.1 and 300 seconds")
        while True:
            try:
                stats = await self.run_batch()
            except asyncio.CancelledError:
                raise
            except Exception:
                # Exception text can contain URLs or provider response fragments.
                logger.error("WhatsApp worker batch failed; retrying after backoff")
                await asyncio.sleep(poll_interval)
                continue
            if stats.claimed == 0 or stats.failed or stats.completion_pending:
                await asyncio.sleep(poll_interval)


def _configured_poll_interval() -> float:
    raw_value = os.getenv("CLIENT_ONE_WHATSAPP_POLL_INTERVAL_SECONDS", "2").strip()
    try:
        return float(raw_value)
    except ValueError as exc:
        raise RuntimeError(
            "CLIENT_ONE_WHATSAPP_POLL_INTERVAL_SECONDS must be numeric"
        ) from exc


async def _main() -> None:
    if os.getenv("CLIENT_ONE_WHATSAPP_WORKER_ENABLED", "").strip().lower() != "true":
        raise RuntimeError("WhatsApp worker is disabled; set CLIENT_ONE_WHATSAPP_WORKER_ENABLED=true explicitly")
    settings = SupabaseSettings.from_env()
    if settings is None or not settings.secret_key:
        raise RuntimeError("Supabase URL, publishable key and secret key are required for the WhatsApp worker")
    api_version = os.getenv("WHATSAPP_GRAPH_API_VERSION", "").strip()
    if not api_version:
        raise RuntimeError("WHATSAPP_GRAPH_API_VERSION must be explicitly pinned")
    gateway = SupabaseGateway(settings)
    vault = WhatsAppCredentialVault.from_env(gateway)
    provider = WhatsAppMetaClient(api_version=api_version)
    worker = WhatsAppOutboundWorker(gateway, vault, provider)
    try:
        await worker.run_forever(poll_interval=_configured_poll_interval())
    finally:
        await provider.close()
        await gateway.close()


if __name__ == "__main__":
    logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
    asyncio.run(_main())
