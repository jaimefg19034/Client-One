
create or replace function private.finish_livekit_call(
 p_room_name text,p_outcome text,p_summary text default null
) returns jsonb
language plpgsql security definer set search_path=''
as $$
declare v_tenant uuid; v_call uuid; v_old_outcome text; v_row public.calls;
begin
 perform private.assert_livekit_service_role();
 if p_outcome not in ('completed','missed','failed') or (p_summary is not null and length(p_summary)>2000) then
  raise exception 'invalid terminal call state' using errcode='22023';
 end if;
 select tenant_id,call_id into v_tenant,v_call from private.livekit_room_bindings where room_name=p_room_name;
 if not found then raise exception 'room not found' using errcode='P0002'; end if;
 select outcome into v_old_outcome from public.calls where id=v_call and tenant_id=v_tenant for update;
 if not found then raise exception 'call not found' using errcode='P0002'; end if;
 if v_old_outcome='in_progress' then
  update public.calls set outcome=p_outcome,ended_at=now(),
   summary=coalesce(nullif(btrim(coalesce(p_summary,'')),''),summary)
  where id=v_call and tenant_id=v_tenant returning * into v_row;
  insert into private.automation_events(tenant_id,event_type,payload,idempotency_key)
  values(v_tenant,case when p_outcome='failed' then 'call.failed' else 'call.completed' end,
   jsonb_build_object('call_id',v_call,'outcome',p_outcome),
   'call.terminal:'||v_call::text)
  on conflict(tenant_id,idempotency_key) do nothing;
 else
  select * into v_row from public.calls where id=v_call and tenant_id=v_tenant;
 end if;
 return jsonb_build_object('call_id',v_call,'outcome',v_row.outcome,'ended_at',v_row.ended_at);
end;
$$;
create or replace function public.client_one_livekit_finish_call(p_room_name text,p_outcome text,p_summary text default null)
returns jsonb language sql security invoker set search_path=''
as $$ select private.finish_livekit_call(p_room_name,p_outcome,p_summary); $$;
revoke all on function private.finish_livekit_call(text,text,text) from public,anon,authenticated;
grant execute on function private.finish_livekit_call(text,text,text) to service_role;
revoke all on function public.client_one_livekit_finish_call(text,text,text) from public,anon,authenticated;
grant execute on function public.client_one_livekit_finish_call(text,text,text) to service_role;
