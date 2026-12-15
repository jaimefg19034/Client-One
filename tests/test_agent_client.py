from __future__ import annotations

import hashlib
import hmac
import json

import httpx
import pytest

from app.agent_client import AgentApiClient, AgentApiError


SECRET = "worker-shared-secret-with-at-least-32-bytes"


def test_worker_client_signs_exact_body_and_calls_context_endpoint():
    async def handler(request: httpx.Request) -> httpx.Response:
        body = await request.aread()
        timestamp = request.headers["X-Client-One-Timestamp"]
        nonce = request.headers["X-Client-One-Nonce"]
        signature = request.headers["X-Client-One-Signature"]
        canonical = "\\n".join((
            "GET",
            request.url.path,
            timestamp,
            nonce,
            hashlib.sha256(body).hexdigest(),
        ))
        expected = hmac.new(
            SECRET.encode(), canonical.encode(), hashlib.sha256
        ).hexdigest()
        assert hmac.compare_digest(signature, expected)
        assert len(nonce) >= 20
        return httpx.Response(200, json={"business_name": "ClimaNova"})

    async def run():
        client = AgentApiClient(
            "https://api.example.test",
            SECRET,
            transport=httpx.MockTransport(handler),
        )
        return await client.get_business_context(room_name="trusted-room_123")

    import asyncio
    result = asyncio.run(run())
    assert result == {"business_name": "ClimaNova"}


def test_worker_client_signs_compact_json_body_exactly():
    async def handler(request: httpx.Request) -> httpx.Response:
        body = await request.aread()
        assert json.loads(body)["description"] == "La máquina no enfría"
        timestamp = request.headers["X-Client-One-Timestamp"]
        nonce = request.headers["X-Client-One-Nonce"]
        canonical = "\\n".join((
            "POST",
            request.url.path,
            timestamp,
            nonce,
            hashlib.sha256(body).hexdigest(),
        ))
        expected = hmac.new(
            SECRET.encode(), canonical.encode(), hashlib.sha256
        ).hexdigest()
        assert hmac.compare_digest(
            request.headers["X-Client-One-Signature"], expected
        )
        return httpx.Response(201, json={"created": True, "request_id": "req-1"})

    async def run():
        client = AgentApiClient(
            "https://api.example.test",
            SECRET,
            transport=httpx.MockTransport(handler),
        )
        return await client.create_service_request(
            room_name="trusted-room",
            operation_id="tool-call-001",
            category="averia",
            description="La máquina no enfría",
            urgency="high",
        )

    import asyncio
    result = asyncio.run(run())
    assert result["request_id"] == "req-1"


def test_worker_client_rejects_weak_secret_and_insecure_remote_url():
    with pytest.raises(ValueError, match="32 bytes"):
        AgentApiClient("https://api.example.test", "short")
    with pytest.raises(ValueError, match="HTTPS"):
        AgentApiClient("http://api.example.test", SECRET)
    # Plain HTTP remains available for local development only.
    AgentApiClient("http://localhost:8000", SECRET)


def test_worker_client_does_not_expose_provider_error_body():
    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, text="internal secret details")

    async def run():
        client = AgentApiClient(
            "https://api.example.test",
            SECRET,
            transport=httpx.MockTransport(handler),
        )
        await client.get_business_context(room_name="trusted-room")

    import asyncio
    with pytest.raises(AgentApiError) as error:
        asyncio.run(run())
    assert "internal secret details" not in str(error.value)
