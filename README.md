# Client One

**Recepción inteligente y operaciones para empresas de servicios.**

Client One es un SaaS multisectorial: un núcleo común de recepción conversacional, gestión de solicitudes, agenda y automatizaciones, especializado mediante la configuración de cada empresa.

## Web pública y aplicación

La web utiliza **Next.js 14+ App Router, React 18, TypeScript estricto, Tailwind CSS, Framer Motion y React Three Fiber / Three.js**.

- `/` es la landing pública de Client One: propuesta de valor, capacidades, precios orientativos y preguntas frecuentes.
- `/dashboard/` conserva la aplicación privada existente: centro de mando, llamadas, solicitudes, agenda, contactos, recepcionista, servicios, equipo, automatizaciones y configuración.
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

En el menú de espacio de trabajo selecciona **Conectar espacio de trabajo** e introduce:
- URL de la API.
- ID de organización (tenant).
- Token de sesión válido.

El token se mantiene en `sessionStorage`, no en el almacenamiento persistente. El backend todavía no expone registro/login público, por lo que la interfaz no inventa un sistema de autenticación ni genera credenciales. La capa local ya prepara tokens de verificación y recuperación de un solo uso, además de un limitador de intentos; aún no hay endpoints públicos ni envío de correo. Antes de producción habrá que conectar un proveedor de correo, usar un limitador compartido, habilitar signup/login seguro, cookies HttpOnly, CSRF y controles antiabuso.

## Backend

El backend FastAPI mantiene los datos multiempresa, permisos por rol, catálogo de servicios, solicitudes, contactos, llamadas, agenda y herramientas seguras para LiveKit. Consulta:
- `docs/architecture.md`
- `docs/api.md`
- `docs/livekit-integration.md`
- `docs/agent-tools.md`
- `docs/automation.md`
- `docs/scheduling.md`
- `docs/account-verification-and-recovery.md`
- `docs/no-cost-development.md`
- `docs/supabase.md`

## Límites actuales

- No hay checkout, suscripciones ni confirmación de pago implementados.
- Las métricas gráficas y algunos indicadores del centro de mando son ilustrativos hasta disponer de endpoints agregados y métricas fiables.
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
