revoke insert,update,delete on public.service_requests from authenticated;
revoke insert,update,delete on public.appointments from authenticated;
grant select on public.service_requests,public.appointments to authenticated;

create or replace function public.create_service_request(
 p_tenant_id uuid,p_category text,p_description text,p_urgency text default 'normal',
 p_contact_id uuid default null,p_call_id uuid default null,
 p_preferred_contact_time text default null,p_idempotency_key text default null
) returns public.service_requests language plpgsql security definer set search_path=''
as $$
declare v_row public.service_requests; v_created boolean:=false;
begin
 if auth.uid() is null or not private.has_org_role(p_tenant_id,array['owner','admin','operator']) then raise exception 'insufficient permissions' using errcode='42501'; end if;
 if p_idempotency_key is not null then
  select * into v_row from public.service_requests where tenant_id=p_tenant_id and idempotency_key=p_idempotency_key;
  if found then return v_row; end if;
 end if;
 insert into public.service_requests(tenant_id,category,description,urgency,contact_id,call_id,preferred_contact_time,idempotency_key)
 values(p_tenant_id,btrim(p_category),btrim(p_description),p_urgency,p_contact_id,p_call_id,nullif(btrim(coalesce(p_preferred_contact_time,'')),''),p_idempotency_key)
 on conflict(tenant_id,idempotency_key) do nothing returning * into v_row;
 if v_row.id is not null then v_created:=true;
 elsif p_idempotency_key is not null then select * into v_row from public.service_requests where tenant_id=p_tenant_id and idempotency_key=p_idempotency_key; end if;
 if v_row.id is null then raise exception 'service request could not be created' using errcode='P0001'; end if;
 if v_created then perform private.enqueue_automation_event(p_tenant_id,'service_request.created',jsonb_build_object('request_id',v_row.id,'category',v_row.category,'urgency',v_row.urgency),'service_request.created:'||v_row.id::text); end if;
 return v_row;
end;
$$;

create or replace function public.update_service_request_status(p_tenant_id uuid,p_request_id uuid,p_status text)
returns public.service_requests language plpgsql security definer set search_path=''
as $$
declare v_row public.service_requests; v_previous text;
begin
 if auth.uid() is null or not private.has_org_role(p_tenant_id,array['owner','admin','operator']) then raise exception 'insufficient permissions' using errcode='42501'; end if;
 select * into v_row from public.service_requests where tenant_id=p_tenant_id and id=p_request_id for update;
 if not found then raise exception 'service request not found' using errcode='P0002'; end if;
 v_previous:=v_row.status;
 if not ((v_previous='new' and p_status in ('in_progress','cancelled')) or (v_previous='in_progress' and p_status in ('waiting','resolved','cancelled')) or (v_previous='waiting' and p_status in ('in_progress','resolved','cancelled'))) then
  raise exception 'invalid request status transition' using errcode='22023';
 end if;
 update public.service_requests set status=p_status where tenant_id=p_tenant_id and id=p_request_id returning * into v_row;
 perform private.enqueue_automation_event(p_tenant_id,'service_request.status_changed',jsonb_build_object('request_id',v_row.id,'previous_status',v_previous,'status',v_row.status),'service_request.status_changed:'||v_row.id::text||':'||extract(epoch from v_row.updated_at)::text);
 return v_row;
end;
$$;

create or replace function public.create_appointment(
 p_tenant_id uuid,p_service_name text,p_starts_at timestamptz,p_ends_at timestamptz,
 p_service_id uuid default null,p_contact_id uuid default null,p_call_id uuid default null,
 p_notes text default null,p_idempotency_key text default null
) returns public.appointments language plpgsql security definer set search_path=''
as $$
declare v_row public.appointments; v_name text:=nullif(btrim(coalesce(p_service_name,'')),''); v_duration integer; v_before integer:=0; v_after integer:=0; v_resource_id uuid; v_resource record; v_active_technicians integer;
begin
 if auth.uid() is null or not private.has_org_role(p_tenant_id,array['owner','admin','operator']) then raise exception 'insufficient permissions' using errcode='42501'; end if;
 if p_idempotency_key is not null then select * into v_row from public.appointments where tenant_id=p_tenant_id and idempotency_key=p_idempotency_key; if found then return v_row; end if; end if;
 if p_starts_at<=now() or p_ends_at<=p_starts_at or p_ends_at-p_starts_at>interval '12 hours' then raise exception 'invalid appointment interval' using errcode='22023'; end if;
 if p_service_id is not null then
  select s.name,s.duration_minutes,s.buffer_before_minutes,s.buffer_after_minutes into v_name,v_duration,v_before,v_after from public.service_catalog s where s.id=p_service_id and s.tenant_id=p_tenant_id and s.active=true;
  if not found then raise exception 'active service not found' using errcode='P0002'; end if;
  if p_ends_at<>p_starts_at+(v_duration*interval '1 minute') then raise exception 'appointment duration does not match service' using errcode='22023'; end if;
 else
  v_duration:=floor(extract(epoch from (p_ends_at-p_starts_at))/60)::integer;
  if v_name is null or v_duration<5 or v_duration>720 then raise exception 'service name and valid duration are required' using errcode='22023'; end if;
 end if;
 select count(*) into v_active_technicians from public.schedulable_resources r where r.tenant_id=p_tenant_id and r.active=true and r.kind='technician';
 if v_active_technicians>0 then
  for v_resource in
   select r.id from public.schedulable_resources r
   where r.tenant_id=p_tenant_id and r.active=true and r.kind='technician'
    and (p_service_id is null or not exists(select 1 from public.service_resource_eligibility e where e.tenant_id=p_tenant_id and e.service_id=p_service_id)
     or exists(select 1 from public.service_resource_eligibility e where e.tenant_id=p_tenant_id and e.service_id=p_service_id and e.resource_id=r.id))
   order by (select count(*) from public.appointments a where a.tenant_id=p_tenant_id and a.resource_id=r.id and a.status='scheduled') asc,r.name asc
  loop
   perform pg_advisory_xact_lock(hashtextextended(p_tenant_id::text||':'||v_resource.id::text,0));
   if not exists(select 1 from public.appointments a where a.tenant_id=p_tenant_id and a.resource_id=v_resource.id and a.status='scheduled' and tstzrange(a.occupied_start,a.occupied_end,'[)') && tstzrange(p_starts_at-(v_before*interval '1 minute'),p_ends_at+(v_after*interval '1 minute'),'[)')) then v_resource_id:=v_resource.id; exit; end if;
  end loop;
  if v_resource_id is null then raise exception 'no eligible resource is available' using errcode='23P01'; end if;
 else
  perform pg_advisory_xact_lock(hashtextextended(p_tenant_id::text,0));
  if exists(select 1 from public.appointments a where a.tenant_id=p_tenant_id and a.status='scheduled' and tstzrange(a.occupied_start,a.occupied_end,'[)') && tstzrange(p_starts_at-(v_before*interval '1 minute'),p_ends_at+(v_after*interval '1 minute'),'[)')) then raise exception 'appointment interval is not available' using errcode='23P01'; end if;
 end if;
 insert into public.appointments(tenant_id,contact_id,call_id,service_name,service_id,resource_id,duration_minutes,buffer_before_minutes,buffer_after_minutes,notes,starts_at,ends_at,idempotency_key)
 values(p_tenant_id,p_contact_id,p_call_id,v_name,p_service_id,v_resource_id,v_duration,v_before,v_after,nullif(btrim(coalesce(p_notes,'')),''),p_starts_at,p_ends_at,p_idempotency_key)
 on conflict(tenant_id,idempotency_key) do nothing returning * into v_row;
 if v_row.id is null and p_idempotency_key is not null then select * into v_row from public.appointments where tenant_id=p_tenant_id and idempotency_key=p_idempotency_key; end if;
 if v_row.id is null then raise exception 'appointment could not be created' using errcode='P0001'; end if;
 perform private.enqueue_automation_event(p_tenant_id,'appointment.created',jsonb_build_object('appointment_id',v_row.id,'service_name',v_row.service_name,'starts_at',v_row.starts_at),'appointment.created:'||v_row.id::text);
 return v_row;
end;
$$;

create or replace function public.reschedule_appointment(p_tenant_id uuid,p_appointment_id uuid,p_starts_at timestamptz,p_ends_at timestamptz,p_notes text default null)
returns public.appointments language plpgsql security definer set search_path=''
as $$
declare v_row public.appointments; v_duration integer;
begin
 if auth.uid() is null or not private.has_org_role(p_tenant_id,array['owner','admin','operator']) then raise exception 'insufficient permissions' using errcode='42501'; end if;
 if p_starts_at<=now() or p_ends_at<=p_starts_at or p_ends_at-p_starts_at>interval '12 hours' then raise exception 'invalid appointment interval' using errcode='22023'; end if;
 select * into v_row from public.appointments where tenant_id=p_tenant_id and id=p_appointment_id for update;
 if not found then raise exception 'appointment not found' using errcode='P0002'; end if;
 if v_row.status<>'scheduled' then raise exception 'appointment is not scheduled' using errcode='22023'; end if;
 v_duration:=floor(extract(epoch from (p_ends_at-p_starts_at))/60)::integer;
 if v_duration<5 or v_duration>720 or (v_row.duration_minutes is not null and v_duration<>v_row.duration_minutes) then raise exception 'rescheduled interval must preserve the appointment duration' using errcode='22023'; end if;
 update public.appointments set starts_at=p_starts_at,ends_at=p_ends_at,duration_minutes=v_duration,notes=case when p_notes is null then notes else nullif(btrim(p_notes),'') end where tenant_id=p_tenant_id and id=p_appointment_id returning * into v_row;
 perform private.enqueue_automation_event(p_tenant_id,'appointment.rescheduled',jsonb_build_object('appointment_id',v_row.id,'starts_at',v_row.starts_at),'appointment.rescheduled:'||v_row.id::text||':'||extract(epoch from v_row.updated_at)::text);
 return v_row;
end;
$$;

create or replace function public.cancel_appointment(p_tenant_id uuid,p_appointment_id uuid)
returns public.appointments language plpgsql security definer set search_path=''
as $$
declare v_row public.appointments;
begin
 if auth.uid() is null or not private.has_org_role(p_tenant_id,array['owner','admin','operator']) then raise exception 'insufficient permissions' using errcode='42501'; end if;
 select * into v_row from public.appointments where tenant_id=p_tenant_id and id=p_appointment_id for update;
 if not found then raise exception 'appointment not found' using errcode='P0002'; end if;
 if v_row.status<>'scheduled' then raise exception 'appointment is not scheduled' using errcode='22023'; end if;
 update public.appointments set status='cancelled' where tenant_id=p_tenant_id and id=p_appointment_id returning * into v_row;
 perform private.enqueue_automation_event(p_tenant_id,'appointment.cancelled',jsonb_build_object('appointment_id',v_row.id),'appointment.cancelled:'||v_row.id::text||':'||extract(epoch from v_row.updated_at)::text);
 return v_row;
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