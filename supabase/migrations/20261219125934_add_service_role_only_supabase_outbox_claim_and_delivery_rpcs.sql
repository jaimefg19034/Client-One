create or replace function private.claim_automation_events(
 p_limit integer default 1,p_lease_seconds integer default 300,p_max_attempts integer default 5
) returns table(id uuid,tenant_id uuid,event_type text,payload jsonb,attempts integer,locked_at timestamptz)
language plpgsql security definer set search_path=''
as $$
begin
 if p_limit not between 1 and 50 or p_lease_seconds not between 30 and 900 or p_max_attempts not between 1 and 20 then
  raise exception 'invalid outbox claim parameters' using errcode='22023';
 end if;
 update private.automation_events e
 set status='failed',last_error='worker_lease_expired_max_attempts',locked_at=null,updated_at=now()
 where e.status='processing' and e.attempts>=p_max_attempts
  and (e.locked_at is null or e.locked_at<=now()-make_interval(secs=>p_lease_seconds));
 return query
 with candidates as (
  select e.id from private.automation_events e
  where (e.status='pending' and e.available_at<=now())
   or (e.status='processing' and (e.locked_at is null or e.locked_at<=now()-make_interval(secs=>p_lease_seconds)))
  order by e.available_at asc,e.created_at asc
  for update skip locked limit p_limit
 )
 update private.automation_events e
 set status='processing',attempts=e.attempts+1,locked_at=now(),updated_at=now()
 from candidates c where e.id=c.id and e.attempts<p_max_attempts
 returning e.id,e.tenant_id,e.event_type,e.payload,e.attempts,e.locked_at;
end;
$$;

create or replace function private.complete_automation_event(
 p_event_id uuid,p_locked_at timestamptz,p_delivery_ref text default null
) returns boolean language plpgsql security definer set search_path=''
as $$
declare v_count integer;
begin
 update private.automation_events
 set status='delivered',delivery_ref=nullif(left(coalesce(p_delivery_ref,''),160),''),last_error=null,locked_at=null,updated_at=now()
 where id=p_event_id and status='processing' and locked_at=p_locked_at;
 get diagnostics v_count=row_count;
 return v_count=1;
end;
$$;

create or replace function private.fail_automation_event(
 p_event_id uuid,p_locked_at timestamptz,p_error_code text,
 p_retry_delay_seconds integer default 2,p_max_attempts integer default 5
) returns boolean language plpgsql security definer set search_path=''
as $$
declare v_count integer; v_attempts integer; v_status text; v_delay integer;
begin
 if p_retry_delay_seconds not between 0 and 300 or p_max_attempts not between 1 and 20
  or p_error_code is null or p_error_code !~ '^[A-Za-z0-9:_-]{1,120}$' then
  raise exception 'invalid outbox failure parameters' using errcode='22023';
 end if;
 select attempts into v_attempts from private.automation_events
 where id=p_event_id and status='processing' and locked_at=p_locked_at for update;
 if not found then return false; end if;
 v_status:=case when v_attempts>=p_max_attempts then 'failed' else 'pending' end;
 v_delay:=least(p_retry_delay_seconds * (2 ^ greatest(v_attempts-1,0)),300);
 update private.automation_events
 set status=v_status,last_error=p_error_code,locked_at=null,
  available_at=now()+make_interval(secs=>v_delay),updated_at=now()
 where id=p_event_id and status='processing' and locked_at=p_locked_at;
 get diagnostics v_count=row_count;
 return v_count=1;
end;
$$;

revoke all on function private.claim_automation_events(integer,integer,integer) from public,anon,authenticated;
revoke all on function private.complete_automation_event(uuid,timestamptz,text) from public,anon,authenticated;
revoke all on function private.fail_automation_event(uuid,timestamptz,text,integer,integer) from public,anon,authenticated;
grant execute on function private.claim_automation_events(integer,integer,integer) to service_role;
grant execute on function private.complete_automation_event(uuid,timestamptz,text) to service_role;
grant execute on function private.fail_automation_event(uuid,timestamptz,text,integer,integer) to service_role;

create or replace function public.claim_automation_events(
 p_limit integer default 1,p_lease_seconds integer default 300,p_max_attempts integer default 5
) returns table(id uuid,tenant_id uuid,event_type text,payload jsonb,attempts integer,locked_at timestamptz)
language plpgsql security invoker set search_path=''
as $$ begin return query select * from private.claim_automation_events(p_limit,p_lease_seconds,p_max_attempts); end; $$;
create or replace function public.complete_automation_event(
 p_event_id uuid,p_locked_at timestamptz,p_delivery_ref text default null
) returns boolean language plpgsql security invoker set search_path=''
as $$ begin return private.complete_automation_event(p_event_id,p_locked_at,p_delivery_ref); end; $$;
create or replace function public.fail_automation_event(
 p_event_id uuid,p_locked_at timestamptz,p_error_code text,
 p_retry_delay_seconds integer default 2,p_max_attempts integer default 5
) returns boolean language plpgsql security invoker set search_path=''
as $$ begin return private.fail_automation_event(p_event_id,p_locked_at,p_error_code,p_retry_delay_seconds,p_max_attempts); end; $$;

revoke all on function public.claim_automation_events(integer,integer,integer) from public,anon,authenticated;
revoke all on function public.complete_automation_event(uuid,timestamptz,text) from public,anon,authenticated;
revoke all on function public.fail_automation_event(uuid,timestamptz,text,integer,integer) from public,anon,authenticated;
grant execute on function public.claim_automation_events(integer,integer,integer) to service_role;
grant execute on function public.complete_automation_event(uuid,timestamptz,text) to service_role;
grant execute on function public.fail_automation_event(uuid,timestamptz,text,integer,integer) to service_role;