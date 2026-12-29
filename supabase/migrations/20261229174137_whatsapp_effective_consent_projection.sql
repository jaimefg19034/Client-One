-- Tenant-filtered projection of the latest consent event per recipient and purpose.
create or replace view public.whatsapp_effective_consents
with (security_invoker=true)
as
select distinct on (tenant_id,phone_number_id,customer_wa_id,purpose)
 tenant_id,phone_number_id,customer_wa_id,purpose,decision,source,evidence_ref,
 occurred_at,recorded_at,id as consent_event_id
from public.whatsapp_consent_events
order by tenant_id,phone_number_id,customer_wa_id,purpose,occurred_at desc,recorded_at desc,id desc;
revoke all on public.whatsapp_effective_consents from public,anon,authenticated;
grant select on public.whatsapp_effective_consents to authenticated;
grant select on public.whatsapp_effective_consents to service_role;
