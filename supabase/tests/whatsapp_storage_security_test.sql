begin;

select plan(21);

-- The three Data API tables and the private event ledger all enforce RLS.
select ok((select relrowsecurity from pg_class where oid='public.whatsapp_phone_bindings'::regclass), 'phone bindings enable RLS');
select ok((select relrowsecurity from pg_class where oid='public.whatsapp_conversations'::regclass), 'conversations enable RLS');
select ok((select relrowsecurity from pg_class where oid='public.whatsapp_messages'::regclass), 'messages enable RLS');
select ok((select relrowsecurity from pg_class where oid='private.whatsapp_webhook_events'::regclass), 'private webhook events enable RLS');

-- Authenticated users can read through membership policies, but cannot write.
select ok(has_table_privilege('authenticated','public.whatsapp_phone_bindings','SELECT'), 'authenticated can select phone bindings');
select ok(has_table_privilege('authenticated','public.whatsapp_conversations','SELECT'), 'authenticated can select conversations');
select ok(has_table_privilege('authenticated','public.whatsapp_messages','SELECT'), 'authenticated can select messages');
select ok(not has_table_privilege('authenticated','public.whatsapp_phone_bindings','INSERT,UPDATE,DELETE'), 'authenticated cannot write phone bindings');
select ok(not has_table_privilege('authenticated','public.whatsapp_conversations','INSERT,UPDATE,DELETE'), 'authenticated cannot write conversations');
select ok(not has_table_privilege('authenticated','public.whatsapp_messages','INSERT,UPDATE,DELETE'), 'authenticated cannot write messages');

-- Anonymous clients have no access; the internal event ledger is server-only.
select ok(not has_table_privilege('anon','public.whatsapp_phone_bindings','SELECT'), 'anon cannot read phone bindings');
select ok(not has_table_privilege('anon','public.whatsapp_conversations','SELECT'), 'anon cannot read conversations');
select ok(not has_table_privilege('anon','public.whatsapp_messages','SELECT'), 'anon cannot read messages');
select ok(not has_table_privilege('authenticated','private.whatsapp_webhook_events','SELECT'), 'authenticated cannot read webhook ledger');
select ok(not has_table_privilege('anon','private.whatsapp_webhook_events','SELECT'), 'anon cannot read webhook ledger');

-- Only service_role may execute either public RPC or the private implementation.
select ok(has_function_privilege('service_role','public.client_one_whatsapp_ingest_inbound(text,text,text,bigint,text,text,text,text,text)','EXECUTE'), 'service_role can execute inbound RPC');
select ok(not has_function_privilege('authenticated','public.client_one_whatsapp_ingest_inbound(text,text,text,bigint,text,text,text,text,text)','EXECUTE'), 'authenticated cannot execute inbound RPC');
select ok(not has_function_privilege('anon','public.client_one_whatsapp_ingest_inbound(text,text,text,bigint,text,text,text,text,text)','EXECUTE'), 'anon cannot execute inbound RPC');
select ok(has_function_privilege('service_role','public.client_one_whatsapp_apply_delivery_status(text,text,text,bigint,text,integer)','EXECUTE'), 'service_role can execute delivery RPC');
select ok(not has_function_privilege('authenticated','public.client_one_whatsapp_apply_delivery_status(text,text,text,bigint,text,integer)','EXECUTE'), 'authenticated cannot execute delivery RPC');
select ok(not has_function_privilege('anon','public.client_one_whatsapp_apply_delivery_status(text,text,text,bigint,text,integer)','EXECUTE'), 'anon cannot execute delivery RPC');

select * from finish();
rollback;
