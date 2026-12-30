create or replace function private.enqueue_automation_event(
 p_tenant_id uuid,p_event_type text,p_payload jsonb,p_idempotency_key text
) returns void language plpgsql security definer set search_path=''
as $$
begin
 if auth.uid() is null or not private.has_org_role(p_tenant_id,array['owner','admin','operator']) then
  raise exception 'insufficient permissions' using errcode='42501';
 end if;
 insert into private.automation_events(tenant_id,event_type,payload,idempotency_key,status,attempts,created_at,updated_at)
 values(p_tenant_id,p_event_type,coalesce(p_payload,'{}'::jsonb),p_idempotency_key,'pending',0,now(),now())
 on conflict(tenant_id,idempotency_key) do nothing;
end;
$$;
revoke all on function private.enqueue_automation_event(uuid,text,jsonb,text) from public,anon;
grant execute on function private.enqueue_automation_event(uuid,text,jsonb,text) to authenticated;

create or replace function private.protect_last_owner_membership()
returns trigger language plpgsql security definer set search_path=''
as $$
declare v_other_owners integer;
begin
 if auth.uid() is null then
  if tg_op='DELETE' then return old; else return new; end if;
 end if;
 if tg_op='DELETE' and old.role='owner'
  and exists(select 1 from public.organizations o where o.id=old.tenant_id) then
  select count(*) into v_other_owners from public.memberships m
  where m.tenant_id=old.tenant_id and m.role='owner' and m.user_id<>old.user_id;
  if v_other_owners=0 then raise exception 'organization must retain at least one owner' using errcode='23514'; end if;
  return old;
 end if;
 if tg_op='UPDATE' and old.role='owner'
  and (new.role<>'owner' or new.tenant_id<>old.tenant_id)
  and exists(select 1 from public.organizations o where o.id=old.tenant_id) then
  select count(*) into v_other_owners from public.memberships m
  where m.tenant_id=old.tenant_id and m.role='owner' and m.user_id<>old.user_id;
  if v_other_owners=0 then raise exception 'organization must retain at least one owner' using errcode='23514'; end if;
  return new;
 end if;
 if tg_op='DELETE' then return old; end if;
 return new;
end;
$$;
revoke all on function private.protect_last_owner_membership() from public,anon,authenticated;
create trigger memberships_protect_last_owner
before update of role,tenant_id or delete on public.memberships
for each row execute function private.protect_last_owner_membership();