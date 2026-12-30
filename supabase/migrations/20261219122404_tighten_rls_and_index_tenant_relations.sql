-- Remove overlapping permissive policies and index tenant-scoped foreign keys.
drop policy if exists memberships_manage_admins on public.memberships;
create policy memberships_insert_admins on public.memberships for insert to authenticated
with check (
 (role <> 'owner' and (select private.has_org_role(tenant_id,array['owner','admin'])))
 or (role='owner' and (select private.has_org_role(tenant_id,array['owner'])))
);
create policy memberships_update_admins on public.memberships for update to authenticated
using ((select private.has_org_role(tenant_id,array['owner','admin'])))
with check (
 (role <> 'owner' and (select private.has_org_role(tenant_id,array['owner','admin'])))
 or (role='owner' and (select private.has_org_role(tenant_id,array['owner'])))
);
create policy memberships_delete_admins on public.memberships for delete to authenticated
using ((select private.has_org_role(tenant_id,array['owner','admin'])));

drop policy if exists calendar_exceptions_manage_admin on public.calendar_exceptions;
create policy calendar_exceptions_insert_admin on public.calendar_exceptions for insert to authenticated with check ((select private.has_org_role(tenant_id,array['owner','admin'])));
create policy calendar_exceptions_update_admin on public.calendar_exceptions for update to authenticated using ((select private.has_org_role(tenant_id,array['owner','admin']))) with check ((select private.has_org_role(tenant_id,array['owner','admin'])));
create policy calendar_exceptions_delete_admin on public.calendar_exceptions for delete to authenticated using ((select private.has_org_role(tenant_id,array['owner','admin'])));

drop policy if exists eligibility_manage_admin on public.service_resource_eligibility;
create policy eligibility_insert_admin on public.service_resource_eligibility for insert to authenticated with check ((select private.has_org_role(tenant_id,array['owner','admin'])));
create policy eligibility_update_admin on public.service_resource_eligibility for update to authenticated using ((select private.has_org_role(tenant_id,array['owner','admin']))) with check ((select private.has_org_role(tenant_id,array['owner','admin'])));
create policy eligibility_delete_admin on public.service_resource_eligibility for delete to authenticated using ((select private.has_org_role(tenant_id,array['owner','admin'])));

alter table private.automation_events add constraint automation_events_pkey primary key(id);
create index livekit_room_bindings_call_fk_idx on private.livekit_room_bindings(call_id,tenant_id);
create index appointments_call_fk_idx on public.appointments(call_id,tenant_id);
create index appointments_contact_fk_idx on public.appointments(contact_id,tenant_id);
create index appointments_resource_fk_idx on public.appointments(resource_id,tenant_id);
create index appointments_service_fk_idx on public.appointments(service_id,tenant_id);
create index calendar_exceptions_created_by_idx on public.calendar_exceptions(created_by);
create index calendar_exceptions_updated_by_idx on public.calendar_exceptions(updated_by);
create index calls_contact_fk_idx on public.calls(contact_id,tenant_id);
create index livekit_tool_events_call_fk_idx on public.livekit_tool_events(call_id,tenant_id);
create index organizations_created_by_idx on public.organizations(created_by);
create index schedulable_resources_created_by_idx on public.schedulable_resources(created_by);
create index schedulable_resources_updated_by_idx on public.schedulable_resources(updated_by);
create index service_catalog_created_by_idx on public.service_catalog(created_by);
create index service_catalog_updated_by_idx on public.service_catalog(updated_by);
create index service_requests_call_fk_idx on public.service_requests(call_id,tenant_id);
create index service_requests_contact_fk_idx on public.service_requests(contact_id,tenant_id);
create index service_resource_eligibility_created_by_idx on public.service_resource_eligibility(created_by);
create index service_resource_eligibility_resource_fk_idx on public.service_resource_eligibility(resource_id,tenant_id);
create index service_resource_eligibility_service_fk_idx on public.service_resource_eligibility(service_id,tenant_id);

create or replace function private.set_updated_at()
returns trigger language plpgsql set search_path=''
as $$ begin new.updated_at := now(); return new; end; $$;
revoke all on function private.set_updated_at() from public,anon,authenticated;
create trigger user_profiles_set_updated_at before update on public.user_profiles for each row execute function private.set_updated_at();
create trigger organizations_set_updated_at before update on public.organizations for each row execute function private.set_updated_at();
create trigger business_profiles_set_updated_at before update on public.business_profiles for each row execute function private.set_updated_at();
create trigger contacts_set_updated_at before update on public.contacts for each row execute function private.set_updated_at();
create trigger service_catalog_set_updated_at before update on public.service_catalog for each row execute function private.set_updated_at();
create trigger schedulable_resources_set_updated_at before update on public.schedulable_resources for each row execute function private.set_updated_at();
create trigger service_requests_set_updated_at before update on public.service_requests for each row execute function private.set_updated_at();
create trigger appointments_set_updated_at before update on public.appointments for each row execute function private.set_updated_at();
create trigger calendar_exceptions_set_updated_at before update on public.calendar_exceptions for each row execute function private.set_updated_at();
