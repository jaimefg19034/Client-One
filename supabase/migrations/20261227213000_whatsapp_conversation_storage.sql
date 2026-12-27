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
  references public.contacts(id,tenant_id) on delete set null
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

