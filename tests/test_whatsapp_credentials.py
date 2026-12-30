from __future__ import annotations

import asyncio
import base64
from uuid import uuid4

import pytest

from app.whatsapp_credentials import WhatsAppCredentialVault, WhatsAppCredentialVaultError
from app.whatsapp_provider import WhatsAppProviderError

TENANT = str(uuid4())
PHONE = "123456789"
TOKEN = "E" * 64
KEY = b"K" * 32


class FakeGateway:
    def __init__(self):
        self.row = None
        self.calls = []

    async def service_rpc(self, name, args):
        self.calls.append((name, args))
        if name == "client_one_whatsapp_store_tenant_credential":
            self.row = {
                "tenant_id": args["p_tenant_id"],
                "phone_number_id": args["p_phone_number_id"],
                "ciphertext_base64": args["p_ciphertext_base64"],
                "nonce_base64": args["p_nonce_base64"],
                "key_version": args["p_key_version"],
                "token_fingerprint": args["p_token_fingerprint"],
            }
            return True
        if name == "client_one_whatsapp_get_tenant_credential":
            if self.row and self.row["tenant_id"] == args["p_tenant_id"] and self.row["phone_number_id"] == args["p_phone_number_id"]:
                return [self.row]
            return []
        if name == "client_one_whatsapp_delete_tenant_credential":
            existed = self.row is not None
            self.row = None
            return existed
        raise AssertionError("unexpected RPC")


def test_vault_round_trip_persists_ciphertext_only_and_binds_tenant():
    async def run():
        gateway = FakeGateway()
        vault = WhatsAppCredentialVault(gateway, keys={1: KEY}, active_key_version=1)
        await vault.store(TENANT, PHONE, TOKEN)
        stored = gateway.row
        assert stored is not None
        assert TOKEN not in stored["ciphertext_base64"]
        assert base64.b64decode(stored["nonce_base64"])
        assert stored["token_fingerprint"] != TOKEN
        result = await vault.resolve(TENANT, PHONE)
        assert result.access_token == TOKEN
        assert result.tenant_id == TENANT and result.phone_number_id == PHONE
    asyncio.run(run())


def test_vault_rejects_cross_tenant_ciphertext_replay():
    async def run():
        gateway = FakeGateway()
        vault = WhatsAppCredentialVault(gateway, keys={1: KEY}, active_key_version=1)
        await vault.store(TENANT, PHONE, TOKEN)
        gateway.row["tenant_id"] = str(uuid4())
        original_rpc = gateway.service_rpc

        async def replay_row(name, args):
            if name == "client_one_whatsapp_get_tenant_credential":
                return [gateway.row]
            return await original_rpc(name, args)

        gateway.service_rpc = replay_row
        with pytest.raises(WhatsAppCredentialVaultError):
            await vault.resolve(TENANT, PHONE)
    asyncio.run(run())


def test_vault_fails_closed_when_key_version_is_missing():
    async def run():
        gateway = FakeGateway()
        vault = WhatsAppCredentialVault(gateway, keys={1: KEY}, active_key_version=1)
        await vault.store(TENANT, PHONE, TOKEN)
        gateway.row["key_version"] = 2
        with pytest.raises(WhatsAppCredentialVaultError):
            await vault.resolve(TENANT, PHONE)
    asyncio.run(run())


def test_vault_authenticates_ciphertext_and_detects_tampering():
    async def run():
        gateway = FakeGateway()
        vault = WhatsAppCredentialVault(gateway, keys={1: KEY}, active_key_version=1)
        await vault.store(TENANT, PHONE, TOKEN)
        gateway.row["ciphertext_base64"] = base64.b64encode(b"tampered" * 8).decode()
        with pytest.raises(WhatsAppCredentialVaultError):
            await vault.resolve(TENANT, PHONE)
    asyncio.run(run())


def test_vault_delete_and_token_validation():
    async def run():
        gateway = FakeGateway()
        vault = WhatsAppCredentialVault(gateway, keys={1: KEY}, active_key_version=1)
        with pytest.raises(WhatsAppCredentialVaultError):
            await vault.store(TENANT, PHONE, "short")
        await vault.store(TENANT, PHONE, TOKEN)
        assert await vault.delete(TENANT, PHONE) is True
        with pytest.raises(WhatsAppProviderError):
            await vault.resolve(TENANT, PHONE)
    asyncio.run(run())


def test_vault_reencrypts_using_active_key_version():
    async def run():
        gateway = FakeGateway()
        first = WhatsAppCredentialVault(gateway, keys={1: KEY}, active_key_version=1)
        await first.store(TENANT, PHONE, TOKEN)
        second_key = b"Z" * 32
        rotated = WhatsAppCredentialVault(
            gateway, keys={1: KEY, 2: second_key}, active_key_version=2
        )
        await rotated.rotate(TENANT, PHONE)
        assert gateway.row["key_version"] == 2
        assert (await rotated.resolve(TENANT, PHONE)).access_token == TOKEN
    asyncio.run(run())
