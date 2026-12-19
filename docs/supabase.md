# Supabase — Client One

## Proyecto conectado
- Proyecto: `Client-One`
- Ref: `wtopmknjqvnvgkxqzzre`
- Región: `eu-west-1` (Europa)
- PostgreSQL: 17
- Estado en el momento de la integración: `ACTIVE_HEALTHY`
- Plan elegido: Free (no activar recursos de pago sin aprobación).

## Arquitectura
Supabase es la base PostgreSQL y el proveedor de identidad previsto para producción. Supabase Auth gestiona identidades, verificación de correo, restablecimiento y sesiones. `memberships` es la fuente de autorización por empresa; nunca se toman roles desde `user_metadata`. Cada tabla de negocio lleva `tenant_id` y RLS aplica aislamiento por pertenencia y rol.

El frontend nunca recibe una clave secreta. La publishable key puede estar en el navegador cuando se integre el SDK; una secret/service-role key solo podrá existir en el backend como variable de entorno. El backend mantiene SQLite para las rutas de negocio v1 y desarrollo local. Se ha añadido una pasarela v2 que valida usuarios con Supabase Auth y realiza llamadas PostgREST con el JWT del usuario y la publishable key, por lo que PostgreSQL aplica RLS. El dashboard actual aún consume v1; no se ha hecho un cambio parcial ni un shadow-write que pueda desincronizar ambas bases.

## Esquema creado
- Identidad/perfiles: `user_profiles` enlazada a `auth.users`.
- Multiempresa: `organizations`, `memberships`, `business_profiles`.
- Operación: `contacts`, `calls`, `service_requests`, `appointments`.
- Catálogo y capacidad: `service_catalog`, `schedulable_resources`, `service_resource_eligibility`, `calendar_exceptions`.
- Auditoría: `livekit_tool_events`.
- Datos internos no expuestos en Data API: `private.livekit_room_bindings`, `private.livekit_webhook_events`, `private.agent_api_nonces`, `private.automation_events`, `private.auth_rate_limit_buckets`.

## Seguridad
- RLS activado en todas las tablas del esquema público.
- Los helpers de RLS se pueden ejecutar desde el rol `authenticated` gracias a `USAGE` limitado sobre `private`; las tablas privadas siguen sin permisos de acceso para usuarios finales.
- Las políticas de lectura/escritura se separaron para evitar solapamientos innecesarios; el alta inicial de owner y la gestión de miembros comparten una sola política de inserción.
- Las tablas no conceden acceso a `anon`; `authenticated` recibe permisos sujetos a políticas RLS.
- Los helpers de autorización viven en `private`, con `search_path` vacío y ejecución limitada.
- Las políticas diferencian owner/admin/operator/viewer. Los administradores no pueden promover usuarios a owner.
- Claves secretas no están guardadas en GitHub ni en el navegador.
- No se ha cargado información real de clientes ni se han creado usuarios de prueba.

## Variables de entorno previstas
```dotenv
SUPABASE_URL=https://wtopmknjqvnvgkxqzzre.supabase.co
NEXT_PUBLIC_SUPABASE_URL=https://wtopmknjqvnvgkxqzzre.supabase.co
NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY=sb_publishable_... # pública; segura en navegador
SUPABASE_SECRET_KEY=sb_secret_...            # solo backend; nunca NEXT_PUBLIC_/VITE_
```

La clave publicable obtenida del proyecto no se incluye en el repositorio. La secret key no se ha recuperado ni compartido.

La última revisión de Advisors devolvió cero avisos de severidad warning/critical y los checks de seguridad, rendimiento y salud finalizaron como completos. Siguen apareciendo avisos informativos de índices no utilizados porque la base está vacía (0 filas); no se eliminan índices útiles antes de tener carga real. La prueba SQL con el rol `authenticated` sin identidad devolvió cero organizaciones visibles y el helper de membresía devolvió `false`; una consulta como `anon` fue rechazada por permisos.

## Estado de Advisors tras el endurecimiento
Se corrigieron los solapamientos de políticas, se añadieron índices para las claves foráneas detectadas y se añadió clave primaria a la outbox. El último hallazgo pendiente era un solapamiento de políticas de inserción en `memberships`; se consolidó en una política única. Repetir Advisors tras esta migración para confirmar el estado final.

## Autenticación v2 implementada
- Pasarela asíncrona `app/supabase_gateway.py`, sin aceptar claves secret/service-role.
- Endpoints de registro (opt-in), login, refresh, logout, recuperación y cambio de contraseña.
- Verificación de identidad con `GET /auth/v1/user`; no se confía en claims de `user_metadata`.
- Listado de empresas mediante RPC RLS-protegida y creación atómica mediante `SECURITY INVOKER`.
- Rate limits por IP y por hash de email para endpoints públicos; el limitador actual usa SQLite y debe migrarse a un store compartido antes de escalar.
- Tests unitarios con transporte HTTP simulado y tests API con cliente Supabase falso.
- Signup permanece desactivado por defecto. El proyecto aún requiere configuración de Site URL/redirect allow-list y verificación de correo/SMTP en Auth antes de habilitarlo.

**Importante:** `/api/v2/*` ya usa Supabase Auth y Postgres para identidad y onboarding; `/api/v1/*` sigue con sesiones SQLite y datos operativos SQLite. No son intercambiables todavía.

## Límites pendientes
1. El backend FastAPI sigue usando SQLite; falta implementar el adaptador PostgreSQL/Supabase y migrar las operaciones transaccionales.
2. Falta integrar Supabase Auth con la API y reemplazar las sesiones propias de SQLite. No activar el registro público hasta completar esa transición.
3. Falta configurar URLs de redirección de Auth y un proveedor SMTP de producción. El correo por defecto de Supabase puede tener límites; no asumir entrega comercial.
4. La asignación de citas debe conservar transacciones/locks y evitar solapamientos bajo concurrencia en PostgreSQL.
5. Falta ejecutar pruebas RLS multiusuario/tenant y revisar Advisors antes de abrir acceso externo.
6. No hay despliegue backend ni conexión LiveKit de producción; no se han activado cobros.

## Migraciones
Las migraciones versionadas de este repositorio reflejan el esquema aplicado al proyecto. Aplicar cambios de DDL mediante nuevas migraciones revisadas; no editar migraciones que ya hayan sido aplicadas en un entorno compartido.
