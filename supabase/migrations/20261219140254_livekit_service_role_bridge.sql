
-- Trusted LiveKit service boundary. The opaque sb_secret_* key is sent only in
-- the apikey header; PostgREST resolves it to the service_role database role.
-- These RPCs are deliberately unavailable to anon/authenticated users.
create or replace function private.assert_livekit_service_role()
returns void
language plpgsql
stable
security definer
set search_path=''
as $$
begin
 if coalesce(current_setting('request.jwt.claim.role',true),'') <> 'service_role' then
  raise exception 'service integration authentication required' using errcode='42501';
 end if;
end;
$$;
revoke all on function private.assert_livekit_service_role() from public,anon,authenticated;
grant execute on function private.assert_livekit_service_role() to service_role;

-- Allow the existing transactional business primitives to be called by the
-- narrowly scoped LiveKit wrappers while preserving their user-role checks.
create or replace function private.enqueue_automation_event(
 p_tenant_id uuid,p_event_type text,p_payload jsonb,p_idempotency_key text
) returns void
language plpgsql security definer set search_path=''
as $$
begin
 if coalesce(current_setting('request.jwt.claim.role',true),'') <> 'service_role'
  and (auth.uid() is null or not private.has_org_role(p_tenant_id,array['owner','admin','operator'])) then
  raise exception 'insufficient permissions' using errcode='42501';
 end if;
 if p_event_type not in ('service_request.created','service_request.status_changed','appointment.created','appointment.rescheduled','appointment.cancelled','call.completed','call.failed') then
  raise exception 'unsupported automation event' using errcode='22023';
 end if;
 if p_idempotency_key is null or length(p_idempotency_key) not between 1 and 200 then
  raise exception 'invalid automation idempotency key' using errcode='22023';
 end if;
 if pg_catalog.pg_column_size(coalesce(p_payload,'{}'::jsonb))>8192 then
  raise exception 'automation payload too large' using errcode='22023';
 end if;
 insert into private.automation_events(tenant_id,event_type,payload,idempotency_key,status,attempts,created_at,updated_at)
 values(p_tenant_id,p_event_type,coalesce(p_payload,'{}'::jsonb),p_idempotency_key,'pending',0,now(),now())
 on conflict(tenant_id,idempotency_key) do nothing;
end;
$$;

create or replace function private.create_service_request(
 p_tenant_id uuid,p_category text,p_description text,p_urgency text default 'normal',
 p_contact_id uuid default null,p_call_id uuid default null,
 p_preferred_contact_time text default null,p_idempotency_key text default null
) returns public.service_requests
language plpgsql security definer set search_path=''
as $$
declare v_row public.service_requests; v_created boolean:=false;
begin
 if coalesce(current_setting('request.jwt.claim.role',true),'') <> 'service_role'
  and (auth.uid() is null or not private.has_org_role(p_tenant_id,array['owner','admin','operator'])) then
  raise exception 'insufficient permissions' using errcode='42501';
 end if;
 if p_idempotency_key is not null and length(p_idempotency_key) not between 1 and 128 then
  raise exception 'invalid idempotency key' using errcode='22023';
 end if;
 if p_idempotency_key is not null then
  perform pg_advisory_xact_lock(hashtextextended(p_tenant_id::text||':request:'||p_idempotency_key,0));
  select * into v_row from public.service_requests where tenant_id=p_tenant_id and idempotency_key=p_idempotency_key;
  if found then return v_row; end if;
 end if;
 insert into public.service_requests(tenant_id,category,description,urgency,contact_id,call_id,preferred_contact_time,idempotency_key)
 values(p_tenant_id,btrim(p_category),btrim(p_description),p_urgency,p_contact_id,p_call_id,
  nullif(btrim(coalesce(p_preferred_contact_time,'')),''),p_idempotency_key)
 on conflict(tenant_id,idempotency_key) do nothing returning * into v_row;
 if v_row.id is not null then v_created:=true; end if;
 if v_row.id is null and p_idempotency_key is not null then
  select * into v_row from public.service_requests where tenant_id=p_tenant_id and idempotency_key=p_idempotency_key;
 end if;
 if v_row.id is null then raise exception 'service request could not be created' using errcode='P0001'; end if;
 if v_created then
  perform private.enqueue_automation_event(p_tenant_id,'service_request.created',
   jsonb_build_object('request_id',v_row.id,'category',v_row.category,'urgency',v_row.urgency),
   'service_request.created:'||v_row.id::text);
 end if;
 return v_row;
end;
$$;

create or replace function private.create_appointment(
 p_tenant_id uuid,p_service_name text,p_starts_at timestamptz,p_ends_at timestamptz,
 p_service_id uuid default null,p_contact_id uuid default null,p_call_id uuid default null,
 p_notes text default null,p_idempotency_key text default null
) returns public.appointments
language plpgsql security definer set search_path=''
as $$
declare
 v_row public.appointments; v_name text:=nullif(btrim(coalesce(p_service_name,'')),'');
 v_duration integer; v_before integer:=0; v_after integer:=0;
 v_resource_id uuid; v_resource record; v_active_technicians integer;
begin
 if coalesce(current_setting('request.jwt.claim.role',true),'') <> 'service_role'
  and (auth.uid() is null or not private.has_org_role(p_tenant_id,array['owner','admin','operator'])) then
  raise exception 'insufficient permissions' using errcode='42501';
 end if;
 if p_idempotency_key is not null and length(p_idempotency_key) not between 1 and 128 then
  raise exception 'invalid idempotency key' using errcode='22023';
 end if;
 if p_idempotency_key is not null then
  perform pg_advisory_xact_lock(hashtextextended(p_tenant_id::text||':appointment:'||p_idempotency_key,0));
  select * into v_row from public.appointments where tenant_id=p_tenant_id and idempotency_key=p_idempotency_key;
  if found then return v_row; end if;
 end if;
 if p_starts_at<=now() or p_ends_at<=p_starts_at or p_ends_at-p_starts_at>interval '12 hours' then
  raise exception 'invalid appointment interval' using errcode='22023';
 end if;
 if p_service_id is not null then
  select s.name,s.duration_minutes,s.buffer_before_minutes,s.buffer_after_minutes into v_name,v_duration,v_before,v_after
  from public.service_catalog s where s.id=p_service_id and s.tenant_id=p_tenant_id and s.active=true;
  if not found then raise exception 'active service not found' using errcode='P0002'; end if;
  if p_ends_at<>p_starts_at+(v_duration*interval '1 minute') then raise exception 'appointment duration does not match service' using errcode='22023'; end if;
 else
  v_duration:=floor(extract(epoch from (p_ends_at-p_starts_at))/60)::integer;
  if v_name is null or v_duration<5 or v_duration>720 then raise exception 'service name and valid duration are required' using errcode='22023'; end if;
 end if;
 select count(*) into v_active_technicians from public.schedulable_resources r
 where r.tenant_id=p_tenant_id and r.active=true and r.kind='technician';
 if v_active_technicians>0 then
  for v_resource in
   select r.id from public.schedulable_resources r
   where r.tenant_id=p_tenant_id and r.active=true and r.kind='technician'
    and (p_service_id is null
     or not exists(select 1 from public.service_resource_eligibility e where e.tenant_id=p_tenant_id and e.service_id=p_service_id)
     or exists(select 1 from public.service_resource_eligibility e where e.tenant_id=p_tenant_id and e.service_id=p_service_id and e.resource_id=r.id))
   order by (select count(*) from public.appointments a where a.tenant_id=p_tenant_id and a.resource_id=r.id and a.status='scheduled') asc,r.name asc
  loop
   perform pg_advisory_xact_lock(hashtextextended(p_tenant_id::text||':'||v_resource.id::text,0));
   perform 1 from public.schedulable_resources r where r.id=v_resource.id and r.tenant_id=p_tenant_id and r.active=true and r.kind='technician' for key share;
   if not found then continue; end if;
   if p_service_id is not null
    and exists(select 1 from public.service_resource_eligibility e where e.tenant_id=p_tenant_id and e.service_id=p_service_id)
    and not exists(select 1 from public.service_resource_eligibility e where e.tenant_id=p_tenant_id and e.service_id=p_service_id and e.resource_id=v_resource.id) then continue; end if;
   if not exists(select 1 from public.appointments a where a.tenant_id=p_tenant_id and a.resource_id=v_resource.id and a.status='scheduled'
    and tstzrange(a.occupied_start,a.occupied_end,'[)') &&
    tstzrange(p_starts_at-(v_before*interval '1 minute'),p_ends_at+(v_after*interval '1 minute'),'[)')) then
    v_resource_id:=v_resource.id; exit;
   end if;
  end loop;
  if v_resource_id is null then raise exception 'no eligible resource is available' using errcode='23P01'; end if;
 else
  perform pg_advisory_xact_lock(hashtextextended(p_tenant_id::text,0));
  if exists(select 1 from public.appointments a where a.tenant_id=p_tenant_id and a.status='scheduled'
   and tstzrange(a.occupied_start,a.occupied_end,'[)') &&
   tstzrange(p_starts_at-(v_before*interval '1 minute'),p_ends_at+(v_after*interval '1 minute'),'[)')) then
   raise exception 'appointment interval is not available' using errcode='23P01';
  end if;
 end if;
 insert into public.appointments(tenant_id,contact_id,call_id,service_name,service_id,resource_id,duration_minutes,
  buffer_before_minutes,buffer_after_minutes,notes,starts_at,ends_at,idempotency_key)
 values(p_tenant_id,p_contact_id,p_call_id,v_name,p_service_id,v_resource_id,v_duration,v_before,v_after,
  nullif(btrim(coalesce(p_notes,'')),''),p_starts_at,p_ends_at,p_idempotency_key)
 on conflict(tenant_id,idempotency_key) do nothing returning * into v_row;
 if v_row.id is null and p_idempotency_key is not null then
  select * into v_row from public.appointments where tenant_id=p_tenant_id and idempotency_key=p_idempotency_key;
 end if;
 if v_row.id is null then raise exception 'appointment could not be created' using errcode='P0001'; end if;
 perform private.enqueue_automation_event(p_tenant_id,'appointment.created',
  jsonb_build_object('appointment_id',v_row.id,'service_name',v_row.service_name,'starts_at',v_row.starts_at),
  'appointment.created:'||v_row.id::text);
 return v_row;
end;
$$;

create or replace function private.create_livekit_call(p_tenant_id uuid,p_room_name text)
returns jsonb language plpgsql security definer set search_path=''
as $$
declare v_call_id uuid;
begin
 perform private.assert_livekit_service_role();
 if p_room_name is null or p_room_name !~ '^[A-Za-z0-9_-]{1,128}$' then
  raise exception 'invalid room name' using errcode='22023';
 end if;
 if not exists(select 1 from public.organizations o where o.id=p_tenant_id) then
  raise exception 'organization not found' using errcode='P0002';
 end if;
 insert into public.calls(tenant_id,livekit_room_id,outcome)
 values(p_tenant_id,p_room_name,'in_progress') returning id into v_call_id;
 insert into private.livekit_room_bindings(room_name,tenant_id,call_id)
 values(p_room_name,p_tenant_id,v_call_id);
 return jsonb_build_object('call_id',v_call_id,'room_name',p_room_name,'tenant_id',p_tenant_id);
end;
$$;

create or replace function private.get_livekit_call_context(p_room_name text)
returns jsonb language plpgsql stable security definer set search_path=''
as $$
declare v jsonb;
begin
 perform private.assert_livekit_service_role();
 select jsonb_build_object(
  'tenant_id',c.tenant_id,'call_id',c.id,'outcome',c.outcome,
  'organization_name',o.name,'sector',bp.sector,'language',bp.language,
  'timezone',bp.timezone,'tone',bp.tone,'assistant_name',bp.assistant_name,
  'greeting',bp.greeting,'special_instructions',bp.special_instructions,
  'after_hours_message',bp.after_hours_message,'opening_hours',bp.opening_hours,
  'public_phone',bp.public_phone,'public_address',bp.public_address,
  'public_email',bp.public_email,'website',bp.website,'service_area',bp.service_area,
  'services',coalesce((select jsonb_agg(jsonb_build_object(
    'id',s.id,'name',s.name,'description',s.description,'duration_minutes',s.duration_minutes,
    'buffer_before_minutes',s.buffer_before_minutes,'buffer_after_minutes',s.buffer_after_minutes
   ) order by s.name) from public.service_catalog s where s.tenant_id=c.tenant_id and s.active=true),'[]'::jsonb),
  'contact_id',c.contact_id,'contact_name',ct.display_name,'contact_phone',ct.phone
 ) into v
 from private.livekit_room_bindings b
 join public.calls c on c.id=b.call_id and c.tenant_id=b.tenant_id
 join public.organizations o on o.id=c.tenant_id
 join public.business_profiles bp on bp.tenant_id=c.tenant_id
 left join public.contacts ct on ct.id=c.contact_id and ct.tenant_id=c.tenant_id
 where b.room_name=p_room_name;
 if v is null then raise exception 'room not found' using errcode='P0002'; end if;
 if v->>'outcome' <> 'in_progress' then raise exception 'call is no longer active' using errcode='55000'; end if;
 return v;
end;
$$;

create or replace function private.save_livekit_context_snapshot(p_room_name text,p_context jsonb)
returns boolean language plpgsql security definer set search_path=''
as $$
declare v_tenant uuid; v_call uuid;
begin
 perform private.assert_livekit_service_role();
 if pg_catalog.pg_column_size(coalesce(p_context,'{}'::jsonb))>16384 then
  raise exception 'context snapshot too large' using errcode='22023';
 end if;
 select tenant_id,call_id into v_tenant,v_call from private.livekit_room_bindings where room_name=p_room_name;
 if not found then raise exception 'room not found' using errcode='P0002'; end if;
 update public.calls set agent_context=coalesce(p_context,'{}'::jsonb),agent_context_updated_at=now()
 where tenant_id=v_tenant and id=v_call and outcome='in_progress';
 if not found then raise exception 'call is no longer active' using errcode='55000'; end if;
 return true;
end;
$$;

create or replace function private.record_livekit_tool_event(
 p_room_name text,p_tool_name text,p_outcome text,p_summary jsonb default '{}'::jsonb
) returns uuid language plpgsql security definer set search_path=''
as $$
declare v_tenant uuid; v_call uuid; v_id uuid;
begin
 perform private.assert_livekit_service_role();
 if length(coalesce(p_tool_name,'')) not between 1 and 80 or length(coalesce(p_outcome,'')) not between 1 and 40
  or pg_catalog.pg_column_size(coalesce(p_summary,'{}'::jsonb))>4096 then
  raise exception 'invalid tool audit event' using errcode='22023';
 end if;
 select tenant_id,call_id into v_tenant,v_call from private.livekit_room_bindings where room_name=p_room_name;
 if not found then raise exception 'room not found' using errcode='P0002'; end if;
 insert into public.livekit_tool_events(tenant_id,call_id,tool_name,outcome,summary)
 values(v_tenant,v_call,p_tool_name,p_outcome,coalesce(p_summary,'{}'::jsonb)) returning id into v_id;
 return v_id;
end;
$$;

create or replace function private.lookup_livekit_contact(p_room_name text,p_phone text)
returns jsonb language plpgsql security definer set search_path=''
as $$
declare v_tenant uuid; v_call uuid; v_digits text; v_count integer; v_contact record;
begin
 perform private.assert_livekit_service_role();
 v_digits:=regexp_replace(coalesce(p_phone,''),'[^0-9]','','g');
 if length(v_digits)<7 or length(v_digits)>20 then raise exception 'invalid phone' using errcode='22023'; end if;
 select tenant_id,call_id into v_tenant,v_call from private.livekit_room_bindings where room_name=p_room_name;
 if not found then raise exception 'room not found' using errcode='P0002'; end if;
 if not exists(select 1 from public.calls where id=v_call and tenant_id=v_tenant and outcome='in_progress') then
  raise exception 'call is no longer active' using errcode='55000';
 end if;
 select count(*) into v_count from public.contacts c
 where c.tenant_id=v_tenant and regexp_replace(coalesce(c.phone,''),'[^0-9]','','g')=v_digits;
 if v_count<>1 then return jsonb_build_object('found',false,'ambiguous',v_count>1); end if;
 select c.id,c.display_name,c.phone into v_contact from public.contacts c
 where c.tenant_id=v_tenant and regexp_replace(coalesce(c.phone,''),'[^0-9]','','g')=v_digits limit 1;
 return jsonb_build_object('found',true,'contact_id',v_contact.id,'display_name',v_contact.display_name,'phone',v_contact.phone);
end;
$$;

create or replace function private.create_livekit_contact(
 p_room_name text,p_display_name text,p_phone text,p_email text default null
) returns jsonb language plpgsql security definer set search_path=''
as $$
declare v_tenant uuid; v_call uuid; v_digits text; v_count integer; v_contact record;
begin
 perform private.assert_livekit_service_role();
 if length(btrim(coalesce(p_display_name,''))) not between 1 and 160
  or length(btrim(coalesce(p_phone,''))) not between 1 and 40
  or (p_email is not null and length(p_email)>254) then raise exception 'invalid contact' using errcode='22023'; end if;
 v_digits:=regexp_replace(coalesce(p_phone,''),'[^0-9]','','g');
 if length(v_digits)<7 then raise exception 'invalid phone' using errcode='22023'; end if;
 select tenant_id,call_id into v_tenant,v_call from private.livekit_room_bindings where room_name=p_room_name;
 if not found then raise exception 'room not found' using errcode='P0002'; end if;
 if not exists(select 1 from public.calls where id=v_call and tenant_id=v_tenant and outcome='in_progress') then
  raise exception 'call is no longer active' using errcode='55000';
 end if;
 select count(*) into v_count from public.contacts c
 where c.tenant_id=v_tenant and regexp_replace(coalesce(c.phone,''),'[^0-9]','','g')=v_digits;
 if v_count>1 then return jsonb_build_object('created',false,'linked',false,'ambiguous',true); end if;
 if v_count=1 then
  select c.id,c.display_name,c.phone into v_contact from public.contacts c
  where c.tenant_id=v_tenant and regexp_replace(coalesce(c.phone,''),'[^0-9]','','g')=v_digits limit 1;
  return jsonb_build_object('created',false,'linked',false,'requires_confirmation',true,
   'contact_id',v_contact.id,'id',v_contact.id,'display_name',v_contact.display_name,'phone',v_contact.phone);
 end if;
 insert into public.contacts(tenant_id,display_name,phone,email,source)
 values(v_tenant,btrim(p_display_name),btrim(p_phone),nullif(btrim(coalesce(p_email,'')),''),'voice_call')
 returning id,display_name,phone into v_contact;
 update public.calls set contact_id=v_contact.id where id=v_call and tenant_id=v_tenant and outcome='in_progress';
 return jsonb_build_object('created',true,'linked',true,'id',v_contact.id,'contact_id',v_contact.id,
  'display_name',v_contact.display_name,'phone',v_contact.phone);
end;
$$;

create or replace function private.confirm_livekit_contact(p_room_name text,p_contact_id uuid)
returns jsonb language plpgsql security definer set search_path=''
as $$
declare v_tenant uuid; v_call uuid; v_contact record;
begin
 perform private.assert_livekit_service_role();
 select tenant_id,call_id into v_tenant,v_call from private.livekit_room_bindings where room_name=p_room_name;
 if not found then raise exception 'room not found' using errcode='P0002'; end if;
 if not exists(select 1 from public.calls where id=v_call and tenant_id=v_tenant and outcome='in_progress') then
  raise exception 'call is no longer active' using errcode='55000';
 end if;
 select id,display_name,phone into v_contact from public.contacts
 where id=p_contact_id and tenant_id=v_tenant;
 if not found then raise exception 'contact not found' using errcode='P0002'; end if;
 update public.calls set contact_id=p_contact_id where id=v_call and tenant_id=v_tenant;
 return jsonb_build_object('linked',true,'display_name',v_contact.display_name,'phone',v_contact.phone);
end;
$$;

create or replace function private.create_livekit_service_request(
 p_room_name text,p_category text,p_description text,p_urgency text default 'normal',
 p_preferred_contact_time text default null,p_idempotency_key text default null
) returns jsonb language plpgsql security definer set search_path=''
as $$
declare v_tenant uuid; v_call uuid; v_contact uuid; v_row public.service_requests; v_created boolean;
begin
 perform private.assert_livekit_service_role();
 if length(btrim(coalesce(p_category,''))) not between 1 and 80
  or length(btrim(coalesce(p_description,''))) not between 1 and 2000
  or p_urgency not in ('low','normal','high','emergency')
  or (p_preferred_contact_time is not null and length(p_preferred_contact_time)>120) then
  raise exception 'invalid service request' using errcode='22023';
 end if;
 select tenant_id,call_id into v_tenant,v_call from private.livekit_room_bindings where room_name=p_room_name;
 if not found then raise exception 'room not found' using errcode='P0002'; end if;
 select contact_id into v_contact from public.calls where id=v_call and tenant_id=v_tenant and outcome='in_progress' for update;
 if not found then raise exception 'call is no longer active' using errcode='55000'; end if;
 if p_idempotency_key is null or length(p_idempotency_key) not between 1 and 128 then
  raise exception 'invalid idempotency key' using errcode='22023';
 end if;
 select * into v_row from public.service_requests where tenant_id=v_tenant and idempotency_key=p_idempotency_key;
 v_created:=not found;
 if v_created then
  v_row:=private.create_service_request(v_tenant,p_category,p_description,p_urgency,v_contact,v_call,p_preferred_contact_time,p_idempotency_key);
 end if;
 return jsonb_build_object('created',v_created,'already_exists',not v_created,'request_id',v_row.id,
  'status',v_row.status,'category',v_row.category,'urgency',v_row.urgency);
end;
$$;

create or replace function private.create_livekit_appointment(
 p_room_name text,p_service_id uuid,p_starts_at timestamptz,p_notes text default null,
 p_idempotency_key text default null
) returns jsonb language plpgsql security definer set search_path=''
as $$
declare v_tenant uuid; v_call uuid; v_contact uuid; v_duration integer; v_service_name text;
 v_ends_at timestamptz; v_row public.appointments; v_created boolean;
begin
 perform private.assert_livekit_service_role();
 if p_notes is not null and length(p_notes)>2000 then raise exception 'invalid appointment notes' using errcode='22023'; end if;
 if p_idempotency_key is null or length(p_idempotency_key) not between 1 and 128 then
  raise exception 'invalid idempotency key' using errcode='22023';
 end if;
 select tenant_id,call_id into v_tenant,v_call from private.livekit_room_bindings where room_name=p_room_name;
 if not found then raise exception 'room not found' using errcode='P0002'; end if;
 select contact_id into v_contact from public.calls where id=v_call and tenant_id=v_tenant and outcome='in_progress' for update;
 if not found then raise exception 'call is no longer active' using errcode='55000'; end if;
 select name,duration_minutes into v_service_name,v_duration from public.service_catalog
 where id=p_service_id and tenant_id=v_tenant and active=true;
 if not found then raise exception 'active service not found' using errcode='P0002'; end if;
 if p_starts_at is null or p_starts_at<=now() then raise exception 'invalid appointment start' using errcode='22023'; end if;
 v_ends_at:=p_starts_at+(v_duration*interval '1 minute');
 select * into v_row from public.appointments where tenant_id=v_tenant and idempotency_key=p_idempotency_key;
 v_created:=not found;
 if v_created then
  v_row:=private.create_appointment(v_tenant,v_service_name,p_starts_at,v_ends_at,p_service_id,v_contact,v_call,p_notes,p_idempotency_key);
 end if;
 return jsonb_build_object('created',v_created,'already_exists',not v_created,'appointment_id',v_row.id,
  'status',v_row.status,'service_name',v_row.service_name,'starts_at',v_row.starts_at,'ends_at',v_row.ends_at,
  'resource_id',v_row.resource_id);
end;
$$;

create or replace function private.record_livekit_call_report(
 p_room_name text,p_job_id text,p_summary text,p_results jsonb,p_started_at timestamptz,p_ended_at timestamptz
) returns jsonb language plpgsql security definer set search_path=''
as $$
declare v_tenant uuid; v_call uuid; v_old_job text; v_outcome text; v_id uuid;
begin
 perform private.assert_livekit_service_role();
 if length(coalesce(p_job_id,'')) not between 1 and 160 or (p_summary is not null and length(p_summary)>2000)
  or pg_catalog.pg_column_size(coalesce(p_results,'{}'::jsonb))>16384
  or p_ended_at is null or p_started_at is null or p_ended_at<p_started_at then
  raise exception 'invalid call report' using errcode='22023';
 end if;
 select tenant_id,call_id into v_tenant,v_call from private.livekit_room_bindings where room_name=p_room_name;
 if not found then raise exception 'room not found' using errcode='P0002'; end if;
 select agent_job_id,outcome into v_old_job,v_outcome from public.calls where id=v_call and tenant_id=v_tenant for update;
 if not found then raise exception 'call not found' using errcode='P0002'; end if;
 if v_old_job is not null and v_old_job<>p_job_id then raise exception 'conflicting call report' using errcode='23505'; end if;
 update public.calls set agent_job_id=p_job_id,summary=nullif(btrim(coalesce(p_summary,'')),''),agent_results=p_results,
  started_at=coalesce(started_at,p_started_at),ended_at=coalesce(ended_at,p_ended_at),
  outcome=case when outcome='in_progress' then 'completed' else outcome end
 where id=v_call and tenant_id=v_tenant;
 if v_outcome='in_progress' then
  insert into private.automation_events(tenant_id,event_type,payload,idempotency_key)
  values(v_tenant,'call.completed',jsonb_build_object('call_id',v_call),'call.completed:'||v_call::text)
  on conflict(tenant_id,idempotency_key) do nothing;
 end if;
 return jsonb_build_object('call_id',v_call,'summary_saved',nullif(btrim(coalesce(p_summary,'')),'') is not null,
  'structured_results_saved',p_results is not null);
end;
$$;

create or replace function private.process_livekit_webhook(
 p_event_id text,p_event_type text,p_room_name text,p_job_id text default null,
 p_job_status text default null,p_job_state_updated_at bigint default null
) returns jsonb language plpgsql security definer set search_path=''
as $$
declare v_tenant uuid; v_call uuid; v_duplicate boolean:=false; v_status text:='ignored'; v_outcome text;
begin
 perform private.assert_livekit_service_role();
 if length(coalesce(p_event_id,'')) not between 1 and 200 or length(coalesce(p_event_type,'')) not between 1 and 120 then
  raise exception 'invalid webhook event' using errcode='22023';
 end if;
 if p_room_name is not null and length(p_room_name)>128 then raise exception 'invalid room name' using errcode='22023'; end if;
 insert into private.livekit_webhook_events(event_id,event_type,room_name,processing_status)
 values(p_event_id,p_event_type,p_room_name,'ignored')
 on conflict(event_id) do nothing;
 if not found then return jsonb_build_object('duplicate',true,'status','duplicate'); end if;
 if p_room_name is null then return jsonb_build_object('duplicate',false,'status','ignored'); end if;
 select tenant_id,call_id into v_tenant,v_call from private.livekit_room_bindings where room_name=p_room_name;
 if not found then
  update private.livekit_webhook_events set processing_status='unknown_room' where event_id=p_event_id;
  return jsonb_build_object('duplicate',false,'status','unknown_room');
 end if;
 v_status:='processed';
 if p_job_id is not null and p_job_status in ('pending','running','ended') then
  update public.calls set agent_job_id=coalesce(agent_job_id,p_job_id),
   agent_job_status=case
    when p_job_state_updated_at is null or agent_job_state_updated_at is null or p_job_state_updated_at>=agent_job_state_updated_at then p_job_status
    else agent_job_status end,
   agent_job_state_updated_at=case
    when p_job_state_updated_at is null then agent_job_state_updated_at
    else greatest(coalesce(agent_job_state_updated_at,p_job_state_updated_at),p_job_state_updated_at) end
  where id=v_call and tenant_id=v_tenant and (agent_job_id is null or agent_job_id=p_job_id);
 end if;
 if p_event_type='room_finished' then
  update public.calls set ended_at=coalesce(ended_at,now()),outcome='completed'
  where id=v_call and tenant_id=v_tenant and outcome='in_progress';
  if found then
   insert into private.automation_events(tenant_id,event_type,payload,idempotency_key)
   values(v_tenant,'call.completed',jsonb_build_object('call_id',v_call),'call.completed:'||v_call::text)
   on conflict(tenant_id,idempotency_key) do nothing;
  end if;
 end if;
 update private.livekit_webhook_events set processing_status=v_status where event_id=p_event_id;
 return jsonb_build_object('duplicate',false,'status',v_status);
end;
$$;

-- Public REST wrappers: SECURITY INVOKER, callable only by the server key's role.
create or replace function public.client_one_livekit_create_call(p_tenant_id uuid,p_room_name text)
returns jsonb language sql security invoker set search_path=''
as $$ select private.create_livekit_call(p_tenant_id,p_room_name); $$;
create or replace function public.client_one_livekit_get_context(p_room_name text)
returns jsonb language sql stable security invoker set search_path=''
as $$ select private.get_livekit_call_context(p_room_name); $$;
create or replace function public.client_one_livekit_save_context(p_room_name text,p_context jsonb)
returns boolean language sql security invoker set search_path=''
as $$ select private.save_livekit_context_snapshot(p_room_name,p_context); $$;
create or replace function public.client_one_livekit_record_tool_event(p_room_name text,p_tool_name text,p_outcome text,p_summary jsonb default '{}'::jsonb)
returns uuid language sql security invoker set search_path=''
as $$ select private.record_livekit_tool_event(p_room_name,p_tool_name,p_outcome,p_summary); $$;
create or replace function public.client_one_livekit_lookup_contact(p_room_name text,p_phone text)
returns jsonb language sql security invoker set search_path=''
as $$ select private.lookup_livekit_contact(p_room_name,p_phone); $$;
create or replace function public.client_one_livekit_create_contact(p_room_name text,p_display_name text,p_phone text,p_email text default null)
returns jsonb language sql security invoker set search_path=''
as $$ select private.create_livekit_contact(p_room_name,p_display_name,p_phone,p_email); $$;
create or replace function public.client_one_livekit_confirm_contact(p_room_name text,p_contact_id uuid)
returns jsonb language sql security invoker set search_path=''
as $$ select private.confirm_livekit_contact(p_room_name,p_contact_id); $$;
create or replace function public.client_one_livekit_create_request(p_room_name text,p_category text,p_description text,p_urgency text default 'normal',p_preferred_contact_time text default null,p_idempotency_key text default null)
returns jsonb language sql security invoker set search_path=''
as $$ select private.create_livekit_service_request(p_room_name,p_category,p_description,p_urgency,p_preferred_contact_time,p_idempotency_key); $$;
create or replace function public.client_one_livekit_create_appointment(p_room_name text,p_service_id uuid,p_starts_at timestamptz,p_notes text default null,p_idempotency_key text default null)
returns jsonb language sql security invoker set search_path=''
as $$ select private.create_livekit_appointment(p_room_name,p_service_id,p_starts_at,p_notes,p_idempotency_key); $$;
create or replace function public.client_one_livekit_record_report(p_room_name text,p_job_id text,p_summary text,p_results jsonb,p_started_at timestamptz,p_ended_at timestamptz)
returns jsonb language sql security invoker set search_path=''
as $$ select private.record_livekit_call_report(p_room_name,p_job_id,p_summary,p_results,p_started_at,p_ended_at); $$;
create or replace function public.client_one_livekit_process_webhook(p_event_id text,p_event_type text,p_room_name text,p_job_id text default null,p_job_status text default null,p_job_state_updated_at bigint default null)
returns jsonb language sql security invoker set search_path=''
as $$ select private.process_livekit_webhook(p_event_id,p_event_type,p_room_name,p_job_id,p_job_status,p_job_state_updated_at); $$;

revoke all on function private.create_livekit_call(uuid,text) from public,anon,authenticated;
revoke all on function private.get_livekit_call_context(text) from public,anon,authenticated;
revoke all on function private.save_livekit_context_snapshot(text,jsonb) from public,anon,authenticated;
revoke all on function private.record_livekit_tool_event(text,text,text,jsonb) from public,anon,authenticated;
revoke all on function private.lookup_livekit_contact(text,text) from public,anon,authenticated;
revoke all on function private.create_livekit_contact(text,text,text,text) from public,anon,authenticated;
revoke all on function private.confirm_livekit_contact(text,uuid) from public,anon,authenticated;
revoke all on function private.create_livekit_service_request(text,text,text,text,text,text) from public,anon,authenticated;
revoke all on function private.create_livekit_appointment(text,uuid,timestamptz,text,text) from public,anon,authenticated;
revoke all on function private.record_livekit_call_report(text,text,text,jsonb,timestamptz,timestamptz) from public,anon,authenticated;
revoke all on function private.process_livekit_webhook(text,text,text,text,text,bigint) from public,anon,authenticated;
grant execute on function private.create_livekit_call(uuid,text) to service_role;
grant execute on function private.get_livekit_call_context(text) to service_role;
grant execute on function private.save_livekit_context_snapshot(text,jsonb) to service_role;
grant execute on function private.record_livekit_tool_event(text,text,text,jsonb) to service_role;
grant execute on function private.lookup_livekit_contact(text,text) to service_role;
grant execute on function private.create_livekit_contact(text,text,text,text) to service_role;
grant execute on function private.confirm_livekit_contact(text,uuid) to service_role;
grant execute on function private.create_livekit_service_request(text,text,text,text,text,text) to service_role;
grant execute on function private.create_livekit_appointment(text,uuid,timestamptz,text,text) to service_role;
grant execute on function private.record_livekit_call_report(text,text,text,jsonb,timestamptz,timestamptz) to service_role;
grant execute on function private.process_livekit_webhook(text,text,text,text,text,bigint) to service_role;

revoke all on function public.client_one_livekit_create_call(uuid,text) from public,anon,authenticated;
revoke all on function public.client_one_livekit_get_context(text) from public,anon,authenticated;
revoke all on function public.client_one_livekit_save_context(text,jsonb) from public,anon,authenticated;
revoke all on function public.client_one_livekit_record_tool_event(text,text,text,jsonb) from public,anon,authenticated;
revoke all on function public.client_one_livekit_lookup_contact(text,text) from public,anon,authenticated;
revoke all on function public.client_one_livekit_create_contact(text,text,text,text) from public,anon,authenticated;
revoke all on function public.client_one_livekit_confirm_contact(text,uuid) from public,anon,authenticated;
revoke all on function public.client_one_livekit_create_request(text,text,text,text,text,text) from public,anon,authenticated;
revoke all on function public.client_one_livekit_create_appointment(text,uuid,timestamptz,text,text) from public,anon,authenticated;
revoke all on function public.client_one_livekit_record_report(text,text,text,jsonb,timestamptz,timestamptz) from public,anon,authenticated;
revoke all on function public.client_one_livekit_process_webhook(text,text,text,text,text,bigint) from public,anon,authenticated;
grant execute on function public.client_one_livekit_create_call(uuid,text) to service_role;
grant execute on function public.client_one_livekit_get_context(text) to service_role;
grant execute on function public.client_one_livekit_save_context(text,jsonb) to service_role;
grant execute on function public.client_one_livekit_record_tool_event(text,text,text,jsonb) to service_role;
grant execute on function public.client_one_livekit_lookup_contact(text,text) to service_role;
grant execute on function public.client_one_livekit_create_contact(text,text,text,text) to service_role;
grant execute on function public.client_one_livekit_confirm_contact(text,uuid) to service_role;
grant execute on function public.client_one_livekit_create_request(text,text,text,text,text,text) to service_role;
grant execute on function public.client_one_livekit_create_appointment(text,uuid,timestamptz,text,text) to service_role;
grant execute on function public.client_one_livekit_record_report(text,text,text,jsonb,timestamptz,timestamptz) to service_role;
grant execute on function public.client_one_livekit_process_webhook(text,text,text,text,text,bigint) to service_role;
