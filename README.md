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
Fase inicial: base técnica y dominio del producto. El agente de voz de prueba vive actualmente en LiveKit Cloud, pero todavía no está conectado a este backend.

## Arquitectura prevista

Decisiones técnicas y límites de seguridad: [docs/architecture.md](docs/architecture.md).
- `backend/`: API y lógica de negocio.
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

La capa de autenticación ya tiene servicios internos de registro, inicio de sesión y revocación de sesiones, pero todavía no se publican rutas de autenticación: antes añadiremos verificación de correo, limitación de intentos y autorización por organización.

## Antes de producción
No exponer el servicio tal cual a Internet. Faltan autenticación, autorización por organización, migraciones, gestión de secretos, límites de uso, auditoría, políticas RGPD/LOPDGDD y pruebas de aislamiento multiempresa.
