# Client One

**Recepción inteligente y operaciones para empresas de servicios.**

Client One es un SaaS multisectorial: un núcleo común de recepción conversacional, gestión de solicitudes, agenda y automatizaciones, especializado mediante la configuración de cada empresa.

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

## Límites actuales

- No hay checkout, suscripciones ni confirmación de pago implementados. La política de cancelación autoservicio y la prueba gratuita prevista de 14 días están documentadas y visibles en la landing/configuración, pero todavía no están activas.
- El gráfico de llamadas del centro de mando se calcula con los registros reales de la semana actual. El indicador de atención automatizada permanece sin calcular hasta disponer de eventos y métricas de resultado fiables.
- La agenda muestra las citas devueltas por API; la cuadrícula semanal es una navegación visual inicial, no una vista de calendario por horas.
- La vista de llamadas no reproduce audio ni muestra transcripciones; la API expone metadatos y resúmenes.
- Administración de miembros, horarios individuales, ausencias, roles detallados y canales telefónicos aún requieren endpoints y pantallas adicionales.
- La pantalla de recepcionista edita el perfil de empresa; no modifica directamente el agente de LiveKit Cloud.
- El modo demostración del dashboard usa datos ficticios y no representa información real.

## Principios de producto

- El producto es genérico; la experiencia de cada empresa es especializada.
- La IA interpreta la conversación. El backend valida permisos, conserva el estado y ejecuta acciones.
- Nunca se confirma una cita, aviso o registro si el sistema no ha confirmado la operación.
- Los datos de cada empresa deben permanecer aislados.
- No integrar servicios de pago ni desplegar recursos facturables sin aprobación.
