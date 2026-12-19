"""Provision short-lived, tenant-bound LiveKit browser sessions.

The caller is authenticated by Client One before this service is invoked. Tenant
and call IDs are never accepted from the browser as LiveKit metadata; the agent
resolves them from the server-side room binding.
"""
from __future__ import annotations

import json
import secrets
from datetime import timedelta
from urllib.parse import urlsplit
from typing import Any, Callable

from app.storage import ClientOneStore


class LiveKitNotConfigured(RuntimeError):
    """Raised when the server is missing LiveKit credentials or agent dispatch name."""


async def start_livekit_session(
    store: ClientOneStore,
    *,
    tenant_id: str,
    agent_name: str,
    livekit_url: str,
    api_key: str,
    api_secret: str,
    api_module: Any | None = None,
    api_client_factory: Callable[[], Any] | None = None,
) -> dict[str, Any]:
    """Create a mapped call, explicitly dispatch its agent, and mint a narrow token.

    The room binding is committed before dispatch, so any webhook or agent process
    can resolve the tenant through trusted server state. The participant token is
    short-lived and grants access to this room only.
    """
    clean_agent = agent_name.strip()
    clean_url = livekit_url.strip()
    if not clean_agent or len(clean_agent.encode("utf-8")) > 256:
        raise ValueError("invalid LiveKit agent name")
    try:
        parsed_url = urlsplit(clean_url)
        hostname = parsed_url.hostname
        # Accessing .port also validates malformed port values.
        _ = parsed_url.port
    except ValueError as exc:
        raise ValueError("LIVEKIT_URL is invalid") from exc
    if (
        parsed_url.scheme not in {"wss", "ws"}
        or not hostname
        or parsed_url.username is not None
        or parsed_url.password is not None
        or parsed_url.query
        or parsed_url.fragment
    ):
        raise ValueError("LIVEKIT_URL must be a valid WebSocket URL without credentials")
    if parsed_url.scheme == "ws" and hostname.lower() not in {
        "localhost", "127.0.0.1", "::1"
    }:
        raise ValueError("LIVEKIT_URL must use wss:// outside localhost")
    if not api_key or not api_secret:
        raise LiveKitNotConfigured("LiveKit server credentials are not configured")

    if api_module is None:
        from livekit import api as api_module  # type: ignore[no-redef]

    room_name = "client-one-" + secrets.token_urlsafe(18)
    participant_identity = "caller-" + secrets.token_urlsafe(12)

    # Sign locally before creating a dispatch. No project secret reaches the client.
    participant_token = (
        api_module.AccessToken(api_key, api_secret)
        .with_identity(participant_identity)
        .with_name("Cliente")
        .with_ttl(timedelta(minutes=10))
        .with_grants(
            api_module.VideoGrants(
                room_join=True,
                room=room_name,
                can_publish=True,
                can_subscribe=True,
                can_publish_data=False,
            )
        )
        .to_jwt()
    )

    call = store.create_livekit_call(tenant_id, room_name=room_name)
    factory = api_client_factory or api_module.LiveKitAPI
    try:
        async with factory() as lkapi:
            await lkapi.agent_dispatch.create_dispatch(
                api_module.CreateAgentDispatchRequest(
                    agent_name=clean_agent,
                    room=room_name,
                    metadata=json.dumps({"schema_version": 1, "room_name": room_name}, separators=(",", ":")),
                )
            )
    except Exception:
        # Keep a truthful failed-call record; never return a token for a dispatch
        # that the provider rejected.
        try:
            store.finish_call(tenant_id, call["id"], outcome="failed")
        except Exception:
            # Preserve the provider error; the call remains visible for support.
            pass
        raise

    return {
        "call_id": call["id"],
        "room_name": room_name,
        "server_url": clean_url,
        "participant_token": participant_token,
        "token_expires_in": 600,
    }


async def start_supabase_livekit_session(
    gateway: Any, *, tenant_id: str, agent_name: str, livekit_url: str,
    api_key: str, api_secret: str, api_module: Any | None = None,
    api_client_factory: Callable[[], Any] | None = None,
) -> dict[str, Any]:
    """Create a room binding in Supabase before explicit agent dispatch."""
    clean_agent = agent_name.strip()
    clean_url = livekit_url.strip()
    if not clean_agent or len(clean_agent.encode("utf-8")) > 256:
        raise ValueError("invalid LiveKit agent name")
    try:
        parsed_url = urlsplit(clean_url)
        hostname = parsed_url.hostname
        _ = parsed_url.port
    except ValueError as exc:
        raise ValueError("LIVEKIT_URL is invalid") from exc
    if (
        parsed_url.scheme not in {"wss", "ws"} or not hostname
        or parsed_url.username is not None or parsed_url.password is not None
        or parsed_url.query or parsed_url.fragment
    ):
        raise ValueError("LIVEKIT_URL must be a valid WebSocket URL without credentials")
    if parsed_url.scheme == "ws" and hostname.lower() not in {"localhost", "127.0.0.1", "::1"}:
        raise ValueError("LIVEKIT_URL must use wss:// outside localhost")
    if not api_key or not api_secret:
        raise LiveKitNotConfigured("LiveKit server credentials are not configured")
    if not getattr(gateway, "service_rpc_ready", False):
        raise LiveKitNotConfigured("Supabase server-side persistence is not configured")

    if api_module is None:
        from livekit import api as api_module  # type: ignore[no-redef]

    room_name = "client-one-" + secrets.token_urlsafe(18)
    participant_identity = "caller-" + secrets.token_urlsafe(12)
    participant_token = (
        api_module.AccessToken(api_key, api_secret)
        .with_identity(participant_identity)
        .with_name("Cliente")
        .with_ttl(timedelta(minutes=10))
        .with_grants(api_module.VideoGrants(
            room_join=True, room=room_name, can_publish=True,
            can_subscribe=True, can_publish_data=False,
        ))
        .to_jwt()
    )
    created = await gateway.service_rpc("client_one_livekit_create_call", {
        "p_tenant_id": tenant_id, "p_room_name": room_name,
    })
    if not isinstance(created, dict) or not created.get("call_id"):
        raise RuntimeError("Supabase did not return a persisted call")

    factory = api_client_factory or api_module.LiveKitAPI
    try:
        async with factory() as lkapi:
            await lkapi.agent_dispatch.create_dispatch(
                api_module.CreateAgentDispatchRequest(
                    agent_name=clean_agent,
                    room=room_name,
                    metadata=json.dumps(
                        {"schema_version": 1, "room_name": room_name},
                        separators=(",", ":"),
                    ),
                )
            )
    except Exception:
        try:
            await gateway.service_rpc("client_one_livekit_finish_call", {
                "p_room_name": room_name, "p_outcome": "failed",
                "p_summary": "No se pudo iniciar el agente de voz.",
            })
        except Exception:
            pass
        raise

    return {
        "call_id": str(created["call_id"]),
        "room_name": room_name,
        "server_url": clean_url,
        "participant_token": participant_token,
        "token_expires_in": 600,
    }
