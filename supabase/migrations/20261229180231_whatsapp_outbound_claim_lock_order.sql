-- Correct SELECT clause ordering for PostgreSQL's row-locking queue claim.
create or replace function private.claim_whatsapp_outbound(p_limit integer default 10)
returns jsonb language plpgsql security definer set search_path=''
as $$
declare v_item public.whatsapp_outbound_messages%rowtype; v_conversation public.whatsapp_conversations%rowtype;
 v_latest_consent public.whatsapp_consent_events%rowtype; v_last_inbound bigint; v_token uuid; v_jobs jsonb:='[]'::jsonb; v_now timestamptz:=now();
begin
 if coalesce(current_setting('request.jwt.claim.role',true),'')<>'service_role' then raise exception 'WhatsApp service authentication required' using errcode='42501'; end if;
 if p_limit is null or p_limit<1 or p_limit>25 then raise exception 'invalid outbound claim limit' using errcode='22023'; end if;
 update public.whatsapp_outbound_messages set status='failed',last_error_code='max_attempts_exhausted',lease_token=null,locked_until=null where attempt_count>=8 and (status='queued' or (status='processing' and locked_until<=v_now));
 update public.whatsapp_outbound_messages set status='failed',last_error_code='delivery_unknown_after_lease_expiry',lease_token=null,locked_until=null where status='processing' and locked_until<=v_now;
 for v_item in select * from public.whatsapp_outbound_messages where status='queued' and available_at<=v_now and attempt_count<8 order by created_at,id limit p_limit for update skip locked loop
  select * into v_conversation from public.whatsapp_conversations where id=v_item.conversation_id and tenant_id=v_item.tenant_id and status='open';
  if not found or not exists(select 1 from public.whatsapp_phone_bindings b where b.phone_number_id=v_item.phone_number_id and b.tenant_id=v_item.tenant_id and b.status='active') then update public.whatsapp_outbound_messages set status='suppressed',last_error_code='conversation_or_binding_unavailable' where id=v_item.id; continue; end if;
  select * into v_latest_consent from public.whatsapp_consent_events where tenant_id=v_item.tenant_id and phone_number_id=v_item.phone_number_id and customer_wa_id=v_item.recipient_wa_id order by occurred_at desc,recorded_at desc,id desc limit 1;
  if found and v_latest_consent.decision='opt_out' then update public.whatsapp_outbound_messages set status='suppressed',last_error_code='recipient_opted_out' where id=v_item.id; continue; end if;
  if v_item.send_mode='service' then
   select max(provider_timestamp) into v_last_inbound from public.whatsapp_messages where tenant_id=v_item.tenant_id and conversation_id=v_item.conversation_id and direction='inbound';
   if v_last_inbound is null or pg_catalog.to_timestamp(v_last_inbound)<=v_now-interval '24 hours' or pg_catalog.to_timestamp(v_last_inbound)>v_now then update public.whatsapp_outbound_messages set status='suppressed',last_error_code='service_window_expired' where id=v_item.id; continue; end if;
  else
   if not exists(select 1 from public.whatsapp_templates t where t.tenant_id=v_item.tenant_id and t.phone_number_id=v_item.phone_number_id and t.template_name=v_item.template_name and t.language_code=v_item.template_language and t.purpose=v_item.purpose and t.approval_status='approved')
    or not exists(select 1 from public.whatsapp_consent_events c where c.tenant_id=v_item.tenant_id and c.phone_number_id=v_item.phone_number_id and c.customer_wa_id=v_item.recipient_wa_id and c.purpose=v_item.purpose and c.decision='opt_in' and c.occurred_at<=v_now and not exists(select 1 from public.whatsapp_consent_events later where later.tenant_id=c.tenant_id and later.phone_number_id=c.phone_number_id and later.customer_wa_id=c.customer_wa_id and later.purpose=c.purpose and (later.occurred_at,later.recorded_at,later.id)>(c.occurred_at,c.recorded_at,c.id))) then update public.whatsapp_outbound_messages set status='suppressed',last_error_code='template_or_consent_unavailable' where id=v_item.id; continue; end if;
  end if;
  v_token:=gen_random_uuid();
  update public.whatsapp_outbound_messages set status='processing',attempt_count=attempt_count+1,lease_token=v_token,locked_until=v_now+interval '90 seconds' where id=v_item.id returning * into v_item;
  v_jobs:=v_jobs||pg_catalog.jsonb_build_array(pg_catalog.jsonb_build_object('outbound_id',v_item.id,'lease_token',v_token,'tenant_id',v_item.tenant_id,'phone_number_id',v_item.phone_number_id,'recipient_wa_id',v_item.recipient_wa_id,'send_mode',v_item.send_mode,'message_type',v_item.message_type,'text_body',v_item.text_body,'template_name',v_item.template_name,'template_language',v_item.template_language,'template_parameters',v_item.template_parameters,'attempt_count',v_item.attempt_count));
 end loop;
 return v_jobs;
end; $$;
