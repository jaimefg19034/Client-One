
create or replace function private.create_livekit_service_request(
 p_room_name text,p_category text,p_description text,p_urgency text default 'normal',
 p_preferred_contact_time text default null,p_idempotency_key text default null
) returns jsonb language plpgsql security definer set search_path=''
as $$
declare v_tenant uuid; v_call uuid; v_contact uuid; v_outcome text;
 v_row public.service_requests; v_created boolean;
begin
 perform private.assert_livekit_service_role();
 if length(btrim(coalesce(p_category,''))) not between 1 and 80
  or length(btrim(coalesce(p_description,''))) not between 1 and 2000
  or p_urgency not in ('low','normal','high','emergency')
  or (p_preferred_contact_time is not null and length(p_preferred_contact_time)>120)
  or p_idempotency_key is null or length(p_idempotency_key) not between 1 and 128 then
  raise exception 'invalid service request' using errcode='22023';
 end if;
 select tenant_id,call_id into v_tenant,v_call from private.livekit_room_bindings where room_name=p_room_name;
 if not found then raise exception 'room not found' using errcode='P0002'; end if;
 select contact_id,outcome into v_contact,v_outcome
 from public.calls where id=v_call and tenant_id=v_tenant for update;
 if not found then raise exception 'call not found' using errcode='P0002'; end if;
 select * into v_row from public.service_requests
 where tenant_id=v_tenant and idempotency_key=p_idempotency_key;
 v_created:=not found;
 if not v_created then
  if v_row.call_id is distinct from v_call
   or v_row.category is distinct from btrim(p_category)
   or v_row.description is distinct from btrim(p_description)
   or v_row.urgency is distinct from p_urgency
   or v_row.preferred_contact_time is distinct from nullif(btrim(coalesce(p_preferred_contact_time,'')),'') then
   raise exception 'idempotency key reused with different request' using errcode='23505';
  end if;
 else
  if v_outcome<>'in_progress' then raise exception 'call is no longer active' using errcode='55000'; end if;
  v_row:=private.create_service_request(
   v_tenant,p_category,p_description,p_urgency,v_contact,v_call,
   p_preferred_contact_time,p_idempotency_key
  );
 end if;
 return jsonb_build_object('created',v_created,'already_exists',not v_created,
  'request_id',v_row.id,'status',v_row.status,'category',v_row.category,'urgency',v_row.urgency);
end;
$$;

create or replace function private.create_livekit_appointment(
 p_room_name text,p_service_id uuid,p_starts_at timestamptz,
 p_notes text default null,p_idempotency_key text default null
) returns jsonb language plpgsql security definer set search_path=''
as $$
declare v_tenant uuid; v_call uuid; v_contact uuid; v_outcome text;
 v_duration integer; v_service_name text; v_ends_at timestamptz;
 v_row public.appointments; v_created boolean;
begin
 perform private.assert_livekit_service_role();
 if p_notes is not null and length(p_notes)>2000 then
  raise exception 'invalid appointment notes' using errcode='22023';
 end if;
 if p_idempotency_key is null or length(p_idempotency_key) not between 1 and 128 then
  raise exception 'invalid idempotency key' using errcode='22023';
 end if;
 select tenant_id,call_id into v_tenant,v_call
 from private.livekit_room_bindings where room_name=p_room_name;
 if not found then raise exception 'room not found' using errcode='P0002'; end if;
 select contact_id,outcome into v_contact,v_outcome
 from public.calls where id=v_call and tenant_id=v_tenant for update;
 if not found then raise exception 'call not found' using errcode='P0002'; end if;
 select * into v_row from public.appointments
 where tenant_id=v_tenant and idempotency_key=p_idempotency_key;
 v_created:=not found;
 if not v_created then
  if v_row.call_id is distinct from v_call
   or v_row.service_id is distinct from p_service_id
   or v_row.starts_at is distinct from p_starts_at
   or v_row.notes is distinct from p_notes then
   raise exception 'idempotency key reused with different appointment' using errcode='23505';
  end if;
 else
  if v_outcome<>'in_progress' then raise exception 'call is no longer active' using errcode='55000'; end if;
  select name,duration_minutes into v_service_name,v_duration
  from public.service_catalog where id=p_service_id and tenant_id=v_tenant and active=true;
  if not found then raise exception 'active service not found' using errcode='P0002'; end if;
  if p_starts_at is null or p_starts_at<=now() then
   raise exception 'invalid appointment start' using errcode='22023';
  end if;
  v_ends_at:=p_starts_at+(v_duration*interval '1 minute');
  v_row:=private.create_appointment(
   v_tenant,v_service_name,p_starts_at,v_ends_at,p_service_id,v_contact,v_call,p_notes,p_idempotency_key
  );
 end if;
 return jsonb_build_object('created',v_created,'already_exists',not v_created,
  'appointment_id',v_row.id,'status',v_row.status,'service_name',v_row.service_name,
  'starts_at',v_row.starts_at,'ends_at',v_row.ends_at,'resource_id',v_row.resource_id);
end;
$$;
grant execute on function private.create_livekit_service_request(text,text,text,text,text,text) to service_role;
grant execute on function private.create_livekit_appointment(text,uuid,timestamptz,text,text) to service_role;
