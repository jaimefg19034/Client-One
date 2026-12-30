create or replace function private.is_org_member(p_tenant_id uuid)
returns boolean language sql stable security definer set search_path=''
as $$
 select exists(select 1 from public.memberships m where m.tenant_id=p_tenant_id and m.user_id=auth.uid());
$$;

create or replace function private.has_org_role(p_tenant_id uuid,p_roles text[])
returns boolean language sql stable security definer set search_path=''
as $$
 select exists(select 1 from public.memberships m where m.tenant_id=p_tenant_id and m.user_id=auth.uid() and m.role=any(p_roles));
$$;

drop policy if exists user_profiles_read_self on public.user_profiles;
create policy user_profiles_read_self on public.user_profiles for select to authenticated using(user_id=auth.uid());
drop policy if exists user_profiles_insert_self on public.user_profiles;
create policy user_profiles_insert_self on public.user_profiles for insert to authenticated with check(user_id=auth.uid());
drop policy if exists user_profiles_update_self on public.user_profiles;
create policy user_profiles_update_self on public.user_profiles for update to authenticated using(user_id=auth.uid()) with check(user_id=auth.uid());

drop policy if exists organizations_create_self on public.organizations;
create policy organizations_create_self on public.organizations for insert to authenticated with check(created_by=auth.uid());

drop policy if exists memberships_insert_members on public.memberships;
create policy memberships_insert_members on public.memberships for insert to authenticated
with check (
 (role='owner' and user_id=auth.uid()
  and exists(select 1 from public.organizations o where o.id=tenant_id and o.created_by=auth.uid()))
 or (role<>'owner' and (select private.has_org_role(tenant_id,array['owner','admin'])))
);