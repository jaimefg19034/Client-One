# Automatizaciones y transactional outbox

Client One registra eventos de negocio en `automation_events` dentro de la misma transacción que crea la solicitud o cierra la llamada. Así no se pierde un evento si el proceso se cae después de confirmar el cambio en la base de datos.

## Eventos actuales

| Evento | Cuándo se crea | Datos incluidos |
| --- | --- | --- |
| `service_request.created` | Se crea una solicitud, desde el panel/API o desde Alex | ID de solicitud, llamada (cuando existe), categoría, urgencia y origen |
| `service_request.status_changed` | Una solicitud cambia de estado desde el panel/API | ID de solicitud, estado anterior y nuevo estado |
| `call.completed` | Un webhook firmado `room_finished` cierra una llamada activa | ID de llamada, sala, resultado y origen |
| `call.failed` / `call.missed` / `call.completed` | El backend finaliza una llamada por fallo de despacho o por un cierre operativo | ID de llamada, resultado y origen |
| `appointment.created` | Se confirma una reserva | ID de reserva, servicio (ID y nombre), duración, márgenes de preparación/cierre e intervalo UTC |
| `appointment.cancelled` | Se cancela una reserva | ID de reserva |
| `appointment.rescheduled` | Se cambia el intervalo de una reserva | ID de reserva, servicio, duración/márgenes guardados e intervalo anterior/nuevo en UTC |

No se incluyen transcripciones, grabaciones, teléfonos ni correos en estos payloads.

## Ejecución local gratuita

El worker se ejecuta como proceso independiente y comparte la misma base de datos que la API. En desarrollo local:

```bash
# Terminal 1
uvicorn app.main:app --reload

# Terminal 2
python -m app.automation_worker
```

Antes de iniciar el worker, configura:
- `DATABASE_PATH`: la misma ruta SQLite usada por la API.
- `AUTOMATION_WEBHOOK_URL`: destino HTTPS del webhook. Para pruebas locales se permite HTTP en localhost.
- `AUTOMATION_WEBHOOK_SECRET`: secreto aleatorio de al menos 32 bytes.
- Opcional: `AUTOMATION_POLL_INTERVAL_SECONDS` (0.1–60; default 1) y `AUTOMATION_WEBHOOK_TIMEOUT_SECONDS` (0.1–30; default 5).

El worker reclama eventos con leases, firma cada JSON con HMAC-SHA256, envía el ID del evento para deduplicación y reintenta errores con backoff. Si un proceso muere repetidamente después de reclamar un evento, los leases abandonados también cuentan para el límite de intentos: al agotarlo, el evento pasa a `failed` con un motivo interno seguro, en vez de recuperarse indefinidamente. Los errores almacenados no contienen el mensaje original de la excepción, para evitar guardar accidentalmente URLs o credenciales.

## Integración opcional

El webhook es un adaptador genérico: puede conectarse a n8n, Make, un CRM propio o cualquier servicio HTTP que valide la firma. n8n no es necesario para crear solicitudes ni para mantener la outbox. El core de Client One es quien registra el estado y conserva los eventos.

El receptor debe validar `X-Client-One-Signature` como `sha256=<hex HMAC-SHA256 del cuerpo raw>` usando el secreto compartido. Debe deduplicar usando `X-Client-One-Event-Id` o el campo `id` del JSON, ya que las entregas pueden repetirse.

## Límites actuales

- SQLite es solo para desarrollo. Un worker en otra máquina no debe compartir una base SQLite mediante almacenamiento de red; antes de separar servicios en producción, migrar a PostgreSQL y migraciones versionadas.
- La entrega es al menos una vez, no exactamente una vez. Los consumidores deben ser idempotentes.
- No se envían correos, SMS, citas ni notificaciones al cliente todavía. El evento solo confirma que Client One guardó el cambio operativo.
- Si no hay webhook configurado, los eventos permanecen pendientes en la outbox; no se descartan.


## Supabase PostgreSQL outbox worker

The dashboard's v2 requests and appointments write events into `private.automation_events` in the same PostgreSQL transaction as the business change. The new worker is launched separately with:

```bash
python -m app.supabase_automation_worker
```

Required server-only settings:
- `SUPABASE_URL`
- `SUPABASE_SECRET_KEY` (`sb_secret_...`, backend only)
- `AUTOMATION_WEBHOOK_URL` (HTTPS)
- `AUTOMATION_WEBHOOK_SECRET` (minimum 32 bytes)

Optional controls: `SUPABASE_OUTBOX_LEASE_SECONDS`, `SUPABASE_OUTBOX_MAX_ATTEMPTS`, `SUPABASE_OUTBOX_RETRY_DELAY_SECONDS`, `AUTOMATION_WEBHOOK_TIMEOUT_SECONDS` and `AUTOMATION_POLL_INTERVAL_SECONDS`.

The secret API key is sent only in the `apikey` header; it is not a JWT and is never sent as a Bearer token. The worker claims one event at a time through service-role-only RPCs using `SKIP LOCKED`, a lease timestamp and an ownership check on completion/failure. Expired leases can be reclaimed; attempts are bounded; retries use exponential backoff capped at five minutes; event IDs are stable for downstream deduplication. Error records contain only a sanitized error class, never response bodies, credentials or URLs.

The worker also purges delivered/failed events older than 90 days on startup and once per day; pending and processing events are never purged. The worker is implemented and its HTTP/RPC behavior has unit tests, but it is intentionally not running: no secret key, webhook URL or webhook signing secret has been configured in a server environment. The SQLite worker remains for legacy v1 events. n8n is optional; any HTTPS webhook receiver that verifies the HMAC signature can consume the events.


## Consulta operativa desde el dashboard

La pantalla Automatizaciones → Actividad reciente consulta los últimos 50 eventos que devuelve la API para la empresa activa. La búsqueda y el filtro de estado se aplican sobre esos eventos cargados en el navegador; no amplían la ventana histórica del servidor.

- Busca por tipo de evento, identificador, estado o clase/mensaje de error sanitizado.
- Filtra por pendiente, procesando, entregado o fallido.
- El botón de actualización vuelve a solicitar el estado actual al backend.
- CSV exporta únicamente los resultados visibles tras aplicar los filtros, con UTF-8 BOM y separador punto y coma para facilitar su apertura en hojas de cálculo configuradas en español.
- Los valores se entrecomillan y se escapan las comillas. También se neutralizan marcadores de fórmula (`=`, `+`, `-`, `@`) aunque estén precedidos por espacios o caracteres de control, para reducir el riesgo de CSV formula injection al abrir el archivo en una hoja de cálculo.

El CSV es una exportación operativa de la ventana visible, no un archivo de auditoría completo ni un mecanismo de reintento. Los eventos fallidos no se reenvían desde la interfaz; cualquier política de replay debe permanecer en el worker y conservar idempotencia.
