grant usage on schema private to authenticated;

drop policy if exists memberships_bootstrap_owner on public.memberships;
drop policy if exists memberships_insert_admins on public.memberships;
create policy memberships_insert_members on public.memberships for insert to authenticated
with check (
 (role='owner' and user_id=(select auth.uid())
  and exists(select 1 from public.organizations o where o.id=tenant_id and o.created_by=(select auth.uid())))
 or (role<>'owner' and (select private.has_org_role(tenant_id,array['owner','admin'])))
);