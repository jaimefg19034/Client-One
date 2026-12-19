create extension if not exists btree_gist with schema extensions;

alter table public.appointments
  add column occupied_start timestamptz,
  add column occupied_end timestamptz;

update public.appointments
set occupied_start=starts_at-(buffer_before_minutes*interval '1 minute'),
    occupied_end=ends_at+(buffer_after_minutes*interval '1 minute');

alter table public.appointments alter column occupied_start set not null;
alter table public.appointments alter column occupied_end set not null;

create or replace function private.set_appointment_occupied_interval()
returns trigger language plpgsql set search_path=''
as $$
begin
  new.occupied_start := new.starts_at-(new.buffer_before_minutes*interval '1 minute');
  new.occupied_end := new.ends_at+(new.buffer_after_minutes*interval '1 minute');
  return new;
end;
$$;
revoke all on function private.set_appointment_occupied_interval() from public,anon,authenticated;
create trigger appointments_set_occupied_interval
before insert or update of starts_at,ends_at,buffer_before_minutes,buffer_after_minutes
on public.appointments
for each row execute function private.set_appointment_occupied_interval();

create or replace view public.calls_with_contacts
with (security_invoker = true)
as
select c.*, co.display_name as contact_name, co.phone as contact_phone
from public.calls c left join public.contacts co
on co.id=c.contact_id and co.tenant_id=c.tenant_id;

create or replace view public.service_requests_with_context
with (security_invoker = true)
as
select sr.*, co.display_name as contact_name, co.phone as contact_phone, c.summary as call_summary
from public.service_requests sr
left join public.contacts co on co.id=sr.contact_id and co.tenant_id=sr.tenant_id
left join public.calls c on c.id=sr.call_id and c.tenant_id=sr.tenant_id;

create or replace view public.appointments_with_context
with (security_invoker = true)
as
select a.*, co.display_name as contact_name, co.phone as contact_phone, c.summary as call_summary
from public.appointments a
left join public.contacts co on co.id=a.contact_id and co.tenant_id=a.tenant_id
left join public.calls c on c.id=a.call_id and c.tenant_id=a.tenant_id;

revoke all on public.calls_with_contacts, public.service_requests_with_context, public.appointments_with_context from anon, authenticated;
grant select on public.calls_with_contacts, public.service_requests_with_context, public.appointments_with_context to authenticated;

alter table public.appointments add constraint appointments_resource_no_overlap
exclude using gist (tenant_id with =, resource_id with =, tstzrange(occupied_start,occupied_end,'[)') with &&)
where (status='scheduled' and resource_id is not null);
alter table public.appointments add constraint appointments_unassigned_no_overlap
exclude using gist (tenant_id with =, tstzrange(occupied_start,occupied_end,'[)') with &&)
where (status='scheduled' and resource_id is null);