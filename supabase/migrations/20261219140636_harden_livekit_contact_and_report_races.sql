
create or replace function private.create_livekit_contact(
 p_room_name text,p_display_name text,p_phone text,p_email text default null
) returns jsonb language plpgsql security definer set search_path=''
as $$
declare v_tenant uuid; v_call uuid; v_digits text; v_count integer; v_contact record; v_outcome text;
begin
 perform private.assert_livekit_service_role();
 if length(btrim(coalesce(p_display_name,''))) not between 1 and 160
  or length(btrim(coalesce(p_phone,''))) not between 1 and 40
  or (p_email is not null and length(p_email)>254) then raise exception 'invalid contact' using errcode='22023'; end if;
 v_digits:=regexp_replace(coalesce(p_phone,''),'[^0-9]','','g');
 if length(v_digits)<7 then raise exception 'invalid phone' using errcode='22023'; end if;
 select tenant_id,call_id into v_tenant,v_call from private.livekit_room_bindings where room_name=p_room_name;
 if not found then raise exception 'room not found' using errcode='P0002'; end if;
 perform pg_advisory_xact_lock(hashtextextended(v_tenant::text||':phone:'||v_digits,0));
 select outcome into v_outcome from public.calls where id=v_call and tenant_id=v_tenant for update;
 if not found then raise exception 'call not found' using errcode='P0002'; end if;
 if v_outcome<>'in_progress' then raise exception 'call is no longer active' using errcode='55000'; end if;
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
 if not found then raise exception 'call is no longer active' using errcode='55000'; end if;
 return jsonb_build_object('created',true,'linked',true,'id',v_contact.id,'contact_id',v_contact.id,
  'display_name',v_contact.display_name,'phone',v_contact.phone);
end;
$$;

create or replace function private.confirm_livekit_contact(p_room_name text,p_contact_id uuid)
returns jsonb language plpgsql security definer set search_path=''
as $$
declare v_tenant uuid; v_call uuid; v_contact record; v_outcome text;
begin
 perform private.assert_livekit_service_role();
 select tenant_id,call_id into v_tenant,v_call from private.livekit_room_bindings where room_name=p_room_name;
 if not found then raise exception 'room not found' using errcode='P0002'; end if;
 select outcome into v_outcome from public.calls where id=v_call and tenant_id=v_tenant for update;
 if not found then raise exception 'call not found' using errcode='P0002'; end if;
 if v_outcome<>'in_progress' then raise exception 'call is no longer active' using errcode='55000'; end if;
 select id,display_name,phone into v_contact from public.contacts
 where id=p_contact_id and tenant_id=v_tenant;
 if not found then raise exception 'contact not found' using errcode='P0002'; end if;
 update public.calls set contact_id=p_contact_id where id=v_call and tenant_id=v_tenant and outcome='in_progress';
 if not found then raise exception 'call is no longer active' using errcode='55000'; end if;
 return jsonb_build_object('linked',true,'display_name',v_contact.display_name,'phone',v_contact.phone);
end;
$$;

create or replace function private.record_livekit_call_report(
 p_room_name text,p_job_id text,p_summary text,p_results jsonb,p_started_at timestamptz,p_ended_at timestamptz
) returns jsonb language plpgsql security definer set search_path=''
as $$
declare v_tenant uuid; v_call uuid; v_old_job text; v_outcome text;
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
 update public.calls set agent_job_id=p_job_id,
  summary=nullif(btrim(coalesce(p_summary,'')),''),
  agent_results=p_results,
  ended_at=p_ended_at,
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

grant execute on function private.create_livekit_contact(text,text,text,text) to service_role;
grant execute on function private.confirm_livekit_contact(text,uuid) to service_role;
grant execute on function private.record_livekit_call_report(text,text,text,jsonb,timestamptz,timestamptz) to service_role;
