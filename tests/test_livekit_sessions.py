from __future__ import annotations

from types import SimpleNamespace
import asyncio
import json

import pytest

from app.livekit_sessions import start_livekit_session


class FakeToken:
    def __init__(self, key, secret):
        assert key == "test-key"
        assert secret == "test-secret"
        self.grants = None

    def with_identity(self, value):
        self.identity = value
        return self

    def with_name(self, value):
        self.name = value
        return self

    def with_ttl(self, value):
        self.ttl = value
        return self

    def with_grants(self, value):
        self.grants = value
        return self

    def to_jwt(self):
        assert self.grants.room_join is True
        assert self.grants.room.startswith("client-one-")
        assert self.grants.can_publish_data is False
        return "signed-short-lived-token"


class FakeStore:
    def __init__(self):
        self.created = []
        self.finished = []

    def create_livekit_call(self, tenant_id, *, room_name):
        item = {"id": "call-123", "tenant_id": tenant_id, "livekit_room_id": room_name}
        self.created.append(item)
        return item

    def finish_call(self, tenant_id, call_id, *, outcome):
        self.finished.append((tenant_id, call_id, outcome))


class FakeDispatch:
    def __init__(self, should_fail=False):
        self.should_fail = should_fail
        self.requests = []

    async def create_dispatch(self, request):
        self.requests.append(request)
        if self.should_fail:
            raise RuntimeError("provider unavailable")
        return {"id": "dispatch-1"}


class FakeApiClient:
    def __init__(self, dispatch):
        self.agent_dispatch = dispatch

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        return None


def fake_api():
    class VideoGrants:
        def __init__(self, **kwargs):
            self.__dict__.update(kwargs)

    class CreateAgentDispatchRequest:
        def __init__(self, **kwargs):
            self.__dict__.update(kwargs)

    return SimpleNamespace(
        AccessToken=FakeToken,
        VideoGrants=VideoGrants,
        CreateAgentDispatchRequest=CreateAgentDispatchRequest,
    )


def test_session_maps_call_before_explicit_dispatch_and_returns_scoped_token():
    store = FakeStore()
    dispatch = FakeDispatch()
    api = fake_api()

    result = asyncio.run(start_livekit_session(
        store,
        tenant_id="tenant-a",
        agent_name="client-one-agent",
        livekit_url="wss://example.livekit.cloud",
        api_key="test-key",
        api_secret="test-secret",
        api_module=api,
        api_client_factory=lambda: FakeApiClient(dispatch),
    ))

    assert result["call_id"] == "call-123"
    assert result["participant_token"] == "signed-short-lived-token"
    assert result["token_expires_in"] == 600
    assert store.created[0]["livekit_room_id"] == result["room_name"]
    assert dispatch.requests[0].room == result["room_name"]
    assert dispatch.requests[0].agent_name == "client-one-agent"
    metadata = json.loads(dispatch.requests[0].metadata)
    assert metadata == {"schema_version": 1, "room_name": result["room_name"]}
    assert "tenant-a" not in dispatch.requests[0].metadata


def test_failed_dispatch_marks_call_failed_and_returns_no_token():
    store = FakeStore()
    dispatch = FakeDispatch(should_fail=True)

    with pytest.raises(RuntimeError, match="provider unavailable"):
        asyncio.run(start_livekit_session(
            store,
            tenant_id="tenant-a",
            agent_name="client-one-agent",
            livekit_url="wss://example.livekit.cloud",
            api_key="test-key",
            api_secret="test-secret",
            api_module=fake_api(),
            api_client_factory=lambda: FakeApiClient(dispatch),
        ))

    assert store.finished == [("tenant-a", "call-123", "failed")]


def test_invalid_configuration_fails_before_creating_call():
    store = FakeStore()
    with pytest.raises(ValueError, match="agent name"):
        asyncio.run(start_livekit_session(
            store,
            tenant_id="tenant-a",
            agent_name=" ",
            livekit_url="wss://example.livekit.cloud",
            api_key="test-key",
            api_secret="test-secret",
            api_module=fake_api(),
        ))
    assert store.created == []



def test_insecure_websocket_is_rejected_outside_localhost():
    store = FakeStore()
    with pytest.raises(ValueError, match="wss"):
        asyncio.run(start_livekit_session(
            store,
            tenant_id="tenant-a",
            agent_name="client-one-agent",
            livekit_url="ws://voice.example.com",
            api_key="test-key",
            api_secret="test-secret",
            api_module=fake_api(),
        ))
    assert store.created == []


def test_malformed_or_credential_bearing_websocket_url_is_rejected():
    store = FakeStore()
    for url in (
        "wss://",
        "wss://user:password@example.com",
        "wss://example.com:invalid",
        "https://example.com",
    ):
        with pytest.raises(ValueError, match="LIVEKIT_URL"):
            asyncio.run(start_livekit_session(
                store,
                tenant_id="tenant-a",
                agent_name="client-one-agent",
                livekit_url=url,
                api_key="test-key",
                api_secret="test-secret",
                api_module=fake_api(),
            ))
    assert store.created == []



def test_localhost_may_use_plain_websocket_for_development():
    store = FakeStore()
    result = asyncio.run(start_livekit_session(
        store,
        tenant_id="tenant-a",
        agent_name="client-one-agent",
        livekit_url="ws://localhost:7880",
        api_key="test-key",
        api_secret="test-secret",
        api_module=fake_api(),
        api_client_factory=lambda: FakeApiClient(FakeDispatch()),
    ))
    assert result["server_url"] == "ws://localhost:7880"
