# Client One

**Recepción inteligente y operaciones para empresas de servicios.**

Client One será un SaaS multisectorial: un núcleo común de recepción conversacional, gestión de solicitudes y automatizaciones, especializado mediante la configuración de cada empresa y módulos sectoriales.

## Principios de producto
- El producto es genérico; la experiencia de cada empresa es especializada.
- La IA interpreta la conversación. El backend valida permisos, conserva el estado y ejecuta acciones.
- Nunca se confirma una cita, aviso o registro si el sistema no ha confirmado la operación.
- Los datos de cada empresa deben permanecer aislados.
- Diseñar para llamadas breves, interrupciones, baja latencia y recuperación ante fallos.
- No integrar servicios de pago ni desplegar recursos facturables sin aprobación.

## Estado
Fase inicial: backend multiempresa con sesiones, permisos por rol y rutas privadas para perfiles, contactos, solicitudes e historial de llamadas. El receptor de webhooks de LiveKit verifica firmas y procesa eventos de sala de forma idempotente; el cierre de llamada genera un evento `call.completed` en la outbox dentro de la misma transacción. El endpoint privado de sesiones crea la vinculación empresa/sala, despacha explícitamente el agente configurado y emite un token de participante limitado a esa sala durante diez minutos. Existe una capa `AgentOperations` y dos vías de integración: un puente HMAC para workers propios y endpoints compatibles con las HTTP tools del LiveKit Agent Builder. El despacho añade el nombre aleatorio de sala a metadata de servidor; el Builder puede inyectarlo en un header no controlado por el modelo. El endpoint de solicitudes genera la idempotencia en el backend. Todavía falta configurar el secreto y las HTTP tools en LiveKit Agent Builder y probar una llamada extremo a extremo. El agente de voz de prueba vive en LiveKit Cloud, separado de esta API. Las sesiones solo aceptan `wss://` fuera de localhost; `ws://` queda limitado al desarrollo local.

## Catálogo de servicios

El backend ya permite definir servicios por empresa con duración y márgenes de preparación posteriores/anteriores. El catálogo está aislado por tenant; solo owner/admin puede modificarlo y los servicios se desactivan sin borrar su historial. Alex recibe los servicios activos en el contexto de llamada. La disponibilidad del Builder exige un servicio activo y calcula duración y márgenes desde el backend. Las reservas por servicio verifican la duración exacta, guardan una copia de la configuración y bloquean también los márgenes de preparación y cierre.

## Arquitectura prevista

Decisiones técnicas y límites de seguridad: [docs/architecture.md](docs/architecture.md).  
Rutas HTTP, permisos y ejemplos de la API: [docs/api.md](docs/api.md).  
Contrato de integración segura con LiveKit: [docs/livekit-integration.md](docs/livekit-integration.md).  
Automatizaciones y worker de outbox: [docs/automation.md](docs/automation.md).  
Contrato de agenda, disponibilidad, zonas horarias y concurrencia: [docs/scheduling.md](docs/scheduling.md).  
Herramientas de negocio seguras para Alex: [docs/agent-tools.md](docs/agent-tools.md).
- `app/`: API y lógica de negocio.
- Persistencia inicial local para desarrollo; migración a PostgreSQL antes de producción.
- LiveKit: transporte de voz y ejecución del agente.
- Panel web: configuración de empresas, solicitudes, llamadas y automatizaciones.
- Integraciones: calendario, correo, CRM y telefonía, siempre detrás de servicios del backend.

## Desarrollo local
Requiere Python 3.11 o superior.

```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

API: http://127.0.0.1:8000  
Documentación interactiva: http://127.0.0.1:8000/docs  
Liveness: http://127.0.0.1:8000/health  
Readiness + SQLite: http://127.0.0.1:8000/health/ready

La base local se crea en `data/client_one.sqlite3`. Puedes cambiar la ruta mediante la variable de entorno `DATABASE_PATH`.

Pruebas:

```bash
pytest -q
```

Worker opcional de automatizaciones (requiere `AUTOMATION_WEBHOOK_URL` y `AUTOMATION_WEBHOOK_SECRET`):

```bash
python -m app.automation_worker
```

En desarrollo local, ejecuta API y worker en terminales separadas con el mismo `DATABASE_PATH`.

La capa de autenticación tiene servicios internos de registro, inicio de sesión y revocación. Las primeras rutas privadas ya están disponibles para consultar la identidad y leer/editar el perfil de una empresa tras comprobar la membresía y el rol. Todavía no hay rutas públicas de registro/inicio de sesión: antes hacen falta verificación de correo, limitación de intentos, recuperación de cuenta y una estrategia segura de sesión para navegador.

## Antes de producción
No exponer el servicio tal cual a Internet. Faltan rutas públicas seguras de registro/inicio de sesión, verificación de correo, recuperación, rate limiting, cookies seguras/CSRF, migraciones PostgreSQL, gestión de secretos, auditoría, políticas RGPD/LOPDGDD y pruebas de seguridad independientes. Las rutas privadas actuales son una primera capa, no una certificación de seguridad.
