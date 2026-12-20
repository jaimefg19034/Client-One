-- Prevent users from modifying or deleting their own organization membership directly.
-- A dedicated leave-organization flow can be added later with explicit ownership transfer.
drop policy if exists memberships_update_admins on public.memberships;
create policy memberships_update_admins on public.memberships
for update to authenticated
using (
  user_id <> (select auth.uid())
  and (
    (select private.has_org_role(tenant_id,array['owner']))
    or (
      role <> 'owner'
      and (select private.has_org_role(tenant_id,array['admin']))
    )
  )
)
with check (
  (role <> 'owner' and (select private.has_org_role(tenant_id,array['owner','admin'])))
  or (role = 'owner' and (select private.has_org_role(tenant_id,array['owner'])))
);

drop policy if exists memberships_delete_admins on public.memberships;
create policy memberships_delete_admins on public.memberships
for delete to authenticated
using (
  user_id <> (select auth.uid())
  and (
    (select private.has_org_role(tenant_id,array['owner']))
    or (
      role <> 'owner'
      and (select private.has_org_role(tenant_id,array['admin']))
    )
  )
);
