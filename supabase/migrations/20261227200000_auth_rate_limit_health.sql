-- Read-only readiness probe for the shared authentication rate limiter.
-- It reveals only whether the expected private table exists, not its contents.

create or replace function public.auth_rate_limit_health()
returns boolean
language sql
security definer
set search_path = ''
as $$
  select to_regclass('private.auth_rate_limit_buckets') is not null
     and to_regprocedure('public.consume_auth_rate_limit(text,integer,integer,integer)') is not null;
$$;

revoke all on function public.auth_rate_limit_health() from public, anon, authenticated;
grant execute on function public.auth_rate_limit_health() to service_role;
