"""Narrow, fail-closed WhatsApp Cloud API adapter.

Credentials are supplied per tenant by an external secret resolver. This module
never reads a global Meta token from environment variables or persists secrets.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

import httpx


class WhatsAppProviderError(RuntimeError):
    """Sanitized provider failure; never includes response bodies or credentials."""

    def __init__(self, code: str, *, retryable: bool, ambiguous: bool = False):
        super().__init__(code)
        self.code = code
        self.retryable = retryable
        self.ambiguous = ambiguous


@dataclass(frozen=True)
class WhatsAppTenantCredentials:
    tenant_id: str
    phone_number_id: str
    access_token: str


@dataclass(frozen=True)
class WhatsAppProviderReceipt:
    message_id: str


class WhatsAppMetaClient:
    """Send only already-authorized queue payloads through a tenant-specific token."""

    def __init__(self, *, api_version: str, client: httpx.AsyncClient | None = None):
        if not re.fullmatch(r"v[0-9]{1,2}[.][0-9]{1,2}", api_version):
            raise ValueError("a pinned WhatsApp Graph API version is required")
        self.api_version = api_version
        self._client = client or httpx.AsyncClient(
            timeout=httpx.Timeout(12.0, connect=4.0), follow_redirects=False
        )
        self._owns_client = client is None

    async def close(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    @staticmethod
    def _validate_credentials(credentials: WhatsAppTenantCredentials) -> None:
        if (
            not credentials.tenant_id
            or not re.fullmatch(r"[0-9]{1,32}", credentials.phone_number_id)
            or not isinstance(credentials.access_token, str)
            or len(credentials.access_token) < 40
            or any(ord(char) < 33 or ord(char) > 126 for char in credentials.access_token)
        ):
            raise WhatsAppProviderError("tenant_credentials_unavailable", retryable=False)

    async def send(
        self, *, credentials: WhatsAppTenantCredentials,
        expected_tenant_id: str, expected_phone_number_id: str,
        recipient_wa_id: str, send_mode: str, text_body: str | None = None,
        template_name: str | None = None,
        template_language: str | None = None,
        template_parameters: list[dict[str, Any]] | None = None,
    ) -> WhatsAppProviderReceipt:
        self._validate_credentials(credentials)
        if (
            credentials.tenant_id != expected_tenant_id
            or credentials.phone_number_id != expected_phone_number_id
        ):
            raise WhatsAppProviderError("tenant_credentials_mismatch", retryable=False)
        if not re.fullmatch(r"[0-9]{6,20}", recipient_wa_id):
            raise WhatsAppProviderError("invalid_recipient", retryable=False)
        if send_mode == "service":
            if not isinstance(text_body, str) or not text_body.strip() or len(text_body) > 4096:
                raise WhatsAppProviderError("invalid_service_payload", retryable=False)
            payload: dict[str, Any] = {
                "messaging_product": "whatsapp", "recipient_type": "individual",
                "to": recipient_wa_id, "type": "text",
                "text": {"preview_url": False, "body": text_body},
            }
        elif send_mode == "template":
            if (
                not isinstance(template_name, str)
                or not re.fullmatch(r"[a-z0-9_]{1,128}", template_name)
                or not isinstance(template_language, str)
                or not re.fullmatch(r"[a-z]{2,3}(_[A-Z]{2})?", template_language)
            ):
                raise WhatsAppProviderError("invalid_template_payload", retryable=False)
            parameters = [] if template_parameters is None else template_parameters
            if (
                not isinstance(parameters, list)
                or len(parameters) > 50
                or any(
                    not isinstance(item, dict)
                    or set(item) != {"type", "text"}
                    or item.get("type") != "text"
                    or not isinstance(item.get("text"), str)
                    or not item["text"].strip()
                    or len(item["text"]) > 4096
                    or any(
                        ord(char) < 32 and char not in "\\n\\r\\t"
                        for char in item["text"]
                    )
                    for item in parameters
                )
            ):
                raise WhatsAppProviderError("invalid_template_payload", retryable=False)
            template: dict[str, Any] = {
                "name": template_name, "language": {"code": template_language},
            }
            if parameters:
                template["components"] = [{"type": "body", "parameters": parameters}]
            payload = {
                "messaging_product": "whatsapp", "recipient_type": "individual",
                "to": recipient_wa_id, "type": "template", "template": template,
            }
        else:
            raise WhatsAppProviderError("unsupported_send_mode", retryable=False)

        url = f"https://graph.facebook.com/{self.api_version}/{credentials.phone_number_id}/messages"
        try:
            response = await self._client.post(
                url,
                headers={
                    "Authorization": "Bearer " + credentials.access_token,
                    "Content-Type": "application/json",
                },
                json=payload,
            )
        except (httpx.TimeoutException, httpx.NetworkError) as exc:
            # The provider may have accepted the send before the connection failed.
            raise WhatsAppProviderError(
                "provider_outcome_unknown", retryable=False, ambiguous=True
            ) from exc
        except httpx.HTTPError as exc:
            raise WhatsAppProviderError(
                "provider_transport_error", retryable=False, ambiguous=True
            ) from exc

        if response.status_code == 429:
            raise WhatsAppProviderError("provider_rate_limited", retryable=True)
        if response.status_code >= 500:
            # A server error can be returned after the provider has accepted work.
            raise WhatsAppProviderError(
                "provider_outcome_unknown", retryable=False, ambiguous=True
            )
        if response.status_code < 200 or response.status_code >= 300:
            raise WhatsAppProviderError("provider_rejected_message", retryable=False)
        try:
            body = response.json()
        except ValueError as exc:
            raise WhatsAppProviderError(
                "provider_response_invalid", retryable=False, ambiguous=True
            ) from exc
        messages = body.get("messages") if isinstance(body, dict) else None
        message_id = (
            messages[0].get("id")
            if isinstance(messages, list) and messages and isinstance(messages[0], dict)
            else None
        )
        if not isinstance(message_id, str) or not re.fullmatch(
            r"[A-Za-z0-9._:-]{1,254}={0,2}", message_id
        ):
            raise WhatsAppProviderError(
                "provider_response_invalid", retryable=False, ambiguous=True
            )
        return WhatsAppProviderReceipt(message_id=message_id)
