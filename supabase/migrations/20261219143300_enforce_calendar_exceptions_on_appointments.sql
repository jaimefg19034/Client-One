create or replace function private.enforce_calendar_hours()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
declare
 v_timezone text;
 v_opening_hours jsonb;
 v_intervals jsonb;
 v_interval jsonb;
 v_day_key text;
 v_local_start timestamp;
 v_local_end timestamp;
 v_start_time time;
 v_end_time time;
 v_allowed boolean := false;
 v_has_exception boolean := false;
begin
 select bp.timezone,bp.opening_hours
 into v_timezone,v_opening_hours
 from public.business_profiles bp
 where bp.tenant_id = new.tenant_id;

 if not found or v_opening_hours is null or v_opening_hours = '{}'::jsonb then
  return new;
 end if;

 if not exists(select 1 from pg_catalog.pg_timezone_names z where z.name = v_timezone) then
  raise exception 'business timezone is invalid' using errcode='22023';
 end if;

 v_local_start := new.starts_at at time zone v_timezone;
 v_local_end := new.ends_at at time zone v_timezone;
 if v_local_start::date <> v_local_end::date then
  raise exception 'appointment must fit within one local business day' using errcode='23P01';
 end if;

 select ce.intervals into v_intervals
 from public.calendar_exceptions ce
 where ce.tenant_id = new.tenant_id
   and ce.exception_date = v_local_start::date;
 v_has_exception := found;

 if not v_has_exception then
  v_day_key := case extract(isodow from v_local_start)::integer
   when 1 then 'monday'
   when 2 then 'tuesday'
   when 3 then 'wednesday'
   when 4 then 'thursday'
   when 5 then 'friday'
   when 6 then 'saturday'
   else 'sunday'
  end;
  v_intervals := coalesce(v_opening_hours -> v_day_key,'[]'::jsonb);
 end if;

 if jsonb_typeof(v_intervals) <> 'array' then
  raise exception 'calendar intervals are invalid' using errcode='22023';
 end if;

 for v_interval in select value from jsonb_array_elements(v_intervals)
 loop
  if jsonb_typeof(v_interval) <> 'object'
    or coalesce(v_interval ->> 'start','') !~ '^(?:[01][0-9]|2[0-3]):[0-5][0-9]$'
    or coalesce(v_interval ->> 'end','') !~ '^(?:[01][0-9]|2[0-3]):[0-5][0-9]$' then
   raise exception 'calendar interval format is invalid' using errcode='22023';
  end if;
  v_start_time := (v_interval ->> 'start')::time;
  v_end_time := (v_interval ->> 'end')::time;
  if v_end_time <= v_start_time then
   raise exception 'calendar interval end must follow start' using errcode='22023';
  end if;
  if v_local_start::time >= v_start_time and v_local_end::time <= v_end_time then
   v_allowed := true;
   exit;
  end if;
 end loop;

 if not v_allowed then
  if v_has_exception then
   raise exception 'appointment falls on a closed or unavailable date' using errcode='23P01';
  end if;
  raise exception 'appointment is outside configured business hours' using errcode='23P01';
 end if;

 return new;
end;
$$;

revoke all on function private.enforce_calendar_hours() from public,anon,authenticated;

drop trigger if exists appointments_enforce_calendar_hours on public.appointments;
create trigger appointments_enforce_calendar_hours
before insert or update of tenant_id,starts_at,ends_at
on public.appointments
for each row execute function private.enforce_calendar_hours();