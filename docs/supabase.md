# Supabase — Client One

## Proyecto conectado

- Proyecto: `Client-One`
- Ref: `wtopmknjqvnvgkxqzzre`
- Región: `eu-west-1` (Europa)
- PostgreSQL: 17
- Estado consultado: `ACTIVE_HEALTHY`
- Plan: Free. No activar recursos de pago sin aprobación.

## Arquitectura actual

Supabase es el proveedor de identidad y la base de datos principal de las operaciones que ya se han migrado a la API v2. Supabase Auth verifica credenciales y sesiones. `memberships` es la fuente de autorización por empresa; nunca se toman roles de `user_metadata`.

El backend FastAPI utiliza la publishable key para Auth/PostgREST y reenvía el JWT del usuario para que PostgreSQL aplique RLS. Para operaciones internas de LiveKit y el worker de outbox existe un canal separado con `SUPABASE_SECRET_KEY` (`sb_secret_...`), enviado exclusivamente en el header `apikey`, nunca como Bearer ni al navegador. Este canal solo invoca RPCs de servidor restringidas al rol `service_role`.

El dashboard ya utiliza `/api/v2/*` para:
- Perfil y configuración de empresa.
- Contactos y anonimización.
- Historial y resumen de llamadas (sin devolver campos internos de contexto ni resultados estructurados sensibles).
- Solicitudes y transiciones de estado.
- Catálogo de servicios.
- Agenda: listar, crear, reprogramar y cancelar citas.

Las rutas antiguas `/api/v1/*` siguen disponibles para compatibilidad/desarrollo local, pero no se deben mezclar sus tokens SQLite con sesiones Supabase. La integración interna de LiveKit ya dispone de RPCs PostgreSQL para crear el vínculo de sala, cargar contexto, capturar y confirmar contactos, registrar solicitudes, reservar citas, auditar herramientas, procesar webhooks y guardar informes de fin de llamada. La API v2 de creación de sesiones y los endpoints Builder utilizan ese puente cuando `SUPABASE_SECRET_KEY` está configurada. Sin esa clave, la integración devuelve no disponible en lugar de escribir silenciosamente en SQLite. El canal HMAC legado permanece para compatibilidad con el worker anterior.

## Esquema

- Identidad: `user_profiles` enlazada a `auth.users`.
- Multiempresa: `organizations`, `memberships`, `business_profiles`.
- Operación: `contacts`, `calls`, `service_requests`, `appointments`.
- Capacidad: `service_catalog`, `schedulable_resources`, `service_resource_eligibility`, `calendar_exceptions`.
- Auditoría: `livekit_tool_events`.
- Datos privados: `private.livekit_room_bindings`, `private.livekit_webhook_events`, `private.agent_api_nonces`, `private.automation_events`, `private.auth_rate_limit_buckets` y `private.whatsapp_webhook_events`. RLS está habilitado en las seis tablas; no hay políticas para clientes, anon/authenticated no tienen permisos directos y `service_role` conserva el acceso de servidor.

Vistas de lectura con `security_invoker=true`:
- `calls_with_contacts`
- `service_requests_with_context`
- `appointments_with_context`

Estas vistas respetan las políticas RLS de las tablas base.

## Seguridad y reglas de negocio en PostgreSQL

- RLS está activado en todas las tablas públicas.
- Los helpers de autorización viven en `private`, usan `search_path=''` y resuelven la identidad mediante `private.current_user_id()`, una función estable que evita reevaluar `auth.uid()` por fila en las políticas RLS.
- El alta atómica de empresa se expone mediante un wrapper `SECURITY INVOKER`; su implementación privilegiada está en `private`, valida el usuario autenticado, crea organización/owner/perfil en una transacción y no acepta un owner arbitrario.
- Las políticas diferencian owner/admin/operator/viewer. Un admin no puede asignar el rol owner.
- Un trigger impide eliminar o degradar al último owner de una empresa.
- Los endpoints no aceptan `tenant_id` como prueba de autorización: verifican membresía con el JWT de Supabase y RLS.
- Los datos de llamadas que devuelve la API excluyen `agent_context` y `agent_results`.
- Las solicitudes y citas se escriben mediante RPC transaccionales. Los permisos directos de INSERT/UPDATE/DELETE sobre `service_requests` y `appointments` se han revocado para `authenticated`; no se puede saltar la lógica de negocio desde PostgREST.
- Las transiciones de solicitudes se validan y generan un evento outbox dentro de la misma transacción.
- Las citas asignan el técnico elegible menos cargado, respetan márgenes de preparación/cierre y serializan la asignación mediante advisory locks.
- Restricciones GiST impiden solapamientos por recurso y también entre citas sin recurso asignado.
- Los wrappers RPC expuestos en `public` son `SECURITY INVOKER`; delegan en implementaciones `SECURITY DEFINER` ubicadas en `private`. Estas implementaciones comprueban `auth.uid()` y el rol tenant, fijan `search_path=''` y tienen EXECUTE revocado a `public/anon`.
- La función privada de enqueue no es invocable directamente por usuarios autenticados.
- Supabase Advisors devuelve cero avisos warning/critical; los checks de seguridad, rendimiento y salud están completos, incluidas las políticas de identidad tras optimizar su evaluación.

## Variables de entorno

```dotenv
SUPABASE_URL=https://wtopmknjqvnvgkxqzzre.supabase.co
SUPABASE_PUBLISHABLE_KEY=sb_publishable_...
CLIENT_ONE_PUBLIC_SIGNUP_ENABLED=false
CLIENT_ONE_APP_URL=https://jaimefg19034.github.io/Client-One
CLIENT_ONE_CORS_ORIGINS=https://jaimefg19034.github.io

# Solo en backend/worker; habilita el puente LiveKit y el worker PostgreSQL:
SUPABASE_SECRET_KEY=sb_secret_...
```

La publishable key no es una clave secreta. La secret key es obligatoria para sesiones LiveKit persistidas en Supabase, webhooks, herramientas Builder, informes de llamada y el worker outbox. Nunca configurar `SUPABASE_SECRET_KEY` en el frontend ni en variables `NEXT_PUBLIC_*`.

## Comprobación de disponibilidad

- `GET /health` es un chequeo de vida del proceso y no confirma conectividad con la base de datos.
- `GET /health/ready` comprueba el almacenamiento local legacy y, cuando Supabase está configurado, consulta el endpoint REST de Supabase antes de devolver `status: ready`.
- Si Supabase no responde, la API devuelve HTTP 503; no declara el backend listo basándose únicamente en que FastAPI esté arrancado.
- La respuesta identifica el proveedor configurado y confirma por separado el almacenamiento legacy. No expone URLs internas, claves ni cuerpos de error del proveedor.
- La comprobación de la pantalla de acceso usa este endpoint; una respuesta correcta confirma conectividad básica, no sustituye pruebas de autenticación, RLS o aislamiento entre empresas.

## Autenticación v2

- `app/supabase_gateway.py` implementa llamadas asíncronas a Supabase Auth y PostgREST.
- Endpoints: registro opt-in, login, refresh, logout, recuperación, cambio de contraseña con reautenticación y cambio mediante enlace de recuperación.
- La identidad se valida con `GET /auth/v1/user`.
- Los refresh tokens rotan; el cliente renueva sesión ante un 401 y actualiza el estado del dashboard.
- El alta de empresa se hace con `create_organization`: organización, owner membership y perfil se crean en una sola transacción.
- El listado de empresas usa `get_my_organizations`, filtrado por RLS.
- El registro público sigue desactivado por defecto. Antes de habilitarlo hay que configurar Site URL y Redirect URLs en Supabase Auth y verificar entrega de correo/SMTP.
- Los tokens se mantienen en `sessionStorage` por ahora. Es una mejora frente a almacenamiento persistente, pero sigue siendo accesible desde JavaScript; antes de producción se debe migrar a cookies HttpOnly/Secure/SameSite y protección CSRF.

## Automatizaciones y agenda

La API v2 crea eventos en `private.automation_events` dentro de la misma transacción que solicitudes y citas. Existe `app/supabase_automation_worker.py`, que reclama eventos con `FOR UPDATE SKIP LOCKED`, leases, reintentos exponenciales, máximo de intentos, deduplicación y confirmación de entrega. Sus RPC públicos son wrappers `SECURITY INVOKER`; solo `service_role` puede ejecutarlos. El worker usa `SUPABASE_SECRET_KEY` exclusivamente en el header `apikey`, nunca en `Authorization`, y no expone la clave al frontend. **El worker no está arrancado ni configurado todavía**: faltan la secret key y el destino/secret del webhook en el entorno backend. El worker SQLite permanece para la ruta legacy v1.

La asignación de citas usa técnicos activos y elegibilidad por servicio. Si no hay técnicos activos, usa el modo de capacidad tenant-wide con exclusión de solapamientos. Todavía faltan horarios individuales, vacaciones, rutas, desplazamientos, excepciones de calendario en el asignador y una API de disponibilidad v2.

## Estado de Advisors

La última consulta de Advisors devolvió cero avisos de severidad warning/critical y checks de seguridad, rendimiento y salud completos. Quedan avisos informativos de índices sin uso porque la base aún no tiene carga real; no se eliminan índices preventivamente.

Se comprobó por SQL, usando dos identidades sintéticas dentro de una transacción que se revirtió:
- Cada usuario ve solo su propia empresa; el usuario 1 obtiene cero filas al consultar la empresa del usuario 2.
- `get_my_organizations` devuelve el tenant correcto y el rol owner.
- Crear solicitud, cambiar estado, crear cita y cancelarla produce cuatro eventos outbox en la misma transacción.
- El trigger impide eliminar al último owner.
- Un INSERT directo de cita queda bloqueado por permisos; la función privada de enqueue no es ejecutable directamente por `authenticated`.
- RLS activo en tablas públicas y vistas con seguridad de invocador.
- No se han creado usuarios de prueba persistentes ni cargado datos reales.

## Pendiente antes de producción

1. Configurar Supabase Auth Site URL, Redirect URLs y SMTP real.
2. Habilitar signup solo después de comprobar el flujo de confirmación/recuperación en el dominio final.
3. Configurar `SUPABASE_SECRET_KEY` en el backend para activar el puente LiveKit; desplegar la API y conectar los endpoints HTTP del Agent Builder con el secreto de herramienta y el nombre de sala por metadatos.
4. Configurar y arrancar el worker Supabase con una secret key y un webhook reales; validar reintentos y entregas con un receptor de pruebas.
5. Las migraciones `shared_auth_rate_limit` y `auth_rate_limit_health` ya están aplicadas. Se ha probado la sonda y el bloqueo atómico. Para activarlo en producción, configurar `SUPABASE_SECRET_KEY` solo en backend y `CLIENT_ONE_SHARED_AUTH_RATE_LIMIT=true`; el RPC usa buckets SHA-256 en PostgreSQL y solo `service_role` puede ejecutarlo. La readiness verifica el RPC de salud; si falla, el backend devuelve 503 en lugar de degradar silenciosamente a límites locales.
6. Incorporar API de disponibilidad, horarios individuales, excepciones de calendario y gestión avanzada de recursos.
7. Configurar invitaciones verificadas de miembros con Supabase Auth Admin y SMTP; no se ha habilitado porque requiere una clave privilegiada de servidor y pruebas de entrega.
8. Probar RLS con usuarios reales de dos empresas, incluida separación cross-tenant y roles viewer/operator/admin/owner.
9. Configurar cookies HttpOnly y CSRF antes de producción.
10. Ejecutar tests E2E y despliegue controlado. No hay backend público ni agente LiveKit desplegado.


### Gestión de membresías (20-12-2026)

- La API permite listar membresías, cambiar roles y retirar accesos con el JWT de la persona autenticada; no usa una clave de servicio para estas operaciones.
- Los administradores pueden gestionar únicamente miembros que no sean propietarios. Solo un propietario puede cambiar el rol de otro propietario o asignar el rol owner.
- Las políticas RLS también bloquean directamente la modificación/eliminación de propietarios por administradores y las mutaciones de la propia membresía; no dependen solo de la API.
- El trigger existente mantiene al menos un propietario por empresa.
- Las migraciones `20261220143537_restrict_admin_membership_owner_mutations` y `20261220143553_prevent_self_membership_mutations` están aplicadas y versionadas.
- La interfaz identifica miembros mediante UUID porque el esquema actual no comparte correos entre miembros. La invitación por email sigue pendiente de SMTP y de un flujo Auth Admin seguro.

## Migraciones

Las migraciones aplicadas están versionadas en `supabase/migrations/`. No modificar migraciones ya aplicadas; añadir siempre una nueva migración para cambios futuros.

## WhatsApp storage migration status

The repository includes `supabase/migrations/20261227213000_whatsapp_conversation_storage.sql` for tenant-isolated phone bindings, conversations, messages and private webhook idempotency records. It applies read-only membership policies to the exposed inbox tables and reserves writes for the service role. **This migration is not yet applied to the connected Supabase project.** Do not enable the WhatsApp read API or webhook until the migration has been applied and verified. The private webhook-event table is intentionally not exposed through the Data API.
