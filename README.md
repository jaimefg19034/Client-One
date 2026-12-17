# Client One

**Recepción inteligente y operaciones para empresas de servicios.**

Client One es un SaaS multisectorial: un núcleo común de recepción conversacional, gestión de solicitudes, agenda y automatizaciones, especializado mediante la configuración de cada empresa.

## Aplicación web

El frontend vive en \`src/\` y utiliza React 18, TypeScript y Vite. La interfaz incluye:
- Centro de mando con actividad, indicadores, llamadas y solicitudes.
- Llamadas, solicitudes, agenda, contactos y catálogo de servicios.
- Configuración del perfil de empresa y del contexto de recepción.
- Vistas informativas para equipo, recursos y automatizaciones.
- Conexión autenticada con la API mediante token de sesión y tenant.
- Modo demostración claramente identificado; permite probar altas y cambios en memoria, sin escribir datos ficticios en el backend. Los cambios de la demo desaparecen al recargar.
- Diseño responsive para escritorio, tablet y móvil.

### Desarrollo local

Requiere Node.js 20 o superior y Python 3.11+ para el backend.

\`\`\`bash
npm install
npm run dev
\`\`\`

Frontend: http://localhost:5173

Opcionalmente define \`VITE_API_URL\` en un archivo \`.env.local\` para indicar la URL del backend. Por defecto apunta a \`http://127.0.0.1:8000\`. La API debe permitir CORS desde el origen del frontend.

Compilación de producción:

\`\`\`bash
npm run build
npm run preview
\`\`\`

### Conectar con el backend

En el menú de espacio de trabajo selecciona **Conectar espacio de trabajo** e introduce:
- URL de la API.
- ID de organización (tenant).
- Token de sesión válido.

El token se mantiene en \`sessionStorage\`, no en el almacenamiento persistente. El backend todavía no expone registro/login público, por lo que la interfaz no inventa un sistema de autenticación ni genera credenciales. Para producción habrá que implementar signup/login seguro, cookies HttpOnly, CSRF, recuperación y verificación de correo.

## Vista previa temporal

La demo web puede publicarse temporalmente en GitHub Pages en `https://jaimefg19034.github.io/Client-One/`. Es una vista del frontend, no un entorno de producción: utiliza datos de ejemplo y no incluye un backend público. Las altas y cambios de demostración viven únicamente en memoria del navegador y se pierden al recargar. El despliegue se ejecuta automáticamente al actualizar `main` mediante `.github/workflows/deploy-pages.yml`.

## Backend

El backend FastAPI mantiene los datos multiempresa, permisos por rol, catálogo de servicios, solicitudes, contactos, llamadas, agenda y herramientas seguras para LiveKit. Consulta:
- \`docs/architecture.md\`
- \`docs/api.md\`
- \`docs/livekit-integration.md\`
- \`docs/agent-tools.md\`
- \`docs/automation.md\`
- \`docs/scheduling.md\`

## Límites actuales de la interfaz

- Las métricas gráficas y algunos indicadores del centro de mando son ilustrativos hasta disponer de endpoints agregados y métricas fiables.
- La agenda muestra las citas devueltas por API; la cuadrícula semanal es una navegación visual inicial, no una vista de calendario por horas.
- La vista de llamadas no reproduce audio ni muestra transcripciones; la API expone metadatos y resúmenes.
- Administración de miembros, horarios individuales, ausencias, roles detallados, canales telefónicos y edición avanzada de agentes aún requieren endpoints y pantallas adicionales.
- La pantalla de recepcionista edita el perfil de empresa; no modifica directamente el agente de LiveKit Cloud.
- El modo demostración usa datos ficticios y no representa información real.

## Principios de producto
- El producto es genérico; la experiencia de cada empresa es especializada.
- La IA interpreta la conversación. El backend valida permisos, conserva el estado y ejecuta acciones.
- Nunca se confirma una cita, aviso o registro si el sistema no ha confirmado la operación.
- Los datos de cada empresa deben permanecer aislados.
- No integrar servicios de pago ni desplegar recursos facturables sin aprobación.
