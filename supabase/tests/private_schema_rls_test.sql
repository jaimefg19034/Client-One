begin;

select plan(24);

-- Internal operational tables use RLS as defense in depth.
select ok((select relrowsecurity from pg_class where oid='private.livekit_room_bindings'::regclass), 'livekit room bindings enable RLS');
select ok((select relrowsecurity from pg_class where oid='private.livekit_webhook_events'::regclass), 'livekit webhook events enable RLS');
select ok((select relrowsecurity from pg_class where oid='private.agent_api_nonces'::regclass), 'agent API nonces enable RLS');
select ok((select relrowsecurity from pg_class where oid='private.automation_events'::regclass), 'automation events enable RLS');
select ok((select relrowsecurity from pg_class where oid='private.auth_rate_limit_buckets'::regclass), 'auth rate limit buckets enable RLS');
select ok((select relrowsecurity from pg_class where oid='private.whatsapp_webhook_events'::regclass), 'WhatsApp webhook events enable RLS');

-- No tenant-facing role receives direct table access to private operational data.
select ok(not has_table_privilege('anon','private.livekit_room_bindings','SELECT,INSERT,UPDATE,DELETE'), 'anon cannot access livekit room bindings');
select ok(not has_table_privilege('authenticated','private.livekit_room_bindings','SELECT,INSERT,UPDATE,DELETE'), 'authenticated cannot access livekit room bindings');
select ok(not has_table_privilege('anon','private.livekit_webhook_events','SELECT,INSERT,UPDATE,DELETE'), 'anon cannot access livekit webhook events');
select ok(not has_table_privilege('authenticated','private.livekit_webhook_events','SELECT,INSERT,UPDATE,DELETE'), 'authenticated cannot access livekit webhook events');
select ok(not has_table_privilege('anon','private.agent_api_nonces','SELECT,INSERT,UPDATE,DELETE'), 'anon cannot access agent API nonces');
select ok(not has_table_privilege('authenticated','private.agent_api_nonces','SELECT,INSERT,UPDATE,DELETE'), 'authenticated cannot access agent API nonces');
select ok(not has_table_privilege('anon','private.automation_events','SELECT,INSERT,UPDATE,DELETE'), 'anon cannot access automation events');
select ok(not has_table_privilege('authenticated','private.automation_events','SELECT,INSERT,UPDATE,DELETE'), 'authenticated cannot access automation events');
select ok(not has_table_privilege('anon','private.auth_rate_limit_buckets','SELECT,INSERT,UPDATE,DELETE'), 'anon cannot access auth rate limit buckets');
select ok(not has_table_privilege('authenticated','private.auth_rate_limit_buckets','SELECT,INSERT,UPDATE,DELETE'), 'authenticated cannot access auth rate limit buckets');
select ok(not has_table_privilege('anon','private.whatsapp_webhook_events','SELECT,INSERT,UPDATE,DELETE'), 'anon cannot access WhatsApp webhook events');
select ok(not has_table_privilege('authenticated','private.whatsapp_webhook_events','SELECT,INSERT,UPDATE,DELETE'), 'authenticated cannot access WhatsApp webhook events');

-- Trusted backend role retains required table privileges.
select ok(has_table_privilege('service_role','private.livekit_room_bindings','SELECT,INSERT,UPDATE,DELETE'), 'service role can operate livekit room bindings');
select ok(has_table_privilege('service_role','private.livekit_webhook_events','SELECT,INSERT,UPDATE,DELETE'), 'service role can operate livekit webhook events');
select ok(has_table_privilege('service_role','private.agent_api_nonces','SELECT,INSERT,UPDATE,DELETE'), 'service role can operate agent API nonces');
select ok(has_table_privilege('service_role','private.automation_events','SELECT,INSERT,UPDATE,DELETE'), 'service role can operate automation events');
select ok(has_table_privilege('service_role','private.auth_rate_limit_buckets','SELECT,INSERT,UPDATE,DELETE'), 'service role can operate auth rate limit buckets');
select ok(has_table_privilege('service_role','private.whatsapp_webhook_events','SELECT,INSERT,UPDATE,DELETE'), 'service role can operate WhatsApp webhook events');

select * from finish();
rollback;
