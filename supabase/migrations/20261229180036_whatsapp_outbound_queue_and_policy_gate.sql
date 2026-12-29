-- Durable WhatsApp outbound queue and database-enforced send policy.
create table public.whatsapp_templates (
 id uuid primary key default gen_random_uuid(),
 tenant_id uuid not null references public.organizations(id) on delete cascade,
 phone_number_id text not null,
 template_name text not null check(template_name ~ '^[a-z0-9_]{1,128}$'),
 language_code text not null check(language_code ~ '^[a-z]{2,3}(_[A-Z]{2})?$'),
 purpose text not null check(purpose in ('utility','marketing')),
 approval_status text not null default 'pending' check(approval_status in ('pending','approved','rejected','paused')),
 provider_template_id text check(provider_template_id is null or length(provider_template_id)<=256),
 updated_at timestamptz not null default now(), created_at timestamptz not null default now(),
 foreign key(phone_number_id,tenant_id) references public.whatsapp_phone_bindings(phone_number_id,tenant_id) on delete cascade,
 unique(tenant_id,phone_number_id,template_name,language_code)
);
create index whatsapp_templates_lookup_idx on public.whatsapp_templates(tenant_id,phone_number_id,template_name,language_code,approval_status);
create table public.whatsapp_outbound_messages (
 id uuid primary key default gen_random_uuid(),
 tenant_id uuid not null references public.organizations(id) on delete cascade,
 conversation_id uuid not null, phone_number_id text not null,
 recipient_wa_id text not null check(recipient_wa_id ~ '^[0-9]{6,20}$'),
 send_mode text not null check(send_mode in ('service','template')),
 message_type text not null check(message_type in ('text','template')),
 text_body text check(text_body is null or length(text_body)<=4096),
 template_name text check(template_name is null or template_name ~ '^[a-z0-9_]{1,128}$'),
 template_language text,
 template_parameters jsonb not null default '[]'::jsonb check(jsonb_typeof(template_parameters)='array' and pg_catalog.octet_length(template_parameters::text)<=8192),
 purpose text check(purpose is null or purpose in ('utility','marketing')),
 status text not null default 'queued' check(status in ('queued','processing','sent','failed','suppressed')),
 idempotency_key text not null check(idempotency_key ~ '^[A-Za-z0-9._:-]{8,160}$'),
 attempt_count integer not null default 0 check(attempt_count between 0 and 8),
 available_at timestamptz not null default now(), lease_token uuid, locked_until timestamptz,
 provider_message_id text, provider_timestamp bigint,
 last_error_code text check(last_error_code is null or length(last_error_code)<=80),
 created_at timestamptz not null default now(), updated_at timestamptz not null default now(),
 foreign key(conversation_id,tenant_id) references public.whatsapp_conversations(id,tenant_id) on delete cascade,
 foreign key(phone_number_id,tenant_id) references public.whatsapp_phone_bindings(phone_number_id,tenant_id) on delete cascade,
 unique(tenant_id,idempotency_key), unique(tenant_id,provider_message_id),
 check((send_mode='service' and message_type='text' and text_body is not null and length(btrim(text_body))>0 and template_name is null and template_language is null and purpose is null)
 or (send_mode='template' and message_type='template' and text_body is null and template_name is not null and template_language is not null and purpose is not null)),
 check((status='processing' and lease_token is not null and locked_until is not null) or (status<>'processing' and lease_token is null and locked_until is null))
);
create index whatsapp_outbound_ready_idx on public.whatsapp_outbound_messages(status,available_at,created_at) where status in ('queued','processing');
create index whatsapp_outbound_tenant_idx on public.whatsapp_outbound_messages(tenant_id,created_at desc);
alter table public.whatsapp_templates enable row level security;
alter table public.whatsapp_outbound_messages enable row level security;
revoke all on public.whatsapp_templates from public,anon,authenticated;
revoke all on public.whatsapp_outbound_messages from public,anon,authenticated;
grant select on public.whatsapp_templates to authenticated;
grant select on public.whatsapp_outbound_messages to authenticated;
grant select,insert,update on public.whatsapp_templates to service_role;
grant select,insert,update on public.whatsapp_outbound_messages to service_role;
create policy whatsapp_templates_read_members on public.whatsapp_templates for select to authenticated using ((select private.is_org_member(tenant_id)));
create policy whatsapp_outbound_read_members on public.whatsapp_outbound_messages for select to authenticated using ((select private.is_org_member(tenant_id)));
create trigger whatsapp_templates_set_updated_at before update on public.whatsapp_templates for each row execute function private.set_updated_at();
create trigger whatsapp_outbound_set_updated_at before update on public.whatsapp_outbound_messages for each row execute function private.set_updated_at();

create or replace function private.enqueue_whatsapp_outbound(
 p_tenant_id uuid,p_conversation_id uuid,p_send_mode text,p_text_body text,
 p_template_name text,p_template_language text,p_purpose text,p_template_parameters jsonb,p_idempotency_key text
) returns jsonb language plpgsql security definer set search_path=''
as $$
declare v_conversation public.whatsapp_conversations%rowtype; v_template public.whatsapp_templates%rowtype;
 v_last_inbound bigint; v_latest_consent public.whatsapp_consent_events%rowtype; v_id uuid;
 v_existing public.whatsapp_outbound_messages%rowtype; v_now timestamptz:=now();
begin
 if coalesce(current_setting('request.jwt.claim.role',true),'')<>'service_role' then raise exception 'WhatsApp service authentication required' using errcode='42501'; end if;
 if p_tenant_id is null or p_conversation_id is null or p_send_mode is null or p_send_mode not in ('service','template')
  or p_idempotency_key is null or p_idempotency_key !~ '^[A-Za-z0-9._:-]{8,160}$'
  or p_template_parameters is null or jsonb_typeof(p_template_parameters)<>'array' or pg_catalog.octet_length(p_template_parameters::text)>8192 then
  raise exception 'invalid outbound message request' using errcode='22023';
 end if;
 select * into v_conversation from public.whatsapp_conversations where id=p_conversation_id and tenant_id=p_tenant_id and status='open' for update;
 if not found then raise exception 'open WhatsApp conversation not found' using errcode='P0002'; end if;
 if not exists(select 1 from public.whatsapp_phone_bindings b where b.phone_number_id=v_conversation.phone_number_id and b.tenant_id=p_tenant_id and b.status='active') then raise exception 'active WhatsApp phone binding not found' using errcode='P0002'; end if;
 perform pg_catalog.pg_advisory_xact_lock(pg_catalog.hashtextextended(p_tenant_id::text||':wa-outbound:'||p_idempotency_key,0));
 select * into v_existing from public.whatsapp_outbound_messages where tenant_id=p_tenant_id and idempotency_key=p_idempotency_key;
 if found then
  if v_existing.conversation_id<>p_conversation_id or v_existing.send_mode<>p_send_mode or v_existing.text_body is distinct from p_text_body
   or v_existing.template_name is distinct from p_template_name or v_existing.template_language is distinct from p_template_language
   or v_existing.purpose is distinct from p_purpose or v_existing.template_parameters is distinct from p_template_parameters then
   raise exception 'WhatsApp outbound idempotency conflict' using errcode='22023';
  end if;
  return pg_catalog.jsonb_build_object('duplicate',true,'outbound_id',v_existing.id,'status',v_existing.status);
 end if;
 select max(m.provider_timestamp) into v_last_inbound from public.whatsapp_messages m
 where m.tenant_id=p_tenant_id and m.conversation_id=p_conversation_id and m.direction='inbound';
 if p_send_mode='service' then
  if p_text_body is null or length(btrim(p_text_body)) not between 1 and 4096 or p_template_name is not null or p_template_language is not null or p_purpose is not null then raise exception 'invalid service message' using errcode='22023'; end if;
  if v_last_inbound is null or pg_catalog.to_timestamp(v_last_inbound)<=v_now-interval '24 hours' or pg_catalog.to_timestamp(v_last_inbound)>v_now then raise exception 'WhatsApp customer service window is not open' using errcode='55000'; end if;
  select * into v_latest_consent from public.whatsapp_consent_events where tenant_id=p_tenant_id and phone_number_id=v_conversation.phone_number_id and customer_wa_id=v_conversation.customer_wa_id order by occurred_at desc,recorded_at desc,id desc limit 1;
  if found and v_latest_consent.decision='opt_out' then raise exception 'recipient opted out of automated WhatsApp messages' using errcode='55000'; end if;
 else
  if p_text_body is not null or p_template_name is null or p_template_name !~ '^[a-z0-9_]{1,128}$' or p_template_language is null or p_template_language !~ '^[a-z]{2,3}(_[A-Z]{2})?$' or p_purpose is null or p_purpose not in ('utility','marketing') then raise exception 'invalid template message' using errcode='22023'; end if;
  select * into v_template from public.whatsapp_templates t where t.tenant_id=p_tenant_id and t.phone_number_id=v_conversation.phone_number_id and t.template_name=p_template_name and t.language_code=p_template_language and t.purpose=p_purpose and t.approval_status='approved';
  if not found then raise exception 'approved WhatsApp template not found' using errcode='55000'; end if;
  select * into v_latest_consent from public.whatsapp_consent_events where tenant_id=p_tenant_id and phone_number_id=v_conversation.phone_number_id and customer_wa_id=v_conversation.customer_wa_id and purpose=p_purpose order by occurred_at desc,recorded_at desc,id desc limit 1;
  if not found or v_latest_consent.decision<>'opt_in' or v_latest_consent.occurred_at>v_now then raise exception 'active WhatsApp template opt-in is required' using errcode='55000'; end if;
  select * into v_latest_consent from public.whatsapp_consent_events where tenant_id=p_tenant_id and phone_number_id=v_conversation.phone_number_id and customer_wa_id=v_conversation.customer_wa_id order by occurred_at desc,recorded_at desc,id desc limit 1;
  if found and v_latest_consent.decision='opt_out' then raise exception 'recipient opted out of automated WhatsApp messages' using errcode='55000'; end if;
 end if;
 insert into public.whatsapp_outbound_messages(tenant_id,conversation_id,phone_number_id,recipient_wa_id,send_mode,message_type,text_body,template_name,template_language,template_parameters,purpose,idempotency_key)
 values(p_tenant_id,p_conversation_id,v_conversation.phone_number_id,v_conversation.customer_wa_id,p_send_mode,case when p_send_mode='service' then 'text' else 'template' end,p_text_body,p_template_name,p_template_language,p_template_parameters,p_purpose,p_idempotency_key) returning id into v_id;
 return pg_catalog.jsonb_build_object('duplicate',false,'outbound_id',v_id,'status','queued');
end; $$;
create or replace function public.client_one_whatsapp_enqueue_outbound(
 p_tenant_id uuid,p_conversation_id uuid,p_send_mode text,p_text_body text,p_template_name text,p_template_language text,p_purpose text,p_template_parameters jsonb,p_idempotency_key text
) returns jsonb language plpgsql security invoker set search_path=''
as $$ begin
 if coalesce(current_setting('request.jwt.claim.role',true),'')<>'service_role' then raise exception 'WhatsApp service authentication required' using errcode='42501'; end if;
 return private.enqueue_whatsapp_outbound(p_tenant_id,p_conversation_id,p_send_mode,p_text_body,p_template_name,p_template_language,p_purpose,p_template_parameters,p_idempotency_key);
end; $$;
revoke all on function private.enqueue_whatsapp_outbound(uuid,uuid,text,text,text,text,text,jsonb,text) from public,anon,authenticated;
revoke all on function public.client_one_whatsapp_enqueue_outbound(uuid,uuid,text,text,text,text,text,jsonb,text) from public,anon,authenticated;
grant execute on function private.enqueue_whatsapp_outbound(uuid,uuid,text,text,text,text,text,jsonb,text) to service_role;
grant execute on function public.client_one_whatsapp_enqueue_outbound(uuid,uuid,text,text,text,text,text,jsonb,text) to service_role;
