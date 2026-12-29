-- Durable, tenant-scoped WhatsApp consent evidence.
create table public.whatsapp_consent_events (
 id uuid primary key default gen_random_uuid(),
 tenant_id uuid not null references public.organizations(id) on delete cascade,
 phone_number_id text not null,
 customer_wa_id text not null check(customer_wa_id ~ '^[0-9]{6,20}$'),
 purpose text not null check(purpose in ('utility','marketing')),
 decision text not null check(decision in ('opt_in','opt_out')),
 source text not null check(source in ('whatsapp_inbound','web_form','paper_form','verbal','imported','other')),
 evidence_ref text not null check(length(evidence_ref) between 1 and 256),
 idempotency_key text not null check(idempotency_key ~ '^[A-Za-z0-9._:-]{8,160}$'),
 occurred_at timestamptz not null,
 recorded_at timestamptz not null default now(),
 foreign key(phone_number_id,tenant_id) references public.whatsapp_phone_bindings(phone_number_id,tenant_id) on delete cascade,
 unique(tenant_id,idempotency_key)
);
create index whatsapp_consent_effective_idx on public.whatsapp_consent_events(tenant_id,phone_number_id,customer_wa_id,purpose,occurred_at desc,recorded_at desc);
create index whatsapp_consent_audit_idx on public.whatsapp_consent_events(tenant_id,recorded_at desc);
create or replace function private.reject_whatsapp_consent_mutation()
returns trigger language plpgsql set search_path=''
as $$ begin raise exception 'WhatsApp consent evidence is append-only' using errcode='55000'; end; $$;
create trigger whatsapp_consent_events_immutable before update on public.whatsapp_consent_events for each row execute function private.reject_whatsapp_consent_mutation();
alter table public.whatsapp_consent_events enable row level security;
revoke all on public.whatsapp_consent_events from public,anon,authenticated;
grant select on public.whatsapp_consent_events to authenticated;
grant select,insert on public.whatsapp_consent_events to service_role;
create policy whatsapp_consent_events_read_members on public.whatsapp_consent_events for select to authenticated using ((select private.is_org_member(tenant_id)));
create or replace function private.record_whatsapp_consent_event(
 p_phone_number_id text,p_customer_wa_id text,p_purpose text,p_decision text,p_source text,p_evidence_ref text,p_idempotency_key text,p_occurred_at timestamptz
) returns jsonb language plpgsql security definer set search_path=''
as $$
declare v_tenant_id uuid; v_id uuid; v_existing public.whatsapp_consent_events%rowtype;
begin
 if coalesce(current_setting('request.jwt.claim.role',true),'') <> 'service_role' then raise exception 'WhatsApp service authentication required' using errcode='42501'; end if;
 if p_phone_number_id is null or p_phone_number_id !~ '^[0-9]{1,32}$' or p_customer_wa_id is null or p_customer_wa_id !~ '^[0-9]{6,20}$'
  or p_purpose is null or p_purpose not in ('utility','marketing') or p_decision is null or p_decision not in ('opt_in','opt_out') or p_source is null or p_source not in ('whatsapp_inbound','web_form','paper_form','verbal','imported','other')
  or p_evidence_ref is null or length(p_evidence_ref) not between 1 and 256 or p_idempotency_key is null or p_idempotency_key !~ '^[A-Za-z0-9._:-]{8,160}$'
  or p_occurred_at is null or p_occurred_at>now()+interval '5 minutes' or p_occurred_at<now()-interval '10 years' then
  raise exception 'invalid WhatsApp consent evidence' using errcode='22023';
 end if;
 select b.tenant_id into v_tenant_id from public.whatsapp_phone_bindings b where b.phone_number_id=p_phone_number_id and b.status='active';
 if v_tenant_id is null then raise exception 'active WhatsApp phone binding not found' using errcode='P0002'; end if;
 perform pg_catalog.pg_advisory_xact_lock(pg_catalog.hashtextextended(v_tenant_id::text||':wa-consent:'||p_idempotency_key,0));
 select * into v_existing from public.whatsapp_consent_events where tenant_id=v_tenant_id and idempotency_key=p_idempotency_key;
 if found then
  if v_existing.phone_number_id<>p_phone_number_id or v_existing.customer_wa_id<>p_customer_wa_id or v_existing.purpose<>p_purpose or v_existing.decision<>p_decision or v_existing.source<>p_source or v_existing.evidence_ref<>p_evidence_ref or v_existing.occurred_at<>p_occurred_at then
   raise exception 'WhatsApp consent idempotency conflict' using errcode='22023';
  end if;
  return pg_catalog.jsonb_build_object('duplicate',true,'tenant_id',v_tenant_id,'consent_event_id',v_existing.id);
 end if;
 insert into public.whatsapp_consent_events(tenant_id,phone_number_id,customer_wa_id,purpose,decision,source,evidence_ref,idempotency_key,occurred_at)
 values(v_tenant_id,p_phone_number_id,p_customer_wa_id,p_purpose,p_decision,p_source,p_evidence_ref,p_idempotency_key,p_occurred_at) returning id into v_id;
 return pg_catalog.jsonb_build_object('duplicate',false,'tenant_id',v_tenant_id,'consent_event_id',v_id);
end; $$;
create or replace function public.client_one_whatsapp_record_consent(
 p_phone_number_id text,p_customer_wa_id text,p_purpose text,p_decision text,p_source text,p_evidence_ref text,p_idempotency_key text,p_occurred_at timestamptz
) returns jsonb language plpgsql security invoker set search_path=''
as $$ begin
 if coalesce(current_setting('request.jwt.claim.role',true),'') <> 'service_role' then raise exception 'WhatsApp service authentication required' using errcode='42501'; end if;
 return private.record_whatsapp_consent_event(p_phone_number_id,p_customer_wa_id,p_purpose,p_decision,p_source,p_evidence_ref,p_idempotency_key,p_occurred_at);
end; $$;
revoke all on function private.reject_whatsapp_consent_mutation() from public,anon,authenticated;
revoke all on function private.record_whatsapp_consent_event(text,text,text,text,text,text,text,timestamptz) from public,anon,authenticated;
revoke all on function public.client_one_whatsapp_record_consent(text,text,text,text,text,text,text,timestamptz) from public,anon,authenticated;
grant execute on function private.record_whatsapp_consent_event(text,text,text,text,text,text,text,timestamptz) to service_role;
grant execute on function public.client_one_whatsapp_record_consent(text,text,text,text,text,text,text,timestamptz) to service_role;
