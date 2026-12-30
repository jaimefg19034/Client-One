CREATE OR REPLACE FUNCTION private.apply_whatsapp_delivery_status(
 p_phone_number_id text,
 p_provider_message_id text,
 p_recipient_wa_id text,
 p_provider_timestamp bigint,
 p_status text,
 p_error_code integer DEFAULT NULL
) RETURNS jsonb
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path TO ''
AS $function$
declare
 v_tenant_id uuid;
 v_message record;
 v_next_status text;
 v_now timestamptz:=now();
 v_event_key text;
begin
 if coalesce(current_setting('request.jwt.claim.role',true),'') <> 'service_role' then
  raise exception 'WhatsApp service authentication required' using errcode='42501';
 end if;
 if p_phone_number_id is null or p_phone_number_id !~ '^[0-9]{1,32}$'
  or p_provider_message_id is null or p_provider_message_id !~ '^[A-Za-z0-9._:-]{1,254}={0,2}$'
  or p_recipient_wa_id is null or p_recipient_wa_id !~ '^[0-9]{6,20}$'
  or p_provider_timestamp is null or p_provider_timestamp<=0
  or p_status is null or p_status not in ('sent','delivered','read','failed')
  or (p_error_code is not null and p_error_code<0) then
  raise exception 'invalid WhatsApp delivery status' using errcode='22023';
 end if;
 select b.tenant_id into v_tenant_id
 from public.whatsapp_phone_bindings b
 where b.phone_number_id=p_phone_number_id and b.status='active';
 if v_tenant_id is null then
  raise exception 'active WhatsApp phone binding not found' using errcode='P0002';
 end if;
 perform pg_catalog.pg_advisory_xact_lock(
  pg_catalog.hashtextextended(v_tenant_id::text||':whatsapp-status:'||p_provider_message_id,0)
 );
 select m.id,m.delivery_status,m.direction,c.customer_wa_id,c.phone_number_id
 into v_message
 from public.whatsapp_messages m
 join public.whatsapp_conversations c
  on c.id=m.conversation_id and c.tenant_id=m.tenant_id
 where m.tenant_id=v_tenant_id and m.provider_message_id=p_provider_message_id
 for update of m;
 if not found then
  raise exception 'WhatsApp outbound message not found' using errcode='P0002';
 end if;
 if v_message.direction<>'outbound'
  or v_message.customer_wa_id<>p_recipient_wa_id
  or v_message.phone_number_id<>p_phone_number_id then
  raise exception 'WhatsApp delivery status identity mismatch' using errcode='22023';
 end if;

 v_next_status:=v_message.delivery_status;
 -- Delivery confirmations are stronger evidence than a late failure receipt.
 -- A read receipt is the highest state; delivered may recover a prior failed state.
 if p_status='read' then
  v_next_status:='read';
 elsif p_status='delivered' and v_next_status<>'read' then
  v_next_status:='delivered';
 elsif p_status='failed' and v_next_status not in ('delivered','read','failed') then
  v_next_status:='failed';
 elsif p_status='sent' and v_next_status='queued' then
  v_next_status:='sent';
 end if;

 if v_next_status<>v_message.delivery_status then
  update public.whatsapp_messages
  set delivery_status=v_next_status,
      provider_error_code=case when p_status='failed' and v_next_status='failed' then p_error_code else provider_error_code end,
      updated_at=v_now
  where id=v_message.id and tenant_id=v_tenant_id;
 elsif p_status='failed' and v_next_status='failed' then
  update public.whatsapp_messages
  set provider_error_code=p_error_code,updated_at=v_now
  where id=v_message.id and tenant_id=v_tenant_id;
 end if;
 v_event_key:='status:'||p_provider_message_id||':'||p_status||':'||p_provider_timestamp::text;
 insert into private.whatsapp_webhook_events(
  tenant_id,phone_number_id,event_key,event_type,provider_message_id,processing_status
 ) values(v_tenant_id,p_phone_number_id,v_event_key,'status',p_provider_message_id,'processed')
 on conflict(tenant_id,event_key) do nothing;
 return pg_catalog.jsonb_build_object(
  'tenant_id',v_tenant_id,'message_id',v_message.id,
  'delivery_status',v_next_status,'duplicate_event',not found
 );
end;
$function$;
REVOKE ALL ON FUNCTION private.apply_whatsapp_delivery_status(text,text,text,bigint,text,integer) FROM PUBLIC, anon, authenticated;
GRANT EXECUTE ON FUNCTION private.apply_whatsapp_delivery_status(text,text,text,bigint,text,integer) TO service_role;
