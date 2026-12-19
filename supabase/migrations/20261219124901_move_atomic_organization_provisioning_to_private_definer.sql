alter function public.create_organization(text,text,text,text) set schema private;

create or replace function private.create_organization(
 p_name text,p_slug text,p_sector text default 'general',p_timezone text default 'Europe/Madrid'
) returns table(id uuid,name text,slug text,role text)
language plpgsql security definer set search_path=''
as $$
declare v_user_id uuid:=auth.uid(); v_tenant_id uuid; v_name text:=btrim(p_name); v_slug text:=lower(btrim(p_slug));
begin
 if v_user_id is null then raise exception 'authentication required' using errcode='42501'; end if;
 if length(v_name) not between 1 and 160 then raise exception 'invalid organization name' using errcode='22023'; end if;
 if length(v_slug)>80 or v_slug !~ '^[a-z0-9]+(-[a-z0-9]+)*$' then raise exception 'invalid organization slug' using errcode='22023'; end if;
 if length(btrim(coalesce(p_sector,''))) not between 1 and 80 then raise exception 'invalid sector' using errcode='22023'; end if;
 if not exists(select 1 from pg_catalog.pg_timezone_names z where z.name=btrim(coalesce(p_timezone,''))) then raise exception 'invalid timezone' using errcode='22023'; end if;
 insert into public.organizations(name,slug,created_by) values(v_name,v_slug,v_user_id) returning organizations.id into v_tenant_id;
 insert into public.memberships(user_id,tenant_id,role) values(v_user_id,v_tenant_id,'owner');
 insert into public.business_profiles(tenant_id,sector,timezone) values(v_tenant_id,btrim(p_sector),btrim(p_timezone));
 return query select o.id,o.name,o.slug,m.role from public.organizations o join public.memberships m on m.tenant_id=o.id
 where o.id=v_tenant_id and m.user_id=v_user_id;
end;
$$;
revoke all on function private.create_organization(text,text,text,text) from public,anon;
grant execute on function private.create_organization(text,text,text,text) to authenticated;

create or replace function public.create_organization(
 p_name text,p_slug text,p_sector text default 'general',p_timezone text default 'Europe/Madrid'
) returns table(id uuid,name text,slug text,role text)
language plpgsql security invoker set search_path=''
as $$
begin
 return query select * from private.create_organization(p_name,p_slug,p_sector,p_timezone);
end;
$$;
revoke all on function public.create_organization(text,text,text,text) from public,anon;
grant execute on function public.create_organization(text,text,text,text) to authenticated;