# Client One

**Recepción inteligente y operaciones para empresas de servicios.**

Client One es un SaaS multisectorial con dos planes: Mensajes (149 €/mes, WhatsApp) y Omnicanal (299 €/mes, WhatsApp + teléfono), ambos provisionales. Mensajes ofrece atención por WhatsApp; Omnicanal añade el canal telefónico al mismo núcleo. Ambos canales comparten contexto y datos por empresa; no son agentes aislados.

## Web pública y aplicación

La web utiliza **Next.js 16 App Router, React 19, TypeScript, Tailwind CSS, Framer Motion y React Three Fiber / Three.js**.

- `/` es la landing pública de Client One: propuesta de valor, capacidades, precios orientativos y preguntas frecuentes.
- `/auth/` contiene el acceso, alta de cuenta, recuperación de contraseña y creación/selección de empresa mediante Supabase Auth.
- `/dashboard/` contiene el centro de mando, llamadas, solicitudes, agenda, contactos, recepcionista, servicios, equipo, automatizaciones y configuración.
- La landing y el dashboard comparten marca y sistema de diseño, pero son experiencias separadas.
- No hay todavía pasarela de pago ni checkout conectado. Los botones no simulan cobros; el acceso al dashboard sigue requiriendo las credenciales de una sesión válida.

## Desarrollo local

Requiere Node.js 20 o superior y Python 3.11+ para el backend.

```bash
npm install
npm run dev
```

Frontend: http://localhost:3000

Opcionalmente define `NEXT_PUBLIC_API_URL` en `.env.local` para indicar la URL del backend. Por defecto, la aplicación permite introducir la URL desde el diálogo de conexión. En local puede utilizarse `http://127.0.0.1:8000`. La API debe permitir CORS desde el origen del frontend.

Compilación:

```bash
npm run build
npm run start
```

Comprobación de tipos:

```bash
npm run lint
```

## Publicación estática

El proyecto mantiene `output: 'export'` para la vista previa de GitHub Pages. El workflow de GitHub Actions construye Next.js y publica el directorio `out/`. La configuración aplica el prefijo `/Client-One` en Pages.

La exportación estática sirve la landing y el shell del dashboard. Las operaciones autenticadas del dashboard necesitan una API desplegada y accesible por HTTPS. El frontend estático no sustituye al backend.

## Conectar con el backend

Abre `/auth/`, introduce la URL HTTPS de la API, crea tu cuenta y confirma el correo. Tras iniciar sesión, Client One recupera tus empresas o crea una nueva con su perfil inicial. Los tokens de acceso y refresh se mantienen en `sessionStorage` y se renuevan automáticamente. El registro público del backend permanece desactivado por defecto hasta configurar Auth y el correo real; la opción manual de conexión se conserva para desarrollo legado.

El flujo de `/auth/` utiliza la API v2 de Supabase Auth/PostgreSQL para login, selección/creación de empresa y recuperación completa de contraseña. El dashboard consume Supabase v2 para perfil, llamadas, solicitudes, contactos, servicios, agenda y recursos. El registro público permanece desactivado por defecto hasta configurar SMTP y las URLs de Auth. La API y las RPC internas de LiveKit ya tienen un puente PostgreSQL; requiere `SUPABASE_SECRET_KEY` en el backend. La conexión HTTP del Agent Builder todavía necesita una API pública desplegada y sus secretos compartidos. Consulta `docs/supabase.md` y `docs/agent-builder-setup.md` para los límites exactos.



### Comprobar la conexión antes de iniciar sesión

En la pantalla de acceso, utiliza **Comprobar API y base de datos** después de introducir la URL del backend. La comprobación consulta `GET /health/ready` y distingue entre una API disponible, una API que responde pero no puede acceder a su base de datos y una URL inaccesible. Si la API está alojada en un dominio distinto, su configuración `CLIENT_ONE_CORS_ORIGINS` debe incluir el origen exacto del frontend (en GitHub Pages, `https://jaimefg19034.github.io`). La URL del proyecto Supabase no es la URL de Client One API.

## Backend

El backend FastAPI mantiene los datos multiempresa, permisos por rol, catálogo de servicios, solicitudes, contactos, llamadas, agenda y herramientas seguras para LiveKit. Consulta:
- `docs/architecture.md`
- `docs/api.md`
- `docs/livekit-integration.md`
- `docs/agent-tools.md`
- `docs/voice-agent-playbook.md`
- `docs/voice-agent-evaluation.md`
- `docs/automation.md`
- `docs/scheduling.md`
- `docs/account-verification-and-recovery.md`
- `docs/no-cost-development.md`
- `docs/cancellation-and-billing.md`
- `docs/supabase.md`
- WhatsApp inbox, outbound queue, consent ledger, Meta transport and encrypted tenant credential vault: see `docs/whatsapp-integration.md`, `docs/whatsapp-outbound-queue.md`, `docs/whatsapp-consent-ledger.md` and `docs/whatsapp-meta-adapter.md`, `docs/whatsapp-credential-vault.md` and `docs/whatsapp-worker.md`. Supabase storage/RPCs are applied with private RLS and no client grants; AES-256-GCM vault, owner/admin-only credential provisioning/revocation endpoints and an opt-in lease-aware worker are implemented with tests. The worker is not enabled, no encryption key or Meta credential is configured, and the credentials table is empty. No live WhatsApp messages are sent.
- Supabase security: RLS is enabled on all private operational tables; shared PostgreSQL auth rate limiting and its readiness probe are installed but await backend secret/flag configuration.
- `docs/product-status.md` — matriz real de capacidades, bloqueos de producción y criterios de piloto/lanzamiento.
- `docs/whatsapp-integration.md`, `docs/whatsapp-webhook-security.md`, `docs/whatsapp-outbound-policy.md`, `docs/whatsapp-outbound-queue.md` y `docs/whatsapp-consent-ledger.md` — arquitectura del canal, seguridad del webhook, cola de salida y consentimiento auditable.

## Estado funcional actual

| Área | Estado |
|---|---|
| Landing, navegación y acceso responsive | Implementado; publicación estática en GitHub Pages |
| Alta, inicio de sesión, refresh de sesión y recuperación | Flujos frontend y API v2 implementados; requieren API pública, Supabase Auth y correo/redirects configurados |
| Organizaciones y aislamiento multiempresa | Esquema Supabase, RLS y operaciones v2 implementadas; pendiente recorrido E2E con dos usuarios y dos empresas |
| Equipo y permisos | Listado, cambio de roles y eliminación con restricciones owner/admin; invitaciones por correo aún no habilitadas |
| Contactos, llamadas y solicitudes | API v2 y vistas conectadas; dependen de API/Supabase operativos |
| Catálogo, recursos y elegibilidad | API y gestión de recursos implementadas; comprobar el recorrido real con datos de staging |
| Agenda | Disponibilidad, asignación de recursos, creación y gestión de citas implementadas en backend; la interfaz de calendario sigue siendo una vista inicial |
| Automatizaciones | Outbox, firma HMAC, reintentos y worker disponibles; no hay destinos externos activados por defecto |
| Recepcionista y configuración de empresa | Perfil y reglas editables desde el dashboard; no actualiza por sí solo el agente remoto de LiveKit |
| LiveKit | Sesiones, validación de webhooks y herramientas de servidor preparadas; falta despliegue público, configuración HTTP de Builder y prueba E2E |
| Facturación | Sin checkout ni suscripciones. Los precios de Mensajes (149 €) y Omnicanal (299 €) son orientativos; la prueba de 14 días es una política prevista, no activa |

## Límites y condiciones antes de producción

- **La web publicada no es el backend.** GitHub Pages sirve la exportación estática; FastAPI necesita alojamiento HTTPS independiente.
- El backend conserva rutas legacy que utilizan SQLite. Aunque las rutas v2 principales usan Supabase, no debe eliminarse el volumen persistente ni escalarse horizontalmente hasta completar la migración y validar concurrencia.
- El alta pública debe permanecer desactivada hasta configurar SMTP, URLs de confirmación y recuperación, límites antiabuso y una prueba real del flujo completo.
- Las políticas RLS y las migraciones están aplicadas, pero todavía falta una prueba de autorización con identidades reales de dos organizaciones distintas.
- El equipo no ofrece invitaciones por email todavía. La lista muestra identificadores de usuario porque no existe aún un directorio compartido seguro de datos personales.
- La agenda dispone de lógica backend para disponibilidad y asignación; la cuadrícula semanal de la interfaz no equivale todavía a un calendario horario completo con edición visual de arrastrar y soltar.
- La vista de llamadas muestra metadatos y resúmenes disponibles; no incluye reproducción de audio ni transcripción completa.
- La pantalla de recepcionista edita el perfil operativo de la empresa. No modifica automáticamente la configuración alojada en LiveKit Cloud.
- El agente no debe afirmar que ha creado solicitudes, enviado avisos o reservado citas hasta que las herramientas HTTP autenticadas estén conectadas y la API haya confirmado la operación.
- No hay número telefónico, SIP trunk, agente desplegado ni pruebas de llamadas telefónicas reales.
- No hay checkout, suscripciones, cobros ni cancelación autoservicio. La prueba gratuita de 14 días está documentada como política futura, no está activa.
- El modo demostración utiliza datos ficticios y debe distinguirse siempre de los datos reales de una organización.

## Principios de producto

- El producto es genérico; la experiencia de cada empresa es especializada.
- La IA interpreta la conversación. El backend valida permisos, conserva el estado y ejecuta acciones.
- Nunca se confirma una cita, aviso o registro si el sistema no ha confirmado la operación.
- Los datos de cada empresa deben permanecer aislados.
- No integrar servicios de pago ni desplegar recursos facturables sin aprobación.
