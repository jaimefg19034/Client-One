
-- Require explicit caller authorization for any side-effectful voice action.
create or replace function private.create_livekit_contact_after_consent(
 p_room_name text,p_display_name text,p_phone text,p_email text,p_caller_consented boolean
) returns jsonb language plpgsql security definer set search_path=''
as $$
begin
 perform private.assert_livekit_service_role();
 if p_caller_consented is not true then
  raise exception 'caller consent is required before storing contact details' using errcode='42501';
 end if;
 return private.create_livekit_contact(p_room_name,p_display_name,p_phone,p_email);
end;
$$;

create or replace function private.confirm_livekit_contact_after_confirmation(
 p_room_name text,p_contact_id uuid,p_caller_confirmed boolean
) returns jsonb language plpgsql security definer set search_path=''
as $$
begin
 perform private.assert_livekit_service_role();
 if p_caller_confirmed is not true then
  raise exception 'caller confirmation is required before linking a contact' using errcode='42501';
 end if;
 return private.confirm_livekit_contact(p_room_name,p_contact_id);
end;
$$;

create or replace function private.create_livekit_service_request_after_authorization(
 p_room_name text,p_category text,p_description text,p_urgency text,
 p_preferred_contact_time text,p_idempotency_key text,p_caller_authorized boolean
) returns jsonb language plpgsql security definer set search_path=''
as $$
begin
 perform private.assert_livekit_service_role();
 if p_caller_authorized is not true then
  raise exception 'caller authorization is required before creating a request' using errcode='42501';
 end if;
 return private.create_livekit_service_request(
  p_room_name,p_category,p_description,p_urgency,p_preferred_contact_time,p_idempotency_key
 );
end;
$$;

create or replace function private.create_livekit_appointment_after_confirmation(
 p_room_name text,p_service_id uuid,p_starts_at timestamptz,p_notes text,
 p_idempotency_key text,p_caller_confirmed boolean
) returns jsonb language plpgsql security definer set search_path=''
as $$
begin
 perform private.assert_livekit_service_role();
 if p_caller_confirmed is not true then
  raise exception 'caller confirmation is required before booking' using errcode='42501';
 end if;
 return private.create_livekit_appointment(
  p_room_name,p_service_id,p_starts_at,p_notes,p_idempotency_key
 );
end;
$$;

drop function public.client_one_livekit_create_contact(text,text,text,text);
drop function public.client_one_livekit_confirm_contact(text,uuid);
drop function public.client_one_livekit_create_request(text,text,text,text,text,text);
drop function public.client_one_livekit_create_appointment(text,uuid,timestamptz,text,text);

create function public.client_one_livekit_create_contact(
 p_room_name text,p_display_name text,p_phone text,p_email text,p_caller_consented boolean
) returns jsonb language sql security invoker set search_path=''
as $$ select private.create_livekit_contact_after_consent(p_room_name,p_display_name,p_phone,p_email,p_caller_consented); $$;

create function public.client_one_livekit_confirm_contact(
 p_room_name text,p_contact_id uuid,p_caller_confirmed boolean
) returns jsonb language sql security invoker set search_path=''
as $$ select private.confirm_livekit_contact_after_confirmation(p_room_name,p_contact_id,p_caller_confirmed); $$;

create function public.client_one_livekit_create_request(
 p_room_name text,p_category text,p_description text,p_urgency text,
 p_preferred_contact_time text,p_idempotency_key text,p_caller_authorized boolean
) returns jsonb language sql security invoker set search_path=''
as $$ select private.create_livekit_service_request_after_authorization(
 p_room_name,p_category,p_description,p_urgency,p_preferred_contact_time,p_idempotency_key,p_caller_authorized
); $$;

create function public.client_one_livekit_create_appointment(
 p_room_name text,p_service_id uuid,p_starts_at timestamptz,p_notes text,
 p_idempotency_key text,p_caller_confirmed boolean
) returns jsonb language sql security invoker set search_path=''
as $$ select private.create_livekit_appointment_after_confirmation(
 p_room_name,p_service_id,p_starts_at,p_notes,p_idempotency_key,p_caller_confirmed
); $$;

revoke all on function private.create_livekit_contact(text,text,text,text) from public,anon,authenticated,service_role;
revoke all on function private.confirm_livekit_contact(text,uuid) from public,anon,authenticated,service_role;
revoke all on function private.create_livekit_service_request(text,text,text,text,text,text) from public,anon,authenticated,service_role;
revoke all on function private.create_livekit_appointment(text,uuid,timestamptz,text,text) from public,anon,authenticated,service_role;
revoke all on function private.create_livekit_contact_after_consent(text,text,text,text,boolean) from public,anon,authenticated;
revoke all on function private.confirm_livekit_contact_after_confirmation(text,uuid,boolean) from public,anon,authenticated;
revoke all on function private.create_livekit_service_request_after_authorization(text,text,text,text,text,text,boolean) from public,anon,authenticated;
revoke all on function private.create_livekit_appointment_after_confirmation(text,uuid,timestamptz,text,text,boolean) from public,anon,authenticated;
grant execute on function private.create_livekit_contact_after_consent(text,text,text,text,boolean) to service_role;
grant execute on function private.confirm_livekit_contact_after_confirmation(text,uuid,boolean) to service_role;
grant execute on function private.create_livekit_service_request_after_authorization(text,text,text,text,text,text,boolean) to service_role;
grant execute on function private.create_livekit_appointment_after_confirmation(text,uuid,timestamptz,text,text,boolean) to service_role;

revoke all on function public.client_one_livekit_create_contact(text,text,text,text,boolean) from public,anon,authenticated;
revoke all on function public.client_one_livekit_confirm_contact(text,uuid,boolean) from public,anon,authenticated;
revoke all on function public.client_one_livekit_create_request(text,text,text,text,text,text,boolean) from public,anon,authenticated;
revoke all on function public.client_one_livekit_create_appointment(text,uuid,timestamptz,text,text,boolean) from public,anon,authenticated;
grant execute on function public.client_one_livekit_create_contact(text,text,text,text,boolean) to service_role;
grant execute on function public.client_one_livekit_confirm_contact(text,uuid,boolean) to service_role;
grant execute on function public.client_one_livekit_create_request(text,text,text,text,text,text,boolean) to service_role;
grant execute on function public.client_one_livekit_create_appointment(text,uuid,timestamptz,text,text,boolean) to service_role;
