-- Shared, atomic authentication rate limiting for horizontally scaled API instances.
-- The bucket key is a SHA-256 digest; raw emails, IPs and refresh tokens never reach this table.

create index if not exists auth_rate_limit_buckets_updated_at_idx
  on private.auth_rate_limit_buckets(updated_at);

create or replace function public.consume_auth_rate_limit(
  p_bucket_hash text,
  p_limit integer,
  p_window_seconds integer,
  p_block_seconds integer
)
returns jsonb
language plpgsql
security definer
set search_path = ''
as $$
declare
  v_bucket private.auth_rate_limit_buckets%rowtype;
  v_now timestamptz := clock_timestamp();
  v_allowed boolean;
  v_retry integer := 0;
begin
  if p_bucket_hash is null or p_bucket_hash !~ '^[a-f0-9]{64}
    raise exception 'invalid rate limit parameters' using errcode = '22023';
  end if;

  insert into private.auth_rate_limit_buckets (
    bucket_hash, window_started_at, attempts, blocked_until, updated_at
  ) values (p_bucket_hash, v_now, 0, null, v_now)
  on conflict (bucket_hash) do nothing;

  select * into v_bucket
  from private.auth_rate_limit_buckets
  where bucket_hash = p_bucket_hash
  for update;

  if v_bucket.blocked_until is not null and v_bucket.blocked_until > v_now then
    v_allowed := false;
    v_retry := greatest(1, ceil(extract(epoch from (v_bucket.blocked_until - v_now)))::integer);
    return jsonb_build_object('allowed', v_allowed, 'retry_after_seconds', v_retry);
  end if;

  if v_now >= v_bucket.window_started_at + make_interval(secs => p_window_seconds) then
    update private.auth_rate_limit_buckets
    set window_started_at = v_now, attempts = 0, blocked_until = null, updated_at = v_now
    where bucket_hash = p_bucket_hash
    returning * into v_bucket;
  end if;

  v_bucket.attempts := v_bucket.attempts + 1;
  if v_bucket.attempts > p_limit then
    v_allowed := false;
    v_bucket.blocked_until := v_now + make_interval(secs => p_block_seconds);
    v_retry := p_block_seconds;
  else
    v_allowed := true;
    v_bucket.blocked_until := null;
  end if;

  update private.auth_rate_limit_buckets
  set attempts = v_bucket.attempts,
      blocked_until = v_bucket.blocked_until,
      updated_at = v_now
  where bucket_hash = p_bucket_hash;

  -- Opportunistically prune expired keys on a small, deterministic sample of requests.
  if get_byte(decode(substr(p_bucket_hash, 1, 2), 'hex'), 0) % 64 = 0 then
    delete from private.auth_rate_limit_buckets
    where updated_at < v_now - interval '7 days';
  end if;

  return jsonb_build_object('allowed', v_allowed, 'retry_after_seconds', v_retry);
end;
$$;

-- SECURITY DEFINER is necessary to update the private bucket table, but this
-- RPC is deliberately callable only by the backend's service-role secret key.
revoke all on function public.consume_auth_rate_limit(text, integer, integer, integer)
  from public, anon, authenticated;
grant execute on function public.consume_auth_rate_limit(text, integer, integer, integer)
  to service_role;

     or p_limit is null or p_limit < 1 or p_limit > 10000
     or p_window_seconds is null or p_window_seconds < 1 or p_window_seconds > 86400
     or p_block_seconds is null or p_block_seconds < 1 or p_block_seconds > 86400 then
    raise exception 'invalid rate limit parameters' using errcode = '22023';
  end if;

  insert into private.auth_rate_limit_buckets (
    bucket_hash, window_started_at, attempts, blocked_until, updated_at
  ) values (p_bucket_hash, v_now, 0, null, v_now)
  on conflict (bucket_hash) do nothing;

  select * into v_bucket
  from private.auth_rate_limit_buckets
  where bucket_hash = p_bucket_hash
  for update;

  if v_bucket.blocked_until is not null and v_bucket.blocked_until > v_now then
    v_allowed := false;
    v_retry := greatest(1, ceil(extract(epoch from (v_bucket.blocked_until - v_now)))::integer);
    return jsonb_build_object('allowed', v_allowed, 'retry_after_seconds', v_retry);
  end if;

  if v_now >= v_bucket.window_started_at + make_interval(secs => p_window_seconds) then
    update private.auth_rate_limit_buckets
    set window_started_at = v_now, attempts = 0, blocked_until = null, updated_at = v_now
    where bucket_hash = p_bucket_hash
    returning * into v_bucket;
  end if;

  v_bucket.attempts := v_bucket.attempts + 1;
  if v_bucket.attempts > p_limit then
    v_allowed := false;
    v_bucket.blocked_until := v_now + make_interval(secs => p_block_seconds);
    v_retry := p_block_seconds;
  else
    v_allowed := true;
    v_bucket.blocked_until := null;
  end if;

  update private.auth_rate_limit_buckets
  set attempts = v_bucket.attempts,
      blocked_until = v_bucket.blocked_until,
      updated_at = v_now
  where bucket_hash = p_bucket_hash;

  -- Opportunistically prune expired keys on a small, deterministic sample of requests.
  if get_byte(decode(substr(p_bucket_hash, 1, 2), 'hex'), 0) % 64 = 0 then
    delete from private.auth_rate_limit_buckets
    where updated_at < v_now - interval '7 days';
  end if;

  return jsonb_build_object('allowed', v_allowed, 'retry_after_seconds', v_retry);
end;
$$;

-- SECURITY DEFINER is necessary to update the private bucket table, but this
-- RPC is deliberately callable only by the backend's service-role secret key.
revoke all on function public.consume_auth_rate_limit(text, integer, integer, integer)
  from public, anon, authenticated;
grant execute on function public.consume_auth_rate_limit(text, integer, integer, integer)
  to service_role;
