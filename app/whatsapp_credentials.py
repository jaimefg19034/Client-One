"""Encrypted, tenant-bound storage for WhatsApp Cloud API access tokens.

The database stores only AES-256-GCM ciphertext and envelope metadata. The
encryption key is supplied by the deployment secret manager, never by Supabase
or the database. AAD binds each ciphertext to one tenant, phone number and key
version so records cannot be moved between customers.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
import re
from typing import Any
from uuid import UUID

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.supabase_gateway import SupabaseGateway, SupabaseNotConfigured
from app.whatsapp_provider import WhatsAppProviderError, WhatsAppTenantCredentials


class WhatsAppCredentialVaultError(RuntimeError):
    """Sanitized vault error. Never includes ciphertext, tokens or provider bodies."""

    def __init__(self, code: str, *, retryable: bool = False):
        super().__init__(code)
        self.code = code
        self.retryable = retryable


class WhatsAppCredentialVault:
    def __init__(
        self,
        gateway: SupabaseGateway,
        *,
        keys: dict[int, bytes],
        active_key_version: int,
    ) -> None:
        if not keys or active_key_version not in keys:
            raise ValueError("active WhatsApp encryption key is missing")
        for version, key in keys.items():
            if not isinstance(version, int) or not 1 <= version <= 32767:
                raise ValueError("invalid WhatsApp encryption key version")
            if not isinstance(key, bytes) or len(key) != 32:
                raise ValueError("WhatsApp encryption keys must be 32 bytes")
        self.gateway = gateway
        self.keys = dict(keys)
        self.active_key_version = active_key_version

    @classmethod
    def from_env(cls, gateway: SupabaseGateway) -> "WhatsAppCredentialVault":
        encoded = os.getenv("CLIENT_ONE_WHATSAPP_ENCRYPTION_KEY", "").strip()
        version_text = os.getenv("CLIENT_ONE_WHATSAPP_KEY_VERSION", "1").strip()
        if not encoded:
            raise WhatsAppCredentialVaultError("whatsapp_credential_encryption_not_configured")
        try:
            version = int(version_text)
            padded = encoded + "=" * (-len(encoded) % 4)
            key = base64.urlsafe_b64decode(padded.encode("ascii"))
            keys: dict[int, bytes] = {version: key}
            # Keep previous key versions available during gradual re-encryption.
            # Format: "1:base64url;2:base64url". The active key above wins only
            # when no duplicate version is supplied; duplicates fail closed.
            previous = os.getenv("CLIENT_ONE_WHATSAPP_PREVIOUS_ENCRYPTION_KEYS", "")
            for item in previous.split(";"):
                if not item:
                    continue
                key_version_text, separator, key_encoded = item.partition(":")
                if not separator or not key_version_text or not key_encoded:
                    raise ValueError("invalid previous key entry")
                old_version = int(key_version_text)
                if old_version in keys:
                    raise ValueError("duplicate WhatsApp key version")
                old_padded = key_encoded + "=" * (-len(key_encoded) % 4)
                keys[old_version] = base64.urlsafe_b64decode(old_padded.encode("ascii"))
        except (ValueError, UnicodeEncodeError) as exc:
            raise WhatsAppCredentialVaultError("whatsapp_credential_encryption_invalid") from exc
        try:
            return cls(gateway, keys=keys, active_key_version=version)
        except ValueError as exc:
            raise WhatsAppCredentialVaultError("whatsapp_credential_encryption_invalid") from exc

    @staticmethod
    def _identity(tenant_id: str, phone_number_id: str) -> tuple[str, str]:
        try:
            normalized_tenant = str(UUID(str(tenant_id)))
        except (ValueError, TypeError, AttributeError) as exc:
            raise WhatsAppCredentialVaultError("invalid_tenant_binding") from exc
        if not isinstance(phone_number_id, str) or not re.fullmatch(r"[0-9]{1,32}", phone_number_id):
            raise WhatsAppCredentialVaultError("invalid_tenant_binding")
        return normalized_tenant, phone_number_id

    @staticmethod
    def _validate_token(token: str) -> None:
        if (
            not isinstance(token, str)
            or len(token) < 40
            or len(token) > 8192
            or any(ord(char) < 33 or ord(char) > 126 for char in token)
        ):
            raise WhatsAppCredentialVaultError("invalid_whatsapp_access_token")

    @staticmethod
    def _aad(tenant_id: str, phone_number_id: str, version: int) -> bytes:
        return (
            b"client-one:whatsapp-credential:v1:"
            + tenant_id.encode("ascii") + b":"
            + phone_number_id.encode("ascii") + b":"
            + version.to_bytes(2, "big")
        )

    @staticmethod
    def _fingerprint(key: bytes, token: str) -> str:
        # Domain-separated keyed fingerprint; no plaintext token is stored.
        return hmac.new(
            key,
            b"client-one:whatsapp-token-fingerprint:v1:" + token.encode("ascii"),
            hashlib.sha256,
        ).hexdigest()

    async def store(self, tenant_id: str, phone_number_id: str, access_token: str) -> None:
        tenant, phone = self._identity(tenant_id, phone_number_id)
        self._validate_token(access_token)
        version = self.active_key_version
        key = self.keys[version]
        nonce = os.urandom(12)
        ciphertext = AESGCM(key).encrypt(
            nonce, access_token.encode("ascii"), self._aad(tenant, phone, version)
        )
        args = {
            "p_tenant_id": tenant,
            "p_phone_number_id": phone,
            "p_ciphertext_base64": base64.b64encode(ciphertext).decode("ascii"),
            "p_nonce_base64": base64.b64encode(nonce).decode("ascii"),
            "p_key_version": version,
            "p_token_fingerprint": self._fingerprint(key, access_token),
        }
        try:
            result = await self.gateway.service_rpc(
                "client_one_whatsapp_store_tenant_credential", args
            )
        except (SupabaseNotConfigured, Exception) as exc:
            if isinstance(exc, WhatsAppCredentialVaultError):
                raise
            raise WhatsAppCredentialVaultError("whatsapp_credential_store_failed") from exc
        if result is not True:
            raise WhatsAppCredentialVaultError("whatsapp_credential_store_failed")

    async def resolve(self, tenant_id: str, phone_number_id: str) -> WhatsAppTenantCredentials:
        tenant, phone = self._identity(tenant_id, phone_number_id)
        try:
            result = await self.gateway.service_rpc(
                "client_one_whatsapp_get_tenant_credential",
                {"p_tenant_id": tenant, "p_phone_number_id": phone},
            )
        except Exception as exc:
            raise WhatsAppCredentialVaultError("whatsapp_credential_lookup_failed", retryable=True) from exc
        rows = result if isinstance(result, list) else ([result] if isinstance(result, dict) else [])
        if len(rows) != 1 or not isinstance(rows[0], dict):
            raise WhatsAppProviderError("tenant_credentials_unavailable", retryable=False)
        row: dict[str, Any] = rows[0]
        try:
            if str(UUID(str(row.get("tenant_id")))) != tenant or row.get("phone_number_id") != phone:
                raise ValueError("binding mismatch")
            version = int(row["key_version"])
            key = self.keys[version]
            nonce = base64.b64decode(row["nonce_base64"], validate=True)
            ciphertext = base64.b64decode(row["ciphertext_base64"], validate=True)
            if len(nonce) != 12 or not 28 <= len(ciphertext) <= 8192:
                raise ValueError("invalid encrypted envelope")
            plaintext = AESGCM(key).decrypt(
                nonce, ciphertext, self._aad(tenant, phone, version)
            )
            token = plaintext.decode("ascii")
            self._validate_token(token)
            expected = self._fingerprint(key, token)
            if not hmac.compare_digest(expected, str(row["token_fingerprint"])):
                raise ValueError("fingerprint mismatch")
        except (KeyError, ValueError, TypeError, UnicodeDecodeError, InvalidTag) as exc:
            raise WhatsAppCredentialVaultError("whatsapp_credential_decryption_failed") from exc
        return WhatsAppTenantCredentials(
            tenant_id=tenant, phone_number_id=phone, access_token=token
        )

    async def rotate(self, tenant_id: str, phone_number_id: str) -> None:
        """Re-encrypt one stored token with the active key version."""
        credentials = await self.resolve(tenant_id, phone_number_id)
        if self.active_key_version in self.keys:
            await self.store(
                credentials.tenant_id, credentials.phone_number_id, credentials.access_token
            )

    async def delete(self, tenant_id: str, phone_number_id: str) -> bool:
        tenant, phone = self._identity(tenant_id, phone_number_id)
        try:
            result = await self.gateway.service_rpc(
                "client_one_whatsapp_delete_tenant_credential",
                {"p_tenant_id": tenant, "p_phone_number_id": phone},
            )
        except Exception as exc:
            raise WhatsAppCredentialVaultError("whatsapp_credential_delete_failed") from exc
        if not isinstance(result, bool):
            raise WhatsAppCredentialVaultError("whatsapp_credential_delete_failed")
        return result
