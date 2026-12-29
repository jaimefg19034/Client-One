-- Recheck global opt-out precedence for template sends.
create or replace function private.enqueue_whatsapp_outbound(
 p_tenant_id uuid,p_conversation_id uuid,p_send_mode text,p_text_body text,p_template_name text,
 p_template_language text,p_purpose text,p_template_parameters jsonb,p_idempotency_key text
) returns jsonb language plpgsql security definer set search_path=''
as $$
declare v_conversation public.whatsapp_conversations%rowtype; v_template public.whatsapp_templates%rowtype;
 v_last_inbound bigint; v_latest_consent public.whatsapp_consent_events%rowtype; v_id uuid;
 v_existing public.whatsapp_outbound_messages%rowtype; v_now timestamptz:=now();
begin
 if coalesce(current_setting('request.jwt.claim.role',true),'')<>'service_role' then raise exception 'WhatsApp service authentication required' using errcode='42501'; end if;
 if p_tenant_id is null or p_conversation_id is null or p_send_mode is null or p_send_mode not in ('service','template') or p_idempotency_key is null or p_idempotency_key !~ '^[A-Za-z0-9._:-]{8,160}$' or p_template_parameters is null or jsonb_typeof(p_template_parameters)<>'array' or pg_catalog.octet_length(p_template_parameters::text)>8192 then raise exception 'invalid outbound message request' using errcode='22023'; end if;
 select * into v_conversation from public.whatsapp_conversations where id=p_conversation_id and tenant_id=p_tenant_id and status='open' for update;
 if not found then raise exception 'open WhatsApp conversation not found' using errcode='P0002'; end if;
 if not exists(select 1 from public.whatsapp_phone_bindings b where b.phone_number_id=v_conversation.phone_number_id and b.tenant_id=p_tenant_id and b.status='active') then raise exception 'active WhatsApp phone binding not found' using errcode='P0002'; end if;
 perform pg_catalog.pg_advisory_xact_lock(pg_catalog.hashtextextended(p_tenant_id::text||':wa-outbound:'||p_idempotency_key,0));
 select * into v_existing from public.whatsapp_outbound_messages where tenant_id=p_tenant_id and idempotency_key=p_idempotency_key;
 if found then
  if v_existing.conversation_id<>p_conversation_id or v_existing.send_mode<>p_send_mode or v_existing.text_body is distinct from p_text_body or v_existing.template_name is distinct from p_template_name or v_existing.template_language is distinct from p_template_language or v_existing.purpose is distinct from p_purpose or v_existing.template_parameters is distinct from p_template_parameters then raise exception 'WhatsApp outbound idempotency conflict' using errcode='22023'; end if;
  return pg_catalog.jsonb_build_object('duplicate',true,'outbound_id',v_existing.id,'status',v_existing.status);
 end if;
 select max(m.provider_timestamp) into v_last_inbound from public.whatsapp_messages m where m.tenant_id=p_tenant_id and m.conversation_id=p_conversation_id and m.direction='inbound';
 if p_send_mode='service' then
  if p_text_body is null or length(btrim(p_text_body)) not between 1 and 4096 or p_template_name is not null or p_template_language is not null or p_purpose is not null then raise exception 'invalid service message' using errcode='22023'; end if;
  if v_last_inbound is null or pg_catalog.to_timestamp(v_last_inbound)<=v_now-interval '24 hours' or pg_catalog.to_timestamp(v_last_inbound)>v_now then raise exception 'WhatsApp customer service window is not open' using errcode='55000'; end if;
 else
  if p_text_body is not null or p_template_name is null or p_template_name !~ '^[a-z0-9_]{1,128}$' or p_template_language is null or p_template_language !~ '^[a-z]{2,3}(_[A-Z]{2})?$' or p_purpose is null or p_purpose not in ('utility','marketing') then raise exception 'invalid template message' using errcode='22023'; end if;
  select * into v_template from public.whatsapp_templates t where t.tenant_id=p_tenant_id and t.phone_number_id=v_conversation.phone_number_id and t.template_name=p_template_name and t.language_code=p_template_language and t.purpose=p_purpose and t.approval_status='approved';
  if not found then raise exception 'approved WhatsApp template not found' using errcode='55000'; end if;
  select * into v_latest_consent from public.whatsapp_consent_events where tenant_id=p_tenant_id and phone_number_id=v_conversation.phone_number_id and customer_wa_id=v_conversation.customer_wa_id and purpose=p_purpose order by occurred_at desc,recorded_at desc,id desc limit 1;
  if not found or v_latest_consent.decision<>'opt_in' or v_latest_consent.occurred_at>v_now then raise exception 'active WhatsApp template opt-in is required' using errcode='55000'; end if;
 end if;
 select * into v_latest_consent from public.whatsapp_consent_events where tenant_id=p_tenant_id and phone_number_id=v_conversation.phone_number_id and customer_wa_id=v_conversation.customer_wa_id order by occurred_at desc,recorded_at desc,id desc limit 1;
 if found and v_latest_consent.decision='opt_out' then raise exception 'recipient opted out of automated WhatsApp messages' using errcode='55000'; end if;
 insert into public.whatsapp_outbound_messages(tenant_id,conversation_id,phone_number_id,recipient_wa_id,send_mode,message_type,text_body,template_name,template_language,template_parameters,purpose,idempotency_key)
 values(p_tenant_id,p_conversation_id,v_conversation.phone_number_id,v_conversation.customer_wa_id,p_send_mode,case when p_send_mode='service' then 'text' else 'template' end,p_text_body,p_template_name,p_template_language,p_template_parameters,p_purpose,p_idempotency_key) returning id into v_id;
 return pg_catalog.jsonb_build_object('duplicate',false,'outbound_id',v_id,'status','queued');
end; $$;
