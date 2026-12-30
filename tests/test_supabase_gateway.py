import asyncio
import httpx
import pytest

from app.supabase_gateway import (
    SupabaseAuthError,
    SupabaseGateway,
    SupabaseNotConfigured,
    SupabaseSettings,
)


def test_settings_are_optional_but_complete_and_public_only(monkeypatch):
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_PUBLISHABLE_KEY", raising=False)
    assert SupabaseSettings.from_env() is None

    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    with pytest.raises(SupabaseNotConfigured):
        SupabaseSettings.from_env()

    monkeypatch.setenv("SUPABASE_PUBLISHABLE_KEY", "sb_secret_do_not_use_this_key")
    with pytest.raises(SupabaseNotConfigured):
        SupabaseSettings.from_env()


def test_settings_reject_non_https_and_url_credentials(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "http://example.supabase.co")
    monkeypatch.setenv("SUPABASE_PUBLISHABLE_KEY", "sb_publishable_" + "x" * 30)
    with pytest.raises(SupabaseNotConfigured):
        SupabaseSettings.from_env()

    monkeypatch.setenv("SUPABASE_URL", "https://user:pass@example.supabase.co")
    with pytest.raises(SupabaseNotConfigured):
        SupabaseSettings.from_env()


def test_sign_in_uses_publishable_key_and_returns_session():
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        seen["headers"] = request.headers
        seen["body"] = request.read().decode()
        return httpx.Response(200, json={
            "access_token": "access",
            "refresh_token": "refresh",
            "expires_in": 3600,
            "token_type": "bearer",
            "user": {"id": "user-1", "email": "person@example.com"},
        })

    async def run():
        client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        gateway = SupabaseGateway(
            SupabaseSettings("https://example.supabase.co", "sb_publishable_" + "x" * 30),
            client,
        )
        result = await gateway.sign_in("person@example.com", "long-password")
        await client.aclose()
        return result

    result = asyncio.run(run())
    assert result["access_token"] == "access"
    assert seen["url"].endswith("/auth/v1/token?grant_type=password")
    assert seen["headers"]["apikey"].startswith("sb_publishable_")
    assert "service_role" not in seen["headers"]["apikey"]


def test_signup_uses_only_configured_confirmation_redirect():
    seen = {}

    def handler(request):
        seen["body"] = request.read().decode()
        seen["url"] = str(request.url)
        return httpx.Response(200, json={"id": "user-1", "email": "person@example.com"})

    async def run():
        client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        gateway = SupabaseGateway(
            SupabaseSettings(
                "https://example.supabase.co",
                "sb_publishable_" + "x" * 30,
                "https://app.example.com",
            ),
            client,
        )
        await gateway.sign_up("person@example.com", "long-password")
        await client.aclose()

    asyncio.run(run())
    assert '"email":"person@example.com"' in seen["body"]
    assert "redirect_to=https%3A%2F%2Fapp.example.com%2Fauth%2Fconfirm" in seen["url"]


def test_recover_uses_redirect_query_parameter():
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        seen["body"] = request.read().decode()
        return httpx.Response(200, json={})

    async def run():
        client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        gateway = SupabaseGateway(
            SupabaseSettings("https://example.supabase.co", "sb_publishable_" + "x" * 30, "https://app.example.com"),
            client,
        )
        await gateway.recover("person@example.com")
        await client.aclose()

    asyncio.run(run())
    assert "/auth/v1/recover?redirect_to=https%3A%2F%2Fapp.example.com%2Fauth%2F" in seen["url"]
    assert '"email":"person@example.com"' in seen["body"]


def test_provider_errors_are_sanitized_and_keep_status():
    def handler(request):
        return httpx.Response(401, json={"message": "sensitive provider detail", "email": "private@example.com"})

    async def run():
        client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        gateway = SupabaseGateway(
            SupabaseSettings("https://example.supabase.co", "sb_publishable_" + "x" * 30),
            client,
        )
        try:
            await gateway.get_user("bad-token")
        except SupabaseAuthError as exc:
            assert exc.status_code == 401
            assert "sensitive" not in str(exc)
            assert "private@example.com" not in str(exc)
        else:
            raise AssertionError("expected provider error")
        await client.aclose()

    asyncio.run(run())


def test_organization_rpc_forwards_user_token_and_never_service_role():
    seen = {}

    def handler(request):
        seen["authorization"] = request.headers.get("authorization")
        seen["apikey"] = request.headers.get("apikey")
        seen["body"] = request.read().decode()
        return httpx.Response(200, json=[{
            "id": "tenant-1", "name": "Acme", "slug": "acme", "role": "owner"
        }])

    async def run():
        client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        gateway = SupabaseGateway(
            SupabaseSettings("https://example.supabase.co", "sb_publishable_" + "x" * 30),
            client,
        )
        result = await gateway.create_organization(
            "user-jwt", name="Acme", slug="acme", sector="services", timezone="Europe/Madrid"
        )
        await client.aclose()
        return result

    result = asyncio.run(run())
    assert result["role"] == "owner"
    assert seen["authorization"] == "Bearer user-jwt"
    assert seen["apikey"].startswith("sb_publishable_")
    assert '"p_name":"Acme"' in seen["body"]



def test_concurrent_user_verification_is_coalesced():
    calls = {"count": 0}

    def handler(request):
        calls["count"] += 1
        return httpx.Response(200, json={"id": "user-1", "email": "person@example.com"})

    async def run():
        client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        gateway = SupabaseGateway(
            SupabaseSettings("https://example.supabase.co", "sb_publishable_" + "x" * 30),
            client,
        )
        users = await asyncio.gather(
            gateway.get_user("same-token"),
            gateway.get_user("same-token"),
            gateway.get_user("same-token"),
        )
        await client.aclose()
        return users

    users = asyncio.run(run())
    assert calls["count"] == 1
    assert all(user["id"] == "user-1" for user in users)


def test_cancelled_user_waiter_does_not_cancel_shared_verification():
    async def run():
        gateway = SupabaseGateway(
            SupabaseSettings("https://example.supabase.co", "sb_publishable_" + "x" * 30),
            httpx.AsyncClient(transport=httpx.MockTransport(
                lambda request: httpx.Response(200, json={})
            )),
        )
        started = asyncio.Event()
        release = asyncio.Event()
        calls = {"count": 0}

        async def delayed_load(_token):
            calls["count"] += 1
            started.set()
            await release.wait()
            return {"id": "user-1", "email": "person@example.com"}

        gateway._load_user = delayed_load
        first = asyncio.create_task(gateway.get_user("shared-token"))
        await started.wait()
        first.cancel()
        with pytest.raises(asyncio.CancelledError):
            await first

        # The cancelled waiter must not cancel the shared provider request.
        key = __import__("hashlib").sha256(b"shared-token").hexdigest()
        shared = gateway._user_inflight[key]
        assert not shared.cancelled()
        release.set()
        assert await gateway.get_user("shared-token") == {
            "id": "user-1", "email": "person@example.com"
        }
        await asyncio.sleep(0)
        assert key not in gateway._user_inflight
        assert calls["count"] == 1
        await gateway._client.aclose()

    asyncio.run(run())



def test_membership_mutations_forward_user_jwt_through_allowlisted_rest_methods():
    seen = []

    def handler(request):
        seen.append({
            "method": request.method,
            "path": request.url.path,
            "authorization": request.headers.get("authorization"),
            "apikey": request.headers.get("apikey"),
            "body": request.read().decode(),
        })
        return httpx.Response(200, json=[{"user_id": "member-1", "role": "operator"}])

    async def run():
        client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        gateway = SupabaseGateway(
            SupabaseSettings("https://example.supabase.co", "sb_publishable_" + "x" * 30),
            client,
        )
        try:
            updated = await gateway.rest_update(
                "member-jwt", "memberships",
                {"tenant_id": "eq.tenant-1", "user_id": "eq.member-1"},
                {"role": "operator"},
            )
            removed = await gateway.rest_delete(
                "member-jwt", "memberships",
                {"tenant_id": "eq.tenant-1", "user_id": "eq.member-1"},
            )
            return updated, removed
        finally:
            await client.aclose()

    updated, removed = asyncio.run(run())
    assert updated[0]["role"] == "operator"
    assert removed[0]["user_id"] == "member-1"
    assert [item["method"] for item in seen] == ["PATCH", "DELETE"]
    assert all(item["path"] == "/rest/v1/memberships" for item in seen)
    assert all(item["authorization"] == "Bearer member-jwt" for item in seen)
    assert all(item["apikey"].startswith("sb_publishable_") for item in seen)
    assert '"role":"operator"' in seen[0]["body"]

def test_email_validator_rejects_bad_addresses():
    from app.supabase_gateway import valid_email

    assert valid_email("person@example.com")
    assert valid_email("first.last+client@example.co.uk")
    assert not valid_email("no-at-symbol")
    assert not valid_email("person..double@example.com")
    assert not valid_email("person@example")


def test_server_only_rpc_uses_secret_key_only_in_apikey_header():
    seen = {}

    def handler(request):
        seen["authorization"] = request.headers.get("authorization")
        seen["apikey"] = request.headers.get("apikey")
        seen["url"] = str(request.url)
        seen["body"] = request.read().decode()
        return httpx.Response(200, json={"call_id": "call-1", "room_name": "room-1"})

    async def run():
        client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        gateway = SupabaseGateway(
            SupabaseSettings(
                "https://example.supabase.co",
                "sb_publishable_" + "p" * 30,
                secret_key="sb_secret_" + "s" * 40,
            ),
            client,
        )
        result = await gateway.service_rpc(
            "client_one_livekit_create_call",
            {"p_tenant_id": "tenant-1", "p_room_name": "room-1"},
        )
        await client.aclose()
        return result

    result = asyncio.run(run())
    assert result["call_id"] == "call-1"
    assert seen["url"].endswith("/rest/v1/rpc/client_one_livekit_create_call")
    assert seen["apikey"].startswith("sb_secret_")
    assert seen["authorization"] is None
    assert '"p_room_name":"room-1"' in seen["body"]


def test_server_only_rpc_fails_closed_without_secret_key():
    async def run():
        client = httpx.AsyncClient(transport=httpx.MockTransport(
            lambda request: httpx.Response(200, json={})
        ))
        gateway = SupabaseGateway(
            SupabaseSettings("https://example.supabase.co", "sb_publishable_" + "p" * 30),
            client,
        )
        try:
            await gateway.service_rpc("client_one_livekit_get_context", {"p_room_name": "x"})
        finally:
            await client.aclose()

    with pytest.raises(SupabaseNotConfigured):
        asyncio.run(run())


def test_settings_accept_optional_server_secret_but_reject_wrong_key_type(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_PUBLISHABLE_KEY", "sb_publishable_" + "p" * 30)
    monkeypatch.setenv("SUPABASE_SECRET_KEY", "sb_secret_" + "s" * 40)
    settings = SupabaseSettings.from_env()
    assert settings is not None
    assert settings.secret_key == "sb_secret_" + "s" * 40

    monkeypatch.setenv("SUPABASE_SECRET_KEY", "sb_publishable_" + "p" * 30)
    with pytest.raises(SupabaseNotConfigured):
        SupabaseSettings.from_env()


def test_internal_service_select_uses_secret_key_and_table_allowlist():
    seen = {}

    def handler(request):
        seen["authorization"] = request.headers.get("authorization")
        seen["apikey"] = request.headers.get("apikey")
        seen["url"] = str(request.url)
        return httpx.Response(200, json=[{"id": "service-1"}])

    async def run():
        client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        gateway = SupabaseGateway(
            SupabaseSettings(
                "https://example.supabase.co",
                "sb_publishable_" + "p" * 30,
                secret_key="sb_secret_" + "s" * 40,
            ),
            client,
        )
        result = await gateway.service_select("service_catalog", {
            "select": "id", "tenant_id": "eq.tenant-1",
        })
        await client.aclose()
        return result

    assert asyncio.run(run()) == [{"id": "service-1"}]
    assert seen["authorization"] is None
    assert seen["apikey"].startswith("sb_secret_")
    assert "/rest/v1/service_catalog?" in seen["url"]


def test_internal_service_select_rejects_non_allowlisted_table():
    async def run():
        client = httpx.AsyncClient(transport=httpx.MockTransport(
            lambda request: httpx.Response(200, json=[])
        ))
        gateway = SupabaseGateway(
            SupabaseSettings(
                "https://example.supabase.co",
                "sb_publishable_" + "p" * 30,
                secret_key="sb_secret_" + "s" * 40,
            ),
            client,
        )
        try:
            await gateway.service_select("memberships", {"select": "*"})
        finally:
            await client.aclose()

    with pytest.raises(SupabaseNotConfigured):
        asyncio.run(run())


def test_password_recovery_redirects_to_single_page_app_root():
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        return httpx.Response(200, json={})

    async def run():
        client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        gateway = SupabaseGateway(
            SupabaseSettings(
                "https://example.supabase.co",
                "sb_publishable_" + "p" * 30,
                app_url="https://example.github.io/Client-One",
            ),
            client,
        )
        await gateway.recover("user@example.com")
        await client.aclose()

    asyncio.run(run())
    assert "redirect_to=https%3A%2F%2Fexample.github.io%2FClient-One%2Fauth%2F" in seen["url"]
    assert "/auth/reset-password" not in seen["url"]


def test_ping_checks_supabase_postgrest_gateway():
    seen = {}

    def handler(request):
        seen["method"] = request.method
        seen["url"] = str(request.url)
        seen["apikey"] = request.headers.get("apikey")
        return httpx.Response(200, json={"openapi": "3.0.0"})

    async def run():
        client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        gateway = SupabaseGateway(
            SupabaseSettings("https://example.supabase.co", "sb_publishable_" + "p" * 30),
            client,
        )
        try:
            assert await gateway.ping() is True
        finally:
            await client.aclose()

    asyncio.run(run())
    assert seen["method"] == "GET"
    assert seen["url"].endswith("/rest/v1/")
    assert seen["apikey"].startswith("sb_publishable_")

def test_authenticated_rest_select_allows_call_tool_events_with_user_jwt():
    seen = {}

    def handler(request):
        seen["method"] = request.method
        seen["path"] = request.url.path
        seen["authorization"] = request.headers.get("authorization")
        seen["apikey"] = request.headers.get("apikey")
        seen["query"] = dict(request.url.params)
        return httpx.Response(200, json=[{"id": "tool-1", "tool_name": "lookup_contact"}])

    async def run():
        client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        gateway = SupabaseGateway(
            SupabaseSettings("https://example.supabase.co", "sb_publishable_" + "p" * 30),
            client,
        )
        try:
            return await gateway.rest_select("user-jwt", "livekit_tool_events", {
                "select": "id,tool_name,outcome,created_at",
                "tenant_id": "eq.tenant-1",
                "call_id": "eq.call-1",
                "limit": "50",
            })
        finally:
            await client.aclose()

    assert asyncio.run(run()) == [{"id": "tool-1", "tool_name": "lookup_contact"}]
    assert seen["method"] == "GET"
    assert seen["path"] == "/rest/v1/livekit_tool_events"
    assert seen["authorization"] == "Bearer user-jwt"
    assert seen["apikey"].startswith("sb_publishable_")
    assert seen["query"]["tenant_id"] == "eq.tenant-1"
    assert seen["query"]["call_id"] == "eq.call-1"



def test_shared_auth_rate_limit_uses_server_only_rpc_and_hash():
    seen = {}

    def handler(request):
        seen["authorization"] = request.headers.get("authorization")
        seen["apikey"] = request.headers.get("apikey")
        seen["url"] = str(request.url)
        seen["body"] = request.read().decode()
        return httpx.Response(200, json={"allowed": False, "retry_after_seconds": 120})

    async def run():
        client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        gateway = SupabaseGateway(
            SupabaseSettings(
                "https://example.supabase.co",
                "sb_publishable_" + "p" * 30,
                secret_key="sb_secret_" + "s" * 40,
            ),
            client,
        )
        try:
            return await gateway.consume_auth_rate_limit(
                "a" * 64, limit=8, window_seconds=900, block_seconds=120
            )
        finally:
            await client.aclose()

    result = asyncio.run(run())
    assert result == {"allowed": False, "retry_after_seconds": 120}
    assert seen["url"].endswith("/rest/v1/rpc/consume_auth_rate_limit")
    assert seen["apikey"].startswith("sb_secret_")
    assert seen["authorization"] is None
    assert '"p_bucket_hash":"' + "a" * 64 + '"' in seen["body"]
    assert '"p_limit":8' in seen["body"]


def test_shared_auth_rate_limit_fails_closed_without_secret_key():
    async def run():
        gateway = SupabaseGateway(
            SupabaseSettings("https://example.supabase.co", "sb_publishable_" + "p" * 30),
            httpx.AsyncClient(transport=httpx.MockTransport(
                lambda request: httpx.Response(200, json={})
            )),
        )
        try:
            with pytest.raises(SupabaseNotConfigured):
                await gateway.consume_auth_rate_limit(
                    "b" * 64, limit=8, window_seconds=900, block_seconds=120
                )
        finally:
            await gateway._client.aclose()

    asyncio.run(run())



def test_auth_rate_limit_readiness_uses_server_only_health_rpc():
    seen = {}

    def handler(request):
        seen["path"] = request.url.path
        seen["authorization"] = request.headers.get("authorization")
        seen["apikey"] = request.headers.get("apikey")
        seen["body"] = request.read().decode()
        return httpx.Response(200, json=True)

    async def run():
        client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        gateway = SupabaseGateway(
            SupabaseSettings(
                "https://example.supabase.co",
                "sb_publishable_" + "p" * 30,
                secret_key="sb_secret_" + "s" * 40,
            ),
            client,
        )
        try:
            return await gateway.check_auth_rate_limit_ready()
        finally:
            await client.aclose()

    assert asyncio.run(run()) is True
    assert seen["path"].endswith("/rest/v1/rpc/auth_rate_limit_health")
    assert seen["apikey"].startswith("sb_secret_")
    assert seen["authorization"] is None
    assert seen["body"] == "{}"
