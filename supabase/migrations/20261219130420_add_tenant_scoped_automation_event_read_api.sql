create or replace function private.list_automation_events(
 p_tenant_id uuid,p_limit integer default 50
) returns table(
 id uuid,event_type text,status text,attempts integer,last_error text,
 available_at timestamptz,created_at timestamptz,updated_at timestamptz
) language plpgsql security definer set search_path=''
as $$
begin
 if auth.uid() is null or not private.is_org_member(p_tenant_id) then
  raise exception 'organization not found' using errcode='P0002';
 end if;
 if p_limit not between 1 and 100 then raise exception 'limit must be between 1 and 100' using errcode='22023'; end if;
 return query
 select e.id,e.event_type,e.status,e.attempts,e.last_error,e.available_at,e.created_at,e.updated_at
 from private.automation_events e where e.tenant_id=p_tenant_id
 order by e.created_at desc limit p_limit;
end;
$$;
revoke all on function private.list_automation_events(uuid,integer) from public,anon;
grant execute on function private.list_automation_events(uuid,integer) to authenticated;

create or replace function public.get_automation_events(
 p_tenant_id uuid,p_limit integer default 50
) returns table(
 id uuid,event_type text,status text,attempts integer,last_error text,
 available_at timestamptz,created_at timestamptz,updated_at timestamptz
) language plpgsql security invoker set search_path=''
as $$ begin return query select * from private.list_automation_events(p_tenant_id,p_limit); end; $$;
revoke all on function public.get_automation_events(uuid,integer) from public,anon;
grant execute on function public.get_automation_events(uuid,integer) to authenticated;