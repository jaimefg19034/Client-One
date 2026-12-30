-- Defense in depth: private operational tables are never directly exposed to tenant clients.
-- No client-facing policies are created. The trusted backend uses service_role (BYPASSRLS),
-- and owner-run SECURITY DEFINER functions continue to operate as postgres.
ALTER TABLE private.livekit_room_bindings ENABLE ROW LEVEL SECURITY;
ALTER TABLE private.livekit_webhook_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE private.agent_api_nonces ENABLE ROW LEVEL SECURITY;
ALTER TABLE private.automation_events ENABLE ROW LEVEL SECURITY;
ALTER TABLE private.auth_rate_limit_buckets ENABLE ROW LEVEL SECURITY;
