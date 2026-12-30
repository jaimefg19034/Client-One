create or replace function private.set_service_resource_eligibility(
 p_tenant_id uuid,p_service_id uuid,p_resource_ids uuid[]
) returns uuid[]
language plpgsql
security definer
set search_path=''
as $$
declare
 v_ids uuid[]:=coalesce(p_resource_ids,'{}'::uuid[]);
 v_service_id uuid;
begin
 if auth.uid() is null or not private.has_org_role(p_tenant_id,array['owner','admin']) then
  raise exception 'insufficient permissions' using errcode='42501';
 end if;
 if cardinality(v_ids)>100 or exists(select 1 from unnest(v_ids) x where x is null) then
  raise exception 'invalid resource selection' using errcode='22023';
 end if;

 select s.id into v_service_id
 from public.service_catalog s
 where s.id=p_service_id and s.tenant_id=p_tenant_id
 for update;
 if not found then
  raise exception 'service not found' using errcode='P0002';
 end if;

 if exists(
  select 1
  from unnest(v_ids) requested(resource_id)
  left join public.schedulable_resources r
   on r.id=requested.resource_id and r.tenant_id=p_tenant_id
  where r.id is null or r.active is not true or r.kind<>'technician'
 ) then
  raise exception 'all selected resources must be active technicians in this organization' using errcode='22023';
 end if;

 v_ids:=array(select distinct x from unnest(v_ids) x order by x);
 delete from public.service_resource_eligibility e
 where e.tenant_id=p_tenant_id and e.service_id=p_service_id;

 insert into public.service_resource_eligibility(tenant_id,service_id,resource_id,created_by)
 select p_tenant_id,p_service_id,x,auth.uid()
 from unnest(v_ids) x;

 return v_ids;
end;
$$;
revoke all on function private.set_service_resource_eligibility(uuid,uuid,uuid[]) from public,anon,authenticated;

create or replace function public.set_service_resource_eligibility(
 p_tenant_id uuid,p_service_id uuid,p_resource_ids uuid[]
) returns uuid[]
language sql
security invoker
set search_path=''
as $$
 select private.set_service_resource_eligibility(p_tenant_id,p_service_id,p_resource_ids);
$$;
revoke all on function public.set_service_resource_eligibility(uuid,uuid,uuid[]) from public,anon;
grant execute on function public.set_service_resource_eligibility(uuid,uuid,uuid[]) to authenticated;