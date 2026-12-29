-- Tenant-isolated WhatsApp Business conversation storage.
-- Phone bindings and message writes are server-managed; authenticated users are read-only.
create table public.whatsapp_phone_bindings (
 phone_number_id text primary key check(phone_number_id ~ '^[0-9]{1,32}$'),
 tenant_id uuid not null references public.organizations(id) on delete cascade,
 display_phone_number text check(display_phone_number is null or length(display_phone_number)<=32),
 status text not null default 'active' check(status in ('active','disabled')),
 verified_at timestamptz not null,
 created_at timestamptz not null default now(),
 updated_at timestamptz not null default now(),
 unique(phone_number_id,tenant_id)
);
create index whatsapp_phone_bindings_tenant_status_idx
 on public.whatsapp_phone_bindings(tenant_id,status);

create table public.whatsapp_conversations (
 id uuid not null default gen_random_uuid(),
 tenant_id uuid not null references public.organizations(id) on delete cascade,
 phone_number_id text not null,
 contact_id uuid,
 customer_wa_id text not null check(customer_wa_id ~ '^[0-9]{6,20}$'),
 status text not null default 'open' check(status in ('open','closed')),
 last_message_at timestamptz not null default now(),
 created_at timestamptz not null default now(),
 updated_at timestamptz not null default now(),
 primary key(id,tenant_id),
 unique(tenant_id,phone_number_id,customer_wa_id),
 foreign key(phone_number_id,tenant_id)
  references public.whatsapp_phone_bindings(phone_number_id,tenant_id) on delete cascade,
 foreign key(contact_id,tenant_id)
  references public.contacts(id,tenant_id)
);
create index whatsapp_conversations_inbox_idx
 on public.whatsapp_conversations(tenant_id,status,last_message_at desc);
create index whatsapp_conversations_contact_idx
 on public.whatsapp_conversations(tenant_id,contact_id);

create table public.whatsapp_messages (
 id uuid not null default gen_random_uuid(),
 tenant_id uuid not null references public.organizations(id) on delete cascade,
 conversation_id uuid not null,
 provider_message_id text not null check(length(provider_message_id) between 1 and 256),
 direction text not null check(direction in ('inbound','outbound')),
 message_type text not null check(message_type in (
  'text','image','document','audio','video','sticker','interactive','button',
  'location','contacts','reaction','unsupported'
 )),
 text_body text check(text_body is null or length(text_body)<=4096),
 media_id text check(media_id is null or length(media_id)<=256),
 media_mime_type text check(media_mime_type is null or length(media_mime_type)<=120),
 media_filename text check(media_filename is null or length(media_filename)<=255),
 delivery_status text not null check(delivery_status in (
  'received','queued','sent','delivered','read','failed'
 )),
 provider_error_code integer check(provider_error_code is null or provider_error_code>=0),
 provider_timestamp bigint not null check(provider_timestamp>0),
 created_at timestamptz not null default now(),
 updated_at timestamptz not null default now(),
 primary key(id,tenant_id),
 unique(tenant_id,provider_message_id),
 foreign key(conversation_id,tenant_id)
  references public.whatsapp_conversations(id,tenant_id) on delete cascade
);
create index whatsapp_messages_conversation_idx
 on public.whatsapp_messages(tenant_id,conversation_id,provider_timestamp,created_at);

create table private.whatsapp_webhook_events (
 id uuid primary key default gen_random_uuid(),
 tenant_id uuid not null references public.organizations(id) on delete cascade,
 phone_number_id text not null,
 event_key text not null,
 event_type text not null check(event_type in ('message','status')),
 provider_message_id text not null check(length(provider_message_id) between 1 and 256),
 processing_status text not null default 'processed' check(processing_status in ('processed','ignored')),
 received_at timestamptz not null default now(),
 unique(tenant_id,event_key),
 foreign key(phone_number_id,tenant_id)
  references public.whatsapp_phone_bindings(phone_number_id,tenant_id) on delete cascade
);
create index whatsapp_webhook_events_received_idx
 on private.whatsapp_webhook_events(received_at);

create trigger whatsapp_phone_bindings_set_updated_at
 before update on public.whatsapp_phone_bindings
 for each row execute function private.set_updated_at();
create trigger whatsapp_conversations_set_updated_at
 before update on public.whatsapp_conversations
 for each row execute function private.set_updated_at();
create trigger whatsapp_messages_set_updated_at
 before update on public.whatsapp_messages
 for each row execute function private.set_updated_at();

alter table public.whatsapp_phone_bindings enable row level security;
alter table public.whatsapp_conversations enable row level security;
alter table public.whatsapp_messages enable row level security;
alter table private.whatsapp_webhook_events enable row level security;

revoke all on public.whatsapp_phone_bindings from public,anon,authenticated;
revoke all on public.whatsapp_conversations from public,anon,authenticated;
revoke all on public.whatsapp_messages from public,anon,authenticated;
revoke all on private.whatsapp_webhook_events from public,anon,authenticated;
grant select on public.whatsapp_phone_bindings to authenticated;
grant select on public.whatsapp_conversations to authenticated;
grant select on public.whatsapp_messages to authenticated;
grant all on public.whatsapp_phone_bindings to service_role;
grant all on public.whatsapp_conversations to service_role;
grant all on public.whatsapp_messages to service_role;
grant all on private.whatsapp_webhook_events to service_role;

create policy whatsapp_phone_bindings_read_members
 on public.whatsapp_phone_bindings for select to authenticated
 using ((select private.is_org_member(tenant_id)));
create policy whatsapp_conversations_read_members
 on public.whatsapp_conversations for select to authenticated
 using ((select private.is_org_member(tenant_id)));
create policy whatsapp_messages_read_members
 on public.whatsapp_messages for select to authenticated
 using ((select private.is_org_member(tenant_id)));



-- Atomic inbound ingestion. The tenant is resolved exclusively from the verified
-- phone-number binding; no tenant ID supplied by the webhook is trusted.
create or replace function private.ingest_whatsapp_inbound_message(
 p_phone_number_id text,
 p_provider_message_id text,
 p_sender_wa_id text,
 p_provider_timestamp bigint,
 p_message_type text,
 p_text_body text default null,
 p_media_id text default null,
 p_media_mime_type text default null,
 p_media_filename text default null
) returns jsonb
language plpgsql
security definer
set search_path=''
as $$
declare
 v_tenant_id uuid;
 v_conversation_id uuid;
 v_contact_id uuid;
 v_message_id uuid;
 v_existing record;
 v_contact_count integer;
 v_now timestamptz:=now();
begin
 if coalesce(current_setting('request.jwt.claim.role',true),'') <> 'service_role' then
  raise exception 'WhatsApp service authentication required' using errcode='42501';
 end if;
 if p_phone_number_id is null or p_phone_number_id !~ '^[0-9]{1,32}$'
  or p_provider_message_id is null or p_provider_message_id !~ '^[A-Za-z0-9._:-]{1,254}={0,2}
  or p_sender_wa_id is null or p_sender_wa_id !~ '^[0-9]{6,20}$'
  or p_provider_timestamp is null or p_provider_timestamp<=0
  or p_message_type is null or p_message_type not in ('text','image','document','audio','video','sticker','interactive','button','location','contacts','reaction','unsupported')
  or (p_text_body is not null and length(p_text_body)>4096)
  or (p_media_id is not null and p_media_id !~ '^[A-Za-z0-9._:-]{1,256}$')
  or (p_media_mime_type is not null and (length(p_media_mime_type)>120 or position('/' in p_media_mime_type)=0))
  or (p_media_filename is not null and length(p_media_filename)>255) then
  raise exception 'invalid WhatsApp message event' using errcode='22023';
 end if;
 if p_message_type='text' and p_text_body is null then
  raise exception 'text message body is required' using errcode='22023';
 end if;

 select b.tenant_id into v_tenant_id
 from public.whatsapp_phone_bindings b
 where b.phone_number_id=p_phone_number_id and b.status='active';
 if v_tenant_id is null then
  raise exception 'active WhatsApp phone binding not found' using errcode='P0002';
 end if;

 perform pg_catalog.pg_advisory_xact_lock(
  pg_catalog.hashtextextended(v_tenant_id::text||':whatsapp-message:'||p_provider_message_id,0)
 );
 select m.id,m.conversation_id,c.phone_number_id,c.customer_wa_id
 into v_existing
 from public.whatsapp_messages m
 join public.whatsapp_conversations c
  on c.id=m.conversation_id and c.tenant_id=m.tenant_id
 where m.tenant_id=v_tenant_id and m.provider_message_id=p_provider_message_id;
 if found then
  if v_existing.phone_number_id<>p_phone_number_id or v_existing.customer_wa_id<>p_sender_wa_id then
   raise exception 'WhatsApp provider message identity conflict' using errcode='22023';
  end if;
  return pg_catalog.jsonb_build_object(
   'duplicate',true,'tenant_id',v_tenant_id,
   'conversation_id',v_existing.conversation_id,'message_id',v_existing.id
  );
 end if;

 perform pg_catalog.pg_advisory_xact_lock(
  pg_catalog.hashtextextended(v_tenant_id::text||':whatsapp-conversation:'||p_phone_number_id||':'||p_sender_wa_id,0)
 );
 select count(*) into v_contact_count
 from public.contacts ct
 where ct.tenant_id=v_tenant_id
  and pg_catalog.regexp_replace(coalesce(ct.phone,''),'[^0-9]','','g')=p_sender_wa_id;
 if v_contact_count=1 then
  select ct.id into v_contact_id from public.contacts ct
  where ct.tenant_id=v_tenant_id
   and pg_catalog.regexp_replace(coalesce(ct.phone,''),'[^0-9]','','g')=p_sender_wa_id
  limit 1;
 end if;

 insert into public.whatsapp_conversations as existing_conversation(
  tenant_id,phone_number_id,contact_id,customer_wa_id,status,last_message_at
 ) values(
  v_tenant_id,p_phone_number_id,v_contact_id,p_sender_wa_id,'open',
  pg_catalog.to_timestamp(p_provider_timestamp)
 )
 on conflict(tenant_id,phone_number_id,customer_wa_id)
 do update set
  contact_id=coalesce(existing_conversation.contact_id,excluded.contact_id),
  status='open',
  last_message_at=greatest(public.whatsapp_conversations.last_message_at,excluded.last_message_at),
  updated_at=v_now
 returning id into v_conversation_id;

 insert into public.whatsapp_messages(
  tenant_id,conversation_id,provider_message_id,direction,message_type,text_body,
  media_id,media_mime_type,media_filename,delivery_status,provider_timestamp
 ) values(
  v_tenant_id,v_conversation_id,p_provider_message_id,'inbound',p_message_type,p_text_body,
  p_media_id,p_media_mime_type,p_media_filename,'received',p_provider_timestamp
 ) returning id into v_message_id;

 insert into private.whatsapp_webhook_events(
  tenant_id,phone_number_id,event_key,event_type,provider_message_id,processing_status
 ) values(
  v_tenant_id,p_phone_number_id,'message:'||p_provider_message_id,
  'message',p_provider_message_id,'processed'
 ) on conflict(tenant_id,event_key) do nothing;

 return pg_catalog.jsonb_build_object(
  'duplicate',false,'tenant_id',v_tenant_id,
  'conversation_id',v_conversation_id,'message_id',v_message_id
 );
end;
$$;

create or replace function private.apply_whatsapp_delivery_status(
 p_phone_number_id text,
 p_provider_message_id text,
 p_recipient_wa_id text,
 p_provider_timestamp bigint,
 p_status text,
 p_error_code integer default null
) returns jsonb
language plpgsql
security definer
set search_path=''
as $$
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
  or p_provider_message_id is null or p_provider_message_id !~ '^[A-Za-z0-9._:-]{1,254}={0,2}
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
 if v_next_status not in ('read','delivered','failed') then
  if p_status='failed' then
   v_next_status:='failed';
  elsif (case p_status when 'sent' then 1 when 'delivered' then 2 when 'read' then 3 else -1 end)
   > (case v_next_status when 'queued' then 0 when 'sent' then 1 when 'delivered' then 2 when 'read' then 3 else -1 end) then
   v_next_status:=p_status;
  end if;
 end if;
 if v_next_status<>v_message.delivery_status then
  update public.whatsapp_messages
  set delivery_status=v_next_status,provider_error_code=case when p_status='failed' then p_error_code else provider_error_code end,updated_at=v_now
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
$$;

-- Public RPC names are exposed to PostgREST, but executable only with the
-- server's sb_secret_* key resolved to service_role.
create or replace function public.client_one_whatsapp_ingest_inbound(
 p_phone_number_id text,p_provider_message_id text,p_sender_wa_id text,
 p_provider_timestamp bigint,p_message_type text,p_text_body text default null,
 p_media_id text default null,p_media_mime_type text default null,p_media_filename text default null
) returns jsonb
language plpgsql security invoker set search_path=''
as $$
begin
 if coalesce(current_setting('request.jwt.claim.role',true),'') <> 'service_role' then
  raise exception 'WhatsApp service authentication required' using errcode='42501';
 end if;
 return private.ingest_whatsapp_inbound_message(
  p_phone_number_id,p_provider_message_id,p_sender_wa_id,p_provider_timestamp,
  p_message_type,p_text_body,p_media_id,p_media_mime_type,p_media_filename
 );
end;
$$;

create or replace function public.client_one_whatsapp_apply_delivery_status(
 p_phone_number_id text,p_provider_message_id text,p_recipient_wa_id text,
 p_provider_timestamp bigint,p_status text,p_error_code integer default null
) returns jsonb
language plpgsql security definer set search_path=''
as $$
begin
 if coalesce(current_setting('request.jwt.claim.role',true),'') <> 'service_role' then
  raise exception 'WhatsApp service authentication required' using errcode='42501';
 end if;
 return private.apply_whatsapp_delivery_status(
  p_phone_number_id,p_provider_message_id,p_recipient_wa_id,
  p_provider_timestamp,p_status,p_error_code
 );
end;
$$;

revoke all on function private.ingest_whatsapp_inbound_message(text,text,text,bigint,text,text,text,text,text) from public,anon,authenticated;
revoke all on function private.apply_whatsapp_delivery_status(text,text,text,bigint,text,integer) from public,anon,authenticated;
grant execute on function private.ingest_whatsapp_inbound_message(text,text,text,bigint,text,text,text,text,text) to service_role;
grant execute on function private.apply_whatsapp_delivery_status(text,text,text,bigint,text,integer) to service_role;
revoke all on function public.client_one_whatsapp_ingest_inbound(text,text,text,bigint,text,text,text,text,text) from public,anon,authenticated;
revoke all on function public.client_one_whatsapp_apply_delivery_status(text,text,text,bigint,text,integer) from public,anon,authenticated;
grant execute on function public.client_one_whatsapp_ingest_inbound(text,text,text,bigint,text,text,text,text,text) to service_role;
grant execute on function public.client_one_whatsapp_apply_delivery_status(text,text,text,bigint,text,integer) to service_role;

  or p_sender_wa_id is null or p_sender_wa_id !~ '^[0-9]{6,20}$'
  or p_provider_timestamp is null or p_provider_timestamp<=0
  or p_message_type is null or p_message_type not in ('text','image','document','audio','video','sticker','interactive','button','location','contacts','reaction','unsupported')
  or (p_text_body is not null and length(p_text_body)>4096)
  or (p_media_id is not null and p_media_id !~ '^[A-Za-z0-9._:-]{1,256}$')
  or (p_media_mime_type is not null and (length(p_media_mime_type)>120 or position('/' in p_media_mime_type)=0))
  or (p_media_filename is not null and length(p_media_filename)>255) then
  raise exception 'invalid WhatsApp message event' using errcode='22023';
 end if;
 if p_message_type='text' and p_text_body is null then
  raise exception 'text message body is required' using errcode='22023';
 end if;

 select b.tenant_id into v_tenant_id
 from public.whatsapp_phone_bindings b
 where b.phone_number_id=p_phone_number_id and b.status='active';
 if v_tenant_id is null then
  raise exception 'active WhatsApp phone binding not found' using errcode='P0002';
 end if;

 perform pg_catalog.pg_advisory_xact_lock(
  pg_catalog.hashtextextended(v_tenant_id::text||':whatsapp-message:'||p_provider_message_id,0)
 );
 select m.id,m.conversation_id,c.phone_number_id,c.customer_wa_id
 into v_existing
 from public.whatsapp_messages m
 join public.whatsapp_conversations c
  on c.id=m.conversation_id and c.tenant_id=m.tenant_id
 where m.tenant_id=v_tenant_id and m.provider_message_id=p_provider_message_id;
 if found then
  if v_existing.phone_number_id<>p_phone_number_id or v_existing.customer_wa_id<>p_sender_wa_id then
   raise exception 'WhatsApp provider message identity conflict' using errcode='22023';
  end if;
  return pg_catalog.jsonb_build_object(
   'duplicate',true,'tenant_id',v_tenant_id,
   'conversation_id',v_existing.conversation_id,'message_id',v_existing.id
  );
 end if;

 perform pg_catalog.pg_advisory_xact_lock(
  pg_catalog.hashtextextended(v_tenant_id::text||':whatsapp-conversation:'||p_phone_number_id||':'||p_sender_wa_id,0)
 );
 select count(*) into v_contact_count
 from public.contacts ct
 where ct.tenant_id=v_tenant_id
  and pg_catalog.regexp_replace(coalesce(ct.phone,''),'[^0-9]','','g')=p_sender_wa_id;
 if v_contact_count=1 then
  select ct.id into v_contact_id from public.contacts ct
  where ct.tenant_id=v_tenant_id
   and pg_catalog.regexp_replace(coalesce(ct.phone,''),'[^0-9]','','g')=p_sender_wa_id
  limit 1;
 end if;

 insert into public.whatsapp_conversations as existing_conversation(
  tenant_id,phone_number_id,contact_id,customer_wa_id,status,last_message_at
 ) values(
  v_tenant_id,p_phone_number_id,v_contact_id,p_sender_wa_id,'open',
  pg_catalog.to_timestamp(p_provider_timestamp)
 )
 on conflict(tenant_id,phone_number_id,customer_wa_id)
 do update set
  contact_id=coalesce(existing_conversation.contact_id,excluded.contact_id),
  status='open',
  last_message_at=greatest(public.whatsapp_conversations.last_message_at,excluded.last_message_at),
  updated_at=v_now
 returning id into v_conversation_id;

 insert into public.whatsapp_messages(
  tenant_id,conversation_id,provider_message_id,direction,message_type,text_body,
  media_id,media_mime_type,media_filename,delivery_status,provider_timestamp
 ) values(
  v_tenant_id,v_conversation_id,p_provider_message_id,'inbound',p_message_type,p_text_body,
  p_media_id,p_media_mime_type,p_media_filename,'received',p_provider_timestamp
 ) returning id into v_message_id;

 insert into private.whatsapp_webhook_events(
  tenant_id,phone_number_id,event_key,event_type,provider_message_id,processing_status
 ) values(
  v_tenant_id,p_phone_number_id,'message:'||p_provider_message_id,
  'message',p_provider_message_id,'processed'
 ) on conflict(tenant_id,event_key) do nothing;

 return pg_catalog.jsonb_build_object(
  'duplicate',false,'tenant_id',v_tenant_id,
  'conversation_id',v_conversation_id,'message_id',v_message_id
 );
end;
$$;

create or replace function private.apply_whatsapp_delivery_status(
 p_phone_number_id text,
 p_provider_message_id text,
 p_recipient_wa_id text,
 p_provider_timestamp bigint,
 p_status text,
 p_error_code integer default null
) returns jsonb
language plpgsql
security definer
set search_path=''
as $$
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
  or p_provider_message_id is null or p_provider_message_id !~ '^[A-Za-z0-9._:-]{1,256}$'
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
 if v_next_status not in ('read','delivered','failed') then
  if p_status='failed' then
   v_next_status:='failed';
  elsif (case p_status when 'sent' then 1 when 'delivered' then 2 when 'read' then 3 else -1 end)
   > (case v_next_status when 'queued' then 0 when 'sent' then 1 when 'delivered' then 2 when 'read' then 3 else -1 end) then
   v_next_status:=p_status;
  end if;
 end if;
 if v_next_status<>v_message.delivery_status then
  update public.whatsapp_messages
  set delivery_status=v_next_status,provider_error_code=case when p_status='failed' then p_error_code else provider_error_code end,updated_at=v_now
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
$$;

-- Public RPC names are exposed to PostgREST, but executable only with the
-- server's sb_secret_* key resolved to service_role.
create or replace function public.client_one_whatsapp_ingest_inbound(
 p_phone_number_id text,p_provider_message_id text,p_sender_wa_id text,
 p_provider_timestamp bigint,p_message_type text,p_text_body text default null,
 p_media_id text default null,p_media_mime_type text default null,p_media_filename text default null
) returns jsonb
language plpgsql security definer set search_path=''
as $$
begin
 if coalesce(current_setting('request.jwt.claim.role',true),'') <> 'service_role' then
  raise exception 'WhatsApp service authentication required' using errcode='42501';
 end if;
 return private.ingest_whatsapp_inbound_message(
  p_phone_number_id,p_provider_message_id,p_sender_wa_id,p_provider_timestamp,
  p_message_type,p_text_body,p_media_id,p_media_mime_type,p_media_filename
 );
end;
$$;

create or replace function public.client_one_whatsapp_apply_delivery_status(
 p_phone_number_id text,p_provider_message_id text,p_recipient_wa_id text,
 p_provider_timestamp bigint,p_status text,p_error_code integer default null
) returns jsonb
language plpgsql security definer set search_path=''
as $$
begin
 if coalesce(current_setting('request.jwt.claim.role',true),'') <> 'service_role' then
  raise exception 'WhatsApp service authentication required' using errcode='42501';
 end if;
 return private.apply_whatsapp_delivery_status(
  p_phone_number_id,p_provider_message_id,p_recipient_wa_id,
  p_provider_timestamp,p_status,p_error_code
 );
end;
$$;

revoke all on function private.ingest_whatsapp_inbound_message(text,text,text,bigint,text,text,text,text,text) from public,anon,authenticated;
revoke all on function private.apply_whatsapp_delivery_status(text,text,text,bigint,text,integer) from public,anon,authenticated;
grant execute on function private.ingest_whatsapp_inbound_message(text,text,text,bigint,text,text,text,text,text) to service_role;
grant execute on function private.apply_whatsapp_delivery_status(text,text,text,bigint,text,integer) to service_role;
revoke all on function public.client_one_whatsapp_ingest_inbound(text,text,text,bigint,text,text,text,text,text) from public,anon,authenticated;
revoke all on function public.client_one_whatsapp_apply_delivery_status(text,text,text,bigint,text,integer) from public,anon,authenticated;
grant execute on function public.client_one_whatsapp_ingest_inbound(text,text,text,bigint,text,text,text,text,text) to service_role;
grant execute on function public.client_one_whatsapp_apply_delivery_status(text,text,text,bigint,text,integer) to service_role;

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
 if v_next_status not in ('read','delivered','failed') then
  if p_status='failed' then
   v_next_status:='failed';
  elsif (case p_status when 'sent' then 1 when 'delivered' then 2 when 'read' then 3 else -1 end)
   > (case v_next_status when 'queued' then 0 when 'sent' then 1 when 'delivered' then 2 when 'read' then 3 else -1 end) then
   v_next_status:=p_status;
  end if;
 end if;
 if v_next_status<>v_message.delivery_status then
  update public.whatsapp_messages
  set delivery_status=v_next_status,provider_error_code=case when p_status='failed' then p_error_code else provider_error_code end,updated_at=v_now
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
$$;

-- Public RPC names are exposed to PostgREST, but executable only with the
-- server's sb_secret_* key resolved to service_role.
create or replace function public.client_one_whatsapp_ingest_inbound(
 p_phone_number_id text,p_provider_message_id text,p_sender_wa_id text,
 p_provider_timestamp bigint,p_message_type text,p_text_body text default null,
 p_media_id text default null,p_media_mime_type text default null,p_media_filename text default null
) returns jsonb
language plpgsql security definer set search_path=''
as $$
begin
 if coalesce(current_setting('request.jwt.claim.role',true),'') <> 'service_role' then
  raise exception 'WhatsApp service authentication required' using errcode='42501';
 end if;
 return private.ingest_whatsapp_inbound_message(
  p_phone_number_id,p_provider_message_id,p_sender_wa_id,p_provider_timestamp,
  p_message_type,p_text_body,p_media_id,p_media_mime_type,p_media_filename
 );
end;
$$;

create or replace function public.client_one_whatsapp_apply_delivery_status(
 p_phone_number_id text,p_provider_message_id text,p_recipient_wa_id text,
 p_provider_timestamp bigint,p_status text,p_error_code integer default null
) returns jsonb
language plpgsql security definer set search_path=''
as $$
begin
 if coalesce(current_setting('request.jwt.claim.role',true),'') <> 'service_role' then
  raise exception 'WhatsApp service authentication required' using errcode='42501';
 end if;
 return private.apply_whatsapp_delivery_status(
  p_phone_number_id,p_provider_message_id,p_recipient_wa_id,
  p_provider_timestamp,p_status,p_error_code
 );
end;
$$;

revoke all on function private.ingest_whatsapp_inbound_message(text,text,text,bigint,text,text,text,text,text) from public,anon,authenticated;
revoke all on function private.apply_whatsapp_delivery_status(text,text,text,bigint,text,integer) from public,anon,authenticated;
grant execute on function private.ingest_whatsapp_inbound_message(text,text,text,bigint,text,text,text,text,text) to service_role;
grant execute on function private.apply_whatsapp_delivery_status(text,text,text,bigint,text,integer) to service_role;
revoke all on function public.client_one_whatsapp_ingest_inbound(text,text,text,bigint,text,text,text,text,text) from public,anon,authenticated;
revoke all on function public.client_one_whatsapp_apply_delivery_status(text,text,text,bigint,text,integer) from public,anon,authenticated;
grant execute on function public.client_one_whatsapp_ingest_inbound(text,text,text,bigint,text,text,text,text,text) to service_role;
grant execute on function public.client_one_whatsapp_apply_delivery_status(text,text,text,bigint,text,integer) to service_role;

  or p_sender_wa_id is null or p_sender_wa_id !~ '^[0-9]{6,20}$'
  or p_provider_timestamp is null or p_provider_timestamp<=0
  or p_message_type is null or p_message_type not in ('text','image','document','audio','video','sticker','interactive','button','location','contacts','reaction','unsupported')
  or (p_text_body is not null and length(p_text_body)>4096)
  or (p_media_id is not null and p_media_id !~ '^[A-Za-z0-9._:-]{1,256}$')
  or (p_media_mime_type is not null and (length(p_media_mime_type)>120 or position('/' in p_media_mime_type)=0))
  or (p_media_filename is not null and length(p_media_filename)>255) then
  raise exception 'invalid WhatsApp message event' using errcode='22023';
 end if;
 if p_message_type='text' and p_text_body is null then
  raise exception 'text message body is required' using errcode='22023';
 end if;

 select b.tenant_id into v_tenant_id
 from public.whatsapp_phone_bindings b
 where b.phone_number_id=p_phone_number_id and b.status='active';
 if v_tenant_id is null then
  raise exception 'active WhatsApp phone binding not found' using errcode='P0002';
 end if;

 perform pg_catalog.pg_advisory_xact_lock(
  pg_catalog.hashtextextended(v_tenant_id::text||':whatsapp-message:'||p_provider_message_id,0)
 );
 select m.id,m.conversation_id,c.phone_number_id,c.customer_wa_id
 into v_existing
 from public.whatsapp_messages m
 join public.whatsapp_conversations c
  on c.id=m.conversation_id and c.tenant_id=m.tenant_id
 where m.tenant_id=v_tenant_id and m.provider_message_id=p_provider_message_id;
 if found then
  if v_existing.phone_number_id<>p_phone_number_id or v_existing.customer_wa_id<>p_sender_wa_id then
   raise exception 'WhatsApp provider message identity conflict' using errcode='22023';
  end if;
  return pg_catalog.jsonb_build_object(
   'duplicate',true,'tenant_id',v_tenant_id,
   'conversation_id',v_existing.conversation_id,'message_id',v_existing.id
  );
 end if;

 perform pg_catalog.pg_advisory_xact_lock(
  pg_catalog.hashtextextended(v_tenant_id::text||':whatsapp-conversation:'||p_phone_number_id||':'||p_sender_wa_id,0)
 );
 select count(*) into v_contact_count
 from public.contacts ct
 where ct.tenant_id=v_tenant_id
  and pg_catalog.regexp_replace(coalesce(ct.phone,''),'[^0-9]','','g')=p_sender_wa_id;
 if v_contact_count=1 then
  select ct.id into v_contact_id from public.contacts ct
  where ct.tenant_id=v_tenant_id
   and pg_catalog.regexp_replace(coalesce(ct.phone,''),'[^0-9]','','g')=p_sender_wa_id
  limit 1;
 end if;

 insert into public.whatsapp_conversations as existing_conversation(
  tenant_id,phone_number_id,contact_id,customer_wa_id,status,last_message_at
 ) values(
  v_tenant_id,p_phone_number_id,v_contact_id,p_sender_wa_id,'open',
  pg_catalog.to_timestamp(p_provider_timestamp)
 )
 on conflict(tenant_id,phone_number_id,customer_wa_id)
 do update set
  contact_id=coalesce(existing_conversation.contact_id,excluded.contact_id),
  status='open',
  last_message_at=greatest(public.whatsapp_conversations.last_message_at,excluded.last_message_at),
  updated_at=v_now
 returning id into v_conversation_id;

 insert into public.whatsapp_messages(
  tenant_id,conversation_id,provider_message_id,direction,message_type,text_body,
  media_id,media_mime_type,media_filename,delivery_status,provider_timestamp
 ) values(
  v_tenant_id,v_conversation_id,p_provider_message_id,'inbound',p_message_type,p_text_body,
  p_media_id,p_media_mime_type,p_media_filename,'received',p_provider_timestamp
 ) returning id into v_message_id;

 insert into private.whatsapp_webhook_events(
  tenant_id,phone_number_id,event_key,event_type,provider_message_id,processing_status
 ) values(
  v_tenant_id,p_phone_number_id,'message:'||p_provider_message_id,
  'message',p_provider_message_id,'processed'
 ) on conflict(tenant_id,event_key) do nothing;

 return pg_catalog.jsonb_build_object(
  'duplicate',false,'tenant_id',v_tenant_id,
  'conversation_id',v_conversation_id,'message_id',v_message_id
 );
end;
$$;

create or replace function private.apply_whatsapp_delivery_status(
 p_phone_number_id text,
 p_provider_message_id text,
 p_recipient_wa_id text,
 p_provider_timestamp bigint,
 p_status text,
 p_error_code integer default null
) returns jsonb
language plpgsql
security definer
set search_path=''
as $$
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
  or p_provider_message_id is null or p_provider_message_id !~ '^[A-Za-z0-9._:-]{1,256}$'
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
 if v_next_status not in ('read','delivered','failed') then
  if p_status='failed' then
   v_next_status:='failed';
  elsif (case p_status when 'sent' then 1 when 'delivered' then 2 when 'read' then 3 else -1 end)
   > (case v_next_status when 'queued' then 0 when 'sent' then 1 when 'delivered' then 2 when 'read' then 3 else -1 end) then
   v_next_status:=p_status;
  end if;
 end if;
 if v_next_status<>v_message.delivery_status then
  update public.whatsapp_messages
  set delivery_status=v_next_status,provider_error_code=case when p_status='failed' then p_error_code else provider_error_code end,updated_at=v_now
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
$$;

-- Public RPC names are exposed to PostgREST, but executable only with the
-- server's sb_secret_* key resolved to service_role.
create or replace function public.client_one_whatsapp_ingest_inbound(
 p_phone_number_id text,p_provider_message_id text,p_sender_wa_id text,
 p_provider_timestamp bigint,p_message_type text,p_text_body text default null,
 p_media_id text default null,p_media_mime_type text default null,p_media_filename text default null
) returns jsonb
language plpgsql security definer set search_path=''
as $$
begin
 if coalesce(current_setting('request.jwt.claim.role',true),'') <> 'service_role' then
  raise exception 'WhatsApp service authentication required' using errcode='42501';
 end if;
 return private.ingest_whatsapp_inbound_message(
  p_phone_number_id,p_provider_message_id,p_sender_wa_id,p_provider_timestamp,
  p_message_type,p_text_body,p_media_id,p_media_mime_type,p_media_filename
 );
end;
$$;

create or replace function public.client_one_whatsapp_apply_delivery_status(
 p_phone_number_id text,p_provider_message_id text,p_recipient_wa_id text,
 p_provider_timestamp bigint,p_status text,p_error_code integer default null
) returns jsonb
language plpgsql security definer set search_path=''
as $$
begin
 if coalesce(current_setting('request.jwt.claim.role',true),'') <> 'service_role' then
  raise exception 'WhatsApp service authentication required' using errcode='42501';
 end if;
 return private.apply_whatsapp_delivery_status(
  p_phone_number_id,p_provider_message_id,p_recipient_wa_id,
  p_provider_timestamp,p_status,p_error_code
 );
end;
$$;

revoke all on function private.ingest_whatsapp_inbound_message(text,text,text,bigint,text,text,text,text,text) from public,anon,authenticated;
revoke all on function private.apply_whatsapp_delivery_status(text,text,text,bigint,text,integer) from public,anon,authenticated;
grant execute on function private.ingest_whatsapp_inbound_message(text,text,text,bigint,text,text,text,text,text) to service_role;
grant execute on function private.apply_whatsapp_delivery_status(text,text,text,bigint,text,integer) to service_role;
revoke all on function public.client_one_whatsapp_ingest_inbound(text,text,text,bigint,text,text,text,text,text) from public,anon,authenticated;
revoke all on function public.client_one_whatsapp_apply_delivery_status(text,text,text,bigint,text,integer) from public,anon,authenticated;
grant execute on function public.client_one_whatsapp_ingest_inbound(text,text,text,bigint,text,text,text,text,text) to service_role;
grant execute on function public.client_one_whatsapp_apply_delivery_status(text,text,text,bigint,text,integer) to service_role;
