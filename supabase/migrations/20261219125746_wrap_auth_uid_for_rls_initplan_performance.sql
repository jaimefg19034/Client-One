create or replace function private.current_user_id()
returns uuid language sql stable security invoker set search_path=''
as $$ select auth.uid(); $$;
revoke all on function private.current_user_id() from public,anon;
grant execute on function private.current_user_id() to authenticated;

drop policy if exists user_profiles_read_self on public.user_profiles;
create policy user_profiles_read_self on public.user_profiles for select to authenticated using(user_id=(select private.current_user_id()));
drop policy if exists user_profiles_insert_self on public.user_profiles;
create policy user_profiles_insert_self on public.user_profiles for insert to authenticated with check(user_id=(select private.current_user_id()));
drop policy if exists user_profiles_update_self on public.user_profiles;
create policy user_profiles_update_self on public.user_profiles for update to authenticated using(user_id=(select private.current_user_id())) with check(user_id=(select private.current_user_id()));

drop policy if exists organizations_create_self on public.organizations;
create policy organizations_create_self on public.organizations for insert to authenticated with check(created_by=(select private.current_user_id()));

drop policy if exists memberships_insert_members on public.memberships;
create policy memberships_insert_members on public.memberships for insert to authenticated
with check (
 (role='owner' and user_id=(select private.current_user_id())
  and exists(select 1 from public.organizations o where o.id=tenant_id and o.created_by=(select private.current_user_id())))
 or (role<>'owner' and (select private.has_org_role(tenant_id,array['owner','admin'])))
);