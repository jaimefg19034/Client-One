-- Client One: initial Supabase/PostgreSQL schema.
-- Identities are managed by Supabase Auth. Authorization is tenant membership + RLS.
create extension if not exists pgcrypto;
create schema if not exists private;
revoke all on schema private from public, anon, authenticated;
grant usage on schema private to service_role;

create table public.user_profiles (
 user_id uuid primary key references auth.users(id) on delete cascade,
 display_name text check (display_name is null or length(display_name)<=160),
 created_at timestamptz not null default now(), updated_at timestamptz not null default now()
);
create table public.organizations (
 id uuid primary key default gen_random_uuid(),
 name text not null check(length(btrim(name)) between 1 and 160),
 slug text not null unique check(slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$' and length(slug)<=80),
 created_by uuid not null references auth.users(id) on delete restrict,
 created_at timestamptz not null default now(), updated_at timestamptz not null default now()
);
create table public.memberships (
 user_id uuid not null references auth.users(id) on delete cascade,
 tenant_id uuid not null references public.organizations(id) on delete cascade,
 role text not null check(role in ('owner','admin','operator','viewer')),
 created_at timestamptz not null default now(), primary key(user_id,tenant_id)
);
create index memberships_tenant_role_idx on public.memberships(tenant_id,role,user_id);

create table public.business_profiles (
 tenant_id uuid primary key references public.organizations(id) on delete cascade,
 sector text not null default 'general', language text not null default 'es-ES',
 timezone text not null default 'Europe/Madrid', tone text not null default 'profesional y cercano',
 assistant_name text not null default 'Alex' check(length(assistant_name) between 1 and 40),
 greeting text not null default '' check(length(greeting)<=240),
 special_instructions text not null default '' check(length(special_instructions)<=1500),
 after_hours_message text not null default '' check(length(after_hours_message)<=300),
 public_phone text check(public_phone is null or length(public_phone)<=40),
 public_address text not null default '' check(length(public_address)<=240),
 public_email text not null default '' check(length(public_email)<=254),
 website text not null default '' check(length(website)<=240),
 service_area text not null default '' check(length(service_area)<=500),
 opening_hours jsonb not null default '{}'::jsonb,
 services jsonb not null default '[]'::jsonb, updated_at timestamptz not null default now()
);
create table public.contacts (
 id uuid not null default gen_random_uuid(), tenant_id uuid not null references public.organizations(id) on delete cascade,
 display_name text check(display_name is null or length(display_name)<=160),
 phone text check(phone is null or length(phone)<=40), email text check(email is null or length(email)<=254),
 source text not null default 'manual' check(source in ('manual','voice_call','import')),
 created_at timestamptz not null default now(), updated_at timestamptz not null default now(),
 primary key(id,tenant_id)
);
create index contacts_tenant_phone_idx on public.contacts(tenant_id,phone);
create index contacts_tenant_email_idx on public.contacts(tenant_id,lower(email));

create table public.calls (
 id uuid not null default gen_random_uuid(), tenant_id uuid not null references public.organizations(id) on delete cascade,
 livekit_room_id text, contact_id uuid, started_at timestamptz not null default now(), ended_at timestamptz,
 outcome text not null default 'in_progress' check(outcome in ('in_progress','completed','missed','failed')),
 summary text check(summary is null or length(summary)<=2000), agent_job_id text unique,
 agent_job_status text, agent_job_state_updated_at bigint, agent_context jsonb, agent_context_updated_at timestamptz,
 agent_results jsonb, created_at timestamptz not null default now(), primary key(id,tenant_id),
 unique(tenant_id,livekit_room_id), foreign key(contact_id,tenant_id) references public.contacts(id,tenant_id)
);
create index calls_tenant_started_idx on public.calls(tenant_id,started_at desc);
create index calls_tenant_outcome_idx on public.calls(tenant_id,outcome,started_at desc);

create table public.service_catalog (
 id uuid not null default gen_random_uuid(), tenant_id uuid not null references public.organizations(id) on delete cascade,
 name text not null check(length(btrim(name)) between 1 and 120),
 description text check(description is null or length(description)<=1000),
 duration_minutes integer not null check(duration_minutes between 5 and 720),
 buffer_before_minutes integer not null default 0 check(buffer_before_minutes between 0 and 240),
 buffer_after_minutes integer not null default 0 check(buffer_after_minutes between 0 and 240),
 active boolean not null default true,
 created_by uuid not null references auth.users(id) on delete restrict,
 updated_by uuid not null references auth.users(id) on delete restrict,
 created_at timestamptz not null default now(), updated_at timestamptz not null default now(),
 primary key(id,tenant_id)
);
create index service_catalog_tenant_active_idx on public.service_catalog(tenant_id,active,name);
create table public.schedulable_resources (
 id uuid not null default gen_random_uuid(), tenant_id uuid not null references public.organizations(id) on delete cascade,
 name text not null check(length(btrim(name)) between 1 and 120),
 kind text not null check(kind in ('technician','room','vehicle','equipment','capacity')),
 description text check(description is null or length(description)<=1000),
 active boolean not null default true,
 created_by uuid not null references auth.users(id) on delete restrict,
 updated_by uuid not null references auth.users(id) on delete restrict,
 created_at timestamptz not null default now(), updated_at timestamptz not null default now(),
 primary key(id,tenant_id)
);
create index schedulable_resources_tenant_idx on public.schedulable_resources(tenant_id,active,kind,name);
create table public.service_resource_eligibility (
 tenant_id uuid not null references public.organizations(id) on delete cascade,
 service_id uuid not null, resource_id uuid not null,
 created_by uuid not null references auth.users(id) on delete restrict, created_at timestamptz not null default now(),
 primary key(tenant_id,service_id,resource_id),
 foreign key(service_id,tenant_id) references public.service_catalog(id,tenant_id) on delete cascade,
 foreign key(resource_id,tenant_id) references public.schedulable_resources(id,tenant_id) on delete cascade
);
create index service_resource_eligibility_resource_idx on public.service_resource_eligibility(tenant_id,resource_id);

create table public.service_requests (
 id uuid not null default gen_random_uuid(), tenant_id uuid not null references public.organizations(id) on delete cascade,
 contact_id uuid, call_id uuid, idempotency_key text,
 category text not null check(length(btrim(category)) between 1 and 80),
 description text not null check(length(btrim(description)) between 1 and 2000),
 urgency text not null default 'normal' check(urgency in ('low','normal','high','emergency')),
 status text not null default 'new' check(status in ('new','in_progress','waiting','resolved','cancelled')),
 preferred_contact_time text check(preferred_contact_time is null or length(preferred_contact_time)<=120),
 created_at timestamptz not null default now(), updated_at timestamptz not null default now(),
 primary key(id,tenant_id), unique(tenant_id,idempotency_key),
 foreign key(contact_id,tenant_id) references public.contacts(id,tenant_id),
 foreign key(call_id,tenant_id) references public.calls(id,tenant_id)
);
create index service_requests_tenant_status_created_idx on public.service_requests(tenant_id,status,created_at desc);

create table public.appointments (
 id uuid not null default gen_random_uuid(), tenant_id uuid not null references public.organizations(id) on delete cascade,
 contact_id uuid, call_id uuid, idempotency_key text,
 service_name text not null check(length(btrim(service_name)) between 1 and 160),
 service_id uuid, resource_id uuid, duration_minutes integer check(duration_minutes is null or duration_minutes between 1 and 720),
 buffer_before_minutes integer not null default 0 check(buffer_before_minutes between 0 and 240),
 buffer_after_minutes integer not null default 0 check(buffer_after_minutes between 0 and 240),
 notes text check(notes is null or length(notes)<=2000), starts_at timestamptz not null, ends_at timestamptz not null,
 status text not null default 'scheduled' check(status in ('scheduled','cancelled','completed')),
 created_at timestamptz not null default now(), updated_at timestamptz not null default now(),
 primary key(id,tenant_id), unique(tenant_id,idempotency_key),
 foreign key(contact_id,tenant_id) references public.contacts(id,tenant_id),
 foreign key(call_id,tenant_id) references public.calls(id,tenant_id),
 foreign key(service_id,tenant_id) references public.service_catalog(id,tenant_id),
 foreign key(resource_id,tenant_id) references public.schedulable_resources(id,tenant_id),
 check(ends_at>starts_at)
);
create index appointments_tenant_start_idx on public.appointments(tenant_id,status,starts_at);
create index appointments_resource_start_idx on public.appointments(tenant_id,resource_id,status,starts_at);
create index appointments_service_idx on public.appointments(tenant_id,service_id,status);

create table public.calendar_exceptions (
 tenant_id uuid not null references public.organizations(id) on delete cascade, exception_date date not null,
 intervals jsonb not null default '[]'::jsonb, label text check(label is null or length(label)<=160),
 created_by uuid not null references auth.users(id) on delete restrict,
 updated_by uuid not null references auth.users(id) on delete restrict,
 created_at timestamptz not null default now(), updated_at timestamptz not null default now(),
 primary key(tenant_id,exception_date), check(jsonb_typeof(intervals)='array')
);
create table public.livekit_tool_events (
 id uuid primary key default gen_random_uuid(), tenant_id uuid not null references public.organizations(id) on delete cascade,
 call_id uuid not null, tool_name text not null check(length(tool_name)<=80),
 outcome text not null check(length(outcome)<=40), summary jsonb not null default '{}'::jsonb,
 created_at timestamptz not null default now(),
 foreign key(call_id,tenant_id) references public.calls(id,tenant_id) on delete cascade
);
create index livekit_tool_events_call_idx on public.livekit_tool_events(tenant_id,call_id,created_at);

create table private.livekit_room_bindings (
 room_name text primary key check(length(room_name) between 1 and 128), tenant_id uuid not null, call_id uuid not null,
 created_at timestamptz not null default now(), unique(tenant_id,call_id),
 foreign key(call_id,tenant_id) references public.calls(id,tenant_id) on delete cascade
);
create table private.livekit_webhook_events (
 event_id text primary key, event_type text not null, room_name text,
 processing_status text not null check(processing_status in ('processed','unknown_room','ignored')),
 received_at timestamptz not null default now()
);
create index livekit_webhook_received_idx on private.livekit_webhook_events(received_at);
create table private.agent_api_nonces (
 nonce text primary key, expires_at timestamptz not null, created_at timestamptz not null default now()
);
create index agent_api_nonces_expiry_idx on private.agent_api_nonces(expires_at);
create table private.automation_events (
 id uuid not null default gen_random_uuid(), tenant_id uuid not null references public.organizations(id) on delete cascade,
 event_type text not null, payload jsonb not null default '{}'::jsonb, idempotency_key text not null,
 status text not null default 'pending' check(status in ('pending','processing','delivered','failed')),
 attempts integer not null default 0 check(attempts>=0), last_error text, delivery_ref text, locked_at timestamptz,
 available_at timestamptz not null default now(), created_at timestamptz not null default now(),
 updated_at timestamptz not null default now(), unique(tenant_id,idempotency_key)
);
create index automation_events_pending_idx on private.automation_events(status,available_at,created_at);
create table private.auth_rate_limit_buckets (
 bucket_hash text primary key, window_started_at timestamptz not null,
 attempts integer not null default 0 check(attempts>=0), blocked_until timestamptz,
 updated_at timestamptz not null default now()
);

create or replace function private.is_org_member(p_tenant_id uuid)
returns boolean language sql stable security definer set search_path=''
as $$ select exists(select 1 from public.memberships m where m.tenant_id=p_tenant_id and m.user_id=(select auth.uid())); $$;
create or replace function private.has_org_role(p_tenant_id uuid,p_roles text[])
returns boolean language sql stable security definer set search_path=''
as $$ select exists(select 1 from public.memberships m where m.tenant_id=p_tenant_id and m.user_id=(select auth.uid()) and m.role=any(p_roles)); $$;
revoke all on function private.is_org_member(uuid) from public,anon;
revoke all on function private.has_org_role(uuid,text[]) from public,anon;
grant execute on function private.is_org_member(uuid) to authenticated;
grant execute on function private.has_org_role(uuid,text[]) to authenticated;

alter table public.user_profiles enable row level security;
alter table public.organizations enable row level security;
alter table public.memberships enable row level security;
alter table public.business_profiles enable row level security;
alter table public.contacts enable row level security;
alter table public.calls enable row level security;
alter table public.service_catalog enable row level security;
alter table public.schedulable_resources enable row level security;
alter table public.service_resource_eligibility enable row level security;
alter table public.service_requests enable row level security;
alter table public.appointments enable row level security;
alter table public.calendar_exceptions enable row level security;
alter table public.livekit_tool_events enable row level security;

create policy user_profiles_read_self on public.user_profiles for select to authenticated using(user_id=(select auth.uid()));
create policy user_profiles_insert_self on public.user_profiles for insert to authenticated with check(user_id=(select auth.uid()));
create policy user_profiles_update_self on public.user_profiles for update to authenticated using(user_id=(select auth.uid())) with check(user_id=(select auth.uid()));
create policy organizations_read_members on public.organizations for select to authenticated using((select private.is_org_member(id)));
create policy organizations_create_self on public.organizations for insert to authenticated with check(created_by=(select auth.uid()));
create policy organizations_update_admins on public.organizations for update to authenticated using((select private.has_org_role(id,array['owner','admin']))) with check((select private.has_org_role(id,array['owner','admin'])));
create policy organizations_delete_owner on public.organizations for delete to authenticated using((select private.has_org_role(id,array['owner'])));
create policy memberships_read_org on public.memberships for select to authenticated using((select private.is_org_member(tenant_id)));
create policy memberships_bootstrap_owner on public.memberships for insert to authenticated with check(user_id=(select auth.uid()) and role='owner' and exists(select 1 from public.organizations o where o.id=tenant_id and o.created_by=(select auth.uid())));
create policy memberships_manage_admins on public.memberships for all to authenticated
 using((select private.has_org_role(tenant_id,array['owner','admin'])))
 with check((role<>'owner' and (select private.has_org_role(tenant_id,array['owner','admin']))) or (role='owner' and (select private.has_org_role(tenant_id,array['owner']))));
create policy business_profiles_read_org on public.business_profiles for select to authenticated using((select private.is_org_member(tenant_id)));
create policy business_profiles_insert_admin on public.business_profiles for insert to authenticated with check((select private.has_org_role(tenant_id,array['owner','admin'])));
create policy business_profiles_update_admin on public.business_profiles for update to authenticated using((select private.has_org_role(tenant_id,array['owner','admin']))) with check((select private.has_org_role(tenant_id,array['owner','admin'])));
create policy contacts_read_org on public.contacts for select to authenticated using((select private.is_org_member(tenant_id)));
create policy contacts_insert_ops on public.contacts for insert to authenticated with check((select private.has_org_role(tenant_id,array['owner','admin','operator'])));
create policy contacts_update_ops on public.contacts for update to authenticated using((select private.has_org_role(tenant_id,array['owner','admin','operator']))) with check((select private.has_org_role(tenant_id,array['owner','admin','operator'])));
create policy contacts_delete_admin on public.contacts for delete to authenticated using((select private.has_org_role(tenant_id,array['owner','admin'])));
create policy calls_read_org on public.calls for select to authenticated using((select private.is_org_member(tenant_id)));
create policy requests_read_org on public.service_requests for select to authenticated using((select private.is_org_member(tenant_id)));
create policy requests_insert_ops on public.service_requests for insert to authenticated with check((select private.has_org_role(tenant_id,array['owner','admin','operator'])));
create policy requests_update_ops on public.service_requests for update to authenticated using((select private.has_org_role(tenant_id,array['owner','admin','operator']))) with check((select private.has_org_role(tenant_id,array['owner','admin','operator'])));
create policy requests_delete_admin on public.service_requests for delete to authenticated using((select private.has_org_role(tenant_id,array['owner','admin'])));
create policy appointments_read_org on public.appointments for select to authenticated using((select private.is_org_member(tenant_id)));
create policy appointments_insert_ops on public.appointments for insert to authenticated with check((select private.has_org_role(tenant_id,array['owner','admin','operator'])));
create policy appointments_update_ops on public.appointments for update to authenticated using((select private.has_org_role(tenant_id,array['owner','admin','operator']))) with check((select private.has_org_role(tenant_id,array['owner','admin','operator'])));
create policy appointments_delete_admin on public.appointments for delete to authenticated using((select private.has_org_role(tenant_id,array['owner','admin'])));
create policy services_read_org on public.service_catalog for select to authenticated using((select private.is_org_member(tenant_id)));
create policy services_insert_admin on public.service_catalog for insert to authenticated with check((select private.has_org_role(tenant_id,array['owner','admin'])));
create policy services_update_admin on public.service_catalog for update to authenticated using((select private.has_org_role(tenant_id,array['owner','admin']))) with check((select private.has_org_role(tenant_id,array['owner','admin'])));
create policy resources_read_org on public.schedulable_resources for select to authenticated using((select private.is_org_member(tenant_id)));
create policy resources_insert_admin on public.schedulable_resources for insert to authenticated with check((select private.has_org_role(tenant_id,array['owner','admin'])));
create policy resources_update_admin on public.schedulable_resources for update to authenticated using((select private.has_org_role(tenant_id,array['owner','admin']))) with check((select private.has_org_role(tenant_id,array['owner','admin'])));
create policy eligibility_read_org on public.service_resource_eligibility for select to authenticated using((select private.is_org_member(tenant_id)));
create policy eligibility_manage_admin on public.service_resource_eligibility for all to authenticated using((select private.has_org_role(tenant_id,array['owner','admin']))) with check((select private.has_org_role(tenant_id,array['owner','admin'])));
create policy calendar_exceptions_read_org on public.calendar_exceptions for select to authenticated using((select private.is_org_member(tenant_id)));
create policy calendar_exceptions_manage_admin on public.calendar_exceptions for all to authenticated using((select private.has_org_role(tenant_id,array['owner','admin']))) with check((select private.has_org_role(tenant_id,array['owner','admin'])));
create policy tool_events_read_org on public.livekit_tool_events for select to authenticated using((select private.is_org_member(tenant_id)));

revoke all on all tables in schema public from anon,authenticated;
grant select,insert,update,delete on public.user_profiles,public.organizations,public.memberships,public.business_profiles,public.contacts,public.service_requests,public.appointments,public.service_catalog,public.schedulable_resources,public.service_resource_eligibility,public.calendar_exceptions to authenticated;
grant select on public.calls,public.livekit_tool_events to authenticated;
grant all on all tables in schema public to service_role;
grant all on all tables in schema private to service_role;
