alter function public.create_service_request(uuid,text,text,text,uuid,uuid,text,text) set schema private;
alter function public.update_service_request_status(uuid,uuid,text) set schema private;
alter function public.create_appointment(uuid,text,timestamptz,timestamptz,uuid,uuid,uuid,text,text) set schema private;
alter function public.reschedule_appointment(uuid,uuid,timestamptz,timestamptz,text) set schema private;
alter function public.cancel_appointment(uuid,uuid) set schema private;

revoke all on function private.create_service_request(uuid,text,text,text,uuid,uuid,text,text) from public,anon;
revoke all on function private.update_service_request_status(uuid,uuid,text) from public,anon;
revoke all on function private.create_appointment(uuid,text,timestamptz,timestamptz,uuid,uuid,uuid,text,text) from public,anon;
revoke all on function private.reschedule_appointment(uuid,uuid,timestamptz,timestamptz,text) from public,anon;
revoke all on function private.cancel_appointment(uuid,uuid) from public,anon;
grant execute on function private.create_service_request(uuid,text,text,text,uuid,uuid,text,text) to authenticated;
grant execute on function private.update_service_request_status(uuid,uuid,text) to authenticated;
grant execute on function private.create_appointment(uuid,text,timestamptz,timestamptz,uuid,uuid,uuid,text,text) to authenticated;
grant execute on function private.reschedule_appointment(uuid,uuid,timestamptz,timestamptz,text) to authenticated;
grant execute on function private.cancel_appointment(uuid,uuid) to authenticated;

create or replace function public.create_service_request(
 p_tenant_id uuid,p_category text,p_description text,p_urgency text default 'normal',
 p_contact_id uuid default null,p_call_id uuid default null,
 p_preferred_contact_time text default null,p_idempotency_key text default null
) returns public.service_requests language plpgsql security invoker set search_path=''
as $$
begin
 return private.create_service_request(p_tenant_id,p_category,p_description,p_urgency,p_contact_id,p_call_id,p_preferred_contact_time,p_idempotency_key);
end;
$$;

create or replace function public.update_service_request_status(
 p_tenant_id uuid,p_request_id uuid,p_status text
) returns public.service_requests language plpgsql security invoker set search_path=''
as $$
begin
 return private.update_service_request_status(p_tenant_id,p_request_id,p_status);
end;
$$;

create or replace function public.create_appointment(
 p_tenant_id uuid,p_service_name text,p_starts_at timestamptz,p_ends_at timestamptz,
 p_service_id uuid default null,p_contact_id uuid default null,p_call_id uuid default null,
 p_notes text default null,p_idempotency_key text default null
) returns public.appointments language plpgsql security invoker set search_path=''
as $$
begin
 return private.create_appointment(p_tenant_id,p_service_name,p_starts_at,p_ends_at,p_service_id,p_contact_id,p_call_id,p_notes,p_idempotency_key);
end;
$$;

create or replace function public.reschedule_appointment(
 p_tenant_id uuid,p_appointment_id uuid,p_starts_at timestamptz,p_ends_at timestamptz,p_notes text default null
) returns public.appointments language plpgsql security invoker set search_path=''
as $$
begin
 return private.reschedule_appointment(p_tenant_id,p_appointment_id,p_starts_at,p_ends_at,p_notes);
end;
$$;

create or replace function public.cancel_appointment(
 p_tenant_id uuid,p_appointment_id uuid
) returns public.appointments language plpgsql security invoker set search_path=''
as $$
begin
 return private.cancel_appointment(p_tenant_id,p_appointment_id);
end;
$$;

revoke all on function public.create_service_request(uuid,text,text,text,uuid,uuid,text,text) from public,anon;
revoke all on function public.update_service_request_status(uuid,uuid,text) from public,anon;
revoke all on function public.create_appointment(uuid,text,timestamptz,timestamptz,uuid,uuid,uuid,text,text) from public,anon;
revoke all on function public.reschedule_appointment(uuid,uuid,timestamptz,timestamptz,text) from public,anon;
revoke all on function public.cancel_appointment(uuid,uuid) from public,anon;
grant execute on function public.create_service_request(uuid,text,text,text,uuid,uuid,text,text) to authenticated;
grant execute on function public.update_service_request_status(uuid,uuid,text) to authenticated;
grant execute on function public.create_appointment(uuid,text,timestamptz,timestamptz,uuid,uuid,uuid,text,text) to authenticated;
grant execute on function public.reschedule_appointment(uuid,uuid,timestamptz,timestamptz,text) to authenticated;
grant execute on function public.cancel_appointment(uuid,uuid) to authenticated;