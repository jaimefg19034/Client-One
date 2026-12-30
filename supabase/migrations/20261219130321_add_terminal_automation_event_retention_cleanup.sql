create index if not exists automation_events_terminal_updated_idx
on private.automation_events(updated_at)
where status in ('delivered','failed');

create or replace function private.purge_automation_events(p_retention_days integer default 90)
returns integer language plpgsql security definer set search_path=''
as $$
declare v_count integer;
begin
 if p_retention_days not between 30 and 365 then raise exception 'retention days must be between 30 and 365' using errcode='22023'; end if;
 delete from private.automation_events
 where status in ('delivered','failed') and updated_at<now()-make_interval(days=>p_retention_days);
 get diagnostics v_count=row_count;
 return v_count;
end;
$$;
revoke all on function private.purge_automation_events(integer) from public,anon,authenticated;
grant execute on function private.purge_automation_events(integer) to service_role;

create or replace function public.purge_automation_events(p_retention_days integer default 90)
returns integer language plpgsql security invoker set search_path=''
as $$ begin return private.purge_automation_events(p_retention_days); end; $$;
revoke all on function public.purge_automation_events(integer) from public,anon,authenticated;
grant execute on function public.purge_automation_events(integer) to service_role;