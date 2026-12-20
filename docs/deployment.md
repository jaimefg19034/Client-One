# Client One API — ejecución y despliegue

## Estado

El backend puede construirse como imagen Docker y ejecutarse detrás de un proxy HTTPS. Este repositorio **no despliega automáticamente la API**: GitHub Pages publica únicamente la web estática. No se ha conectado ningún proveedor de hosting ni se ha creado un servicio de pago.

La imagen incluye FastAPI, el cliente de Supabase y los endpoints LiveKit. Se ejecuta como usuario no privilegiado, mantiene los datos SQLite legacy en un volumen separado y expone un healthcheck de disponibilidad. La imagen no contiene archivos `.env`, credenciales ni el entorno de desarrollo Node.js.

## Requisitos para producción

- Un host o plataforma que admita contenedores Docker.
- HTTPS terminado en un proxy/reverse proxy gestionado (no exponer Uvicorn directamente a Internet).
- Almacenamiento persistente para `/var/lib/client-one`, porque algunas rutas legacy siguen usando SQLite además de Supabase.
- Secret manager del proveedor para las claves privadas.
- Una instancia separada del worker de outbox cuando se activen las automatizaciones.
- Backups cifrados y probados del volumen SQLite y una política de backup/recuperación de Supabase.

**No desplegar esta imagen en una plataforma con filesystem efímero sin migrar antes todas las rutas legacy y verificar la persistencia.** Un reinicio o redeploy podría perder sesiones/operaciones locales. Un plan gratuito que duerme o elimina el disco no es adecuado para una API de recepción telefónica fiable. El servicio web y el worker necesitan disponibilidad y persistencia acordes al uso real.

## Variables del servicio API

Configurar en el gestor de secretos del host, no en el repositorio:

- `SUPABASE_URL`: URL HTTPS del proyecto Client One.
- `SUPABASE_PUBLISHABLE_KEY`: clave pública publishable (no es secreta, pero se mantiene en backend).
- `SUPABASE_SECRET_KEY`: clave `sb_secret_...` solo para operaciones internas LiveKit y RPC de servidor.
- `CLIENT_ONE_APP_URL`: origen HTTPS de la aplicación.
- `CLIENT_ONE_CORS_ORIGINS`: lista separada por comas de orígenes exactos del frontend, sin rutas.
- `CLIENT_ONE_PUBLIC_SIGNUP_ENABLED=false`: mantener el alta pública cerrada hasta terminar y verificar correo, redirects y protección antiabuso.
- `CLIENT_ONE_AGENT_BUILDER_SECRET`: secreto bearer aleatorio de al menos 32 bytes, solo si se va a configurar Builder.
- `LIVEKIT_URL`, `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET`, `LIVEKIT_AGENT_NAME`: solo cuando el agente esté desplegado y verificado.
- `CLIENT_ONE_LIVEKIT_DEPLOYMENT_VERIFIED` y `CLIENT_ONE_LIVEKIT_BUILDER_CONFIG_VERIFIED`: mantener en false hasta completar las verificaciones reales descritas en `docs/livekit-integration.md`.

No copiar la clave `SUPABASE_SECRET_KEY`, los secretos LiveKit ni el secreto Builder a variables `NEXT_PUBLIC_*`, metadatos de sala, prompts, argumentos de herramientas, logs o imágenes Docker.

## Construcción y ejecución local

1. Instalar Docker Engine y el plugin Docker Compose.
2. Crear el archivo local de entorno a partir del ejemplo:

   ```bash
   cp .env.example .env
   ```

3. Completar en `.env` al menos `SUPABASE_URL` y `SUPABASE_PUBLISHABLE_KEY`. Para probar únicamente rutas locales, se puede dejar Supabase sin configurar; la API usará el adaptador SQLite local.
4. Construir y arrancar:

   ```bash
   docker compose build api
   docker compose up -d api
   ```

5. Consultar `http://127.0.0.1:8000/health` y `http://127.0.0.1:8000/health/ready`. La segunda ruta comprueba también Supabase si está configurado.
6. Consultar logs sin imprimir variables de entorno:

   ```bash
   docker compose logs --tail=100 api
   ```

7. Parar sin borrar datos:

   ```bash
   docker compose down
   ```

El volumen Docker `client-one-data` conserva la base SQLite al recrear el contenedor. No ejecutar `docker compose down -v` salvo que se quiera borrar explícitamente ese volumen y todos sus datos locales.

## Worker de automatizaciones Supabase

El worker es un proceso independiente y solo debe arrancarse cuando exista un destino webhook real, HTTPS y controlado por la empresa. Requiere `SUPABASE_SECRET_KEY`, `AUTOMATION_WEBHOOK_URL` y `AUTOMATION_WEBHOOK_SECRET` (mínimo 32 bytes). No activar el perfil si estas variables no están configuradas.

Cuando esté preparado:

```bash
docker compose --profile workers up -d supabase-outbox-worker
docker compose logs --tail=100 supabase-outbox-worker
```

El worker no es necesario para arrancar la API ni para probar la landing. Sin un destino webhook, los eventos permanecen en la outbox y no se debe comunicar al cliente que se ha enviado una notificación externa.

## Healthchecks y operaciones

- `GET /health`: liveness del proceso; no comprueba bases de datos.
- `GET /health/ready`: readiness; comprueba el almacenamiento local y Supabase cuando está configurado.
- El healthcheck Docker utiliza readiness y marca el contenedor no saludable si la base de datos configurada no responde.
- La imagen se ejecuta con un usuario sin privilegios y no incorpora herramientas de compilación ni dependencias de test.
- Uvicorn se ejecuta con un único proceso por contenedor por defecto. Escalar réplicas solo después de comprobar el estado compartido, rate limits, almacenamiento legacy, locks y consistencia de las operaciones.
- El proxy HTTPS debe limitar el tamaño de las peticiones, aplicar límites de conexión y reenviar solo los headers de proxy desde IPs de confianza. No confiar en `X-Forwarded-For` de clientes directos.
- Antes de producción: configurar logging centralizado con redacción, backups y restauración probada, alertas de errores/latencia, límites de peticiones y política de retención.

## Límites conocidos antes de producción

- Algunas rutas legacy v1 siguen usando SQLite; por eso el volumen persistente es obligatorio mientras existan.
- El frontend de GitHub Pages no aloja ni ejecuta FastAPI.
- La API aún no está desplegada públicamente; no hay URL de backend para configurar en la landing.
- LiveKit Builder, sus herramientas HTTP, webhooks y agente telefónico no están conectados a una API pública.
- El envío de correos y el worker de automatización no están habilitados.
- La autenticación y RLS necesitan una última prueba de recorrido completo en un entorno de staging antes de abrir el registro público.
