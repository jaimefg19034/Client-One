drop policy if exists memberships_manage_admins on public.memberships;
create policy memberships_manage_admins on public.memberships
for all to authenticated
using ((select private.has_org_role(tenant_id, array['owner','admin'])))
with check (
  (role <> 'owner' and (select private.has_org_role(tenant_id, array['owner','admin'])))
  or (role = 'owner' and (select private.has_org_role(tenant_id, array['owner'])))
);