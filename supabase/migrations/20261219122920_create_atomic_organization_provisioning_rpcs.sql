create or replace function public.create_organization(
  p_name text,
  p_slug text,
  p_sector text default 'general',
  p_timezone text default 'Europe/Madrid'
)
returns table(id uuid, name text, slug text, role text)
language plpgsql
security invoker
set search_path = ''
as $$
declare
  v_user_id uuid := auth.uid();
  v_tenant_id uuid;
  v_name text := btrim(p_name);
  v_slug text := lower(btrim(p_slug));
begin
  if v_user_id is null then raise exception 'authentication required' using errcode = '42501'; end if;
  if length(v_name) not between 1 and 160 then raise exception 'invalid organization name' using errcode = '22023'; end if;
  if length(v_slug) > 80 or v_slug !~ '^[a-z0-9]+(-[a-z0-9]+)*$' then raise exception 'invalid organization slug' using errcode = '22023'; end if;
  if length(btrim(coalesce(p_sector,''))) not between 1 and 80 then raise exception 'invalid sector' using errcode = '22023'; end if;
  if length(btrim(coalesce(p_timezone,''))) not between 1 and 80 then raise exception 'invalid timezone' using errcode = '22023'; end if;
  insert into public.organizations(name,slug,created_by) values(v_name,v_slug,v_user_id) returning organizations.id into v_tenant_id;
  insert into public.memberships(user_id,tenant_id,role) values(v_user_id,v_tenant_id,'owner');
  insert into public.business_profiles(tenant_id,sector,timezone) values(v_tenant_id,btrim(p_sector),btrim(p_timezone));
  return query select o.id,o.name,o.slug,m.role from public.organizations o join public.memberships m on m.tenant_id=o.id where o.id=v_tenant_id and m.user_id=v_user_id;
end;
$$;
create or replace function public.get_my_organizations()
returns table(id uuid,name text,slug text,role text,created_at timestamptz)
language sql stable security invoker set search_path = ''
as $$ select o.id,o.name,o.slug,m.role,o.created_at from public.organizations o join public.memberships m on m.tenant_id=o.id where m.user_id=(select auth.uid()) order by o.name asc,o.created_at asc; $$;
revoke all on function public.create_organization(text,text,text,text) from public,anon;
revoke all on function public.get_my_organizations() from public,anon;
grant execute on function public.create_organization(text,text,text,text) to authenticated;
grant execute on function public.get_my_organizations() to authenticated;