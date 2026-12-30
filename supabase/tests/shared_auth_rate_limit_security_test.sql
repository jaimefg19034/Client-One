begin;

select plan(9);

select ok((select relrowsecurity from pg_class where oid='private.auth_rate_limit_buckets'::regclass), 'auth rate-limit buckets enable RLS');
select ok(not has_table_privilege('anon','private.auth_rate_limit_buckets','SELECT,INSERT,UPDATE,DELETE'), 'anon cannot access rate-limit buckets');
select ok(not has_table_privilege('authenticated','private.auth_rate_limit_buckets','SELECT,INSERT,UPDATE,DELETE'), 'authenticated cannot access rate-limit buckets');
select ok(has_table_privilege('service_role','private.auth_rate_limit_buckets','SELECT,INSERT,UPDATE,DELETE'), 'service role can operate rate-limit buckets');

select ok(has_function_privilege('service_role','public.consume_auth_rate_limit(text,integer,integer,integer)','EXECUTE'), 'service role can consume shared auth limits');
select ok(position('p_limit is null' in lower(pg_get_functiondef('public.consume_auth_rate_limit(text,integer,integer,integer)'::regprocedure))) > 0, 'shared auth RPC rejects null limits');
select ok(not has_function_privilege('authenticated','public.consume_auth_rate_limit(text,integer,integer,integer)','EXECUTE'), 'authenticated cannot consume shared auth limits');
select ok(not has_function_privilege('anon','public.consume_auth_rate_limit(text,integer,integer,integer)','EXECUTE'), 'anon cannot consume shared auth limits');
select ok(has_function_privilege('service_role','public.auth_rate_limit_health()','EXECUTE')
  and not has_function_privilege('authenticated','public.auth_rate_limit_health()','EXECUTE')
  and not has_function_privilege('anon','public.auth_rate_limit_health()','EXECUTE'),
  'only service role can execute the readiness probe');

select * from finish();
rollback;
