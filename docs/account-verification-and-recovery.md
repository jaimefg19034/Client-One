# Autenticación, verificación y recuperación

Última revisión: 20 de diciembre de 2026.

## Flujo actual de identidad (API v2 + Supabase Auth)

El flujo de identidad principal de Client One utiliza Supabase Auth y las rutas `/api/v2/auth/*` de FastAPI.

- **Registro:** `POST /api/v2/auth/signup`. Desactivado por defecto mediante `CLIENT_ONE_PUBLIC_SIGNUP_ENABLED=false`. Cuando se habilita, solicita confirmación de correo y no crea una organización antes de que el correo esté confirmado.
- **Inicio de sesión:** `POST /api/v2/auth/login`. Aplica límites de intentos por cuenta/IP y devuelve access token y refresh token de Supabase.
- **Renovación:** `POST /api/v2/auth/refresh`. Rota el refresh token; el frontend actualiza los tokens de la sesión.
- **Cierre de sesión:** `POST /api/v2/auth/logout`.
- **Sesión actual:** `GET /api/v2/me`, con las organizaciones y roles visibles para el usuario autenticado.
- **Recuperación:** `POST /api/v2/auth/recover`. La respuesta es genérica para evitar enumeración de cuentas. Supabase envía el enlace solo si la cuenta es elegible.
- **Completar recuperación:** `PUT /api/v2/auth/recovery/complete`. Valida el access token temporal recibido en el fragmento del enlace, actualiza la contraseña y cierra la sesión de recuperación.
- **Organización:** un usuario autenticado puede crear una organización. La creación del propietario, membership y perfil de empresa se realiza mediante el flujo transaccional del backend.
- **Cambio de contraseña:** disponible desde la configuración de cuenta; requiere la contraseña actual y rota la sesión.

El frontend consume estos endpoints desde la página `/auth/`. El enlace de recuperación se procesa en el navegador, el token se elimina de la barra de direcciones inmediatamente y la contraseña nueva se envía al backend por HTTPS.

## Estado de disponibilidad

La implementación de código no significa que el correo o el login estén operativos en un entorno público.

Antes de habilitar el registro hay que completar:

1. Configurar Supabase Auth Site URL con el dominio público definitivo.
2. Añadir a Redirect URLs la ruta exacta de autenticación de Client One y los orígenes locales de desarrollo estrictamente necesarios.
3. Configurar un proveedor SMTP verificado, remitente y dominio; el SMTP compartido de pruebas no debe utilizarse para producción.
4. Configurar expiración y plantillas de confirmación y recuperación.
5. Definir `CLIENT_ONE_APP_URL` con el origen HTTPS correcto para generar enlaces.
6. Activar `CLIENT_ONE_PUBLIC_SIGNUP_ENABLED=true` únicamente después de verificar entrega, enlaces, expiración y uso único.
7. Probar alta, confirmación, login, refresh con rotación, logout, recuperación, cambio de contraseña y revocación con cuentas reales.

No hay credenciales SMTP ni claves secretas de Supabase almacenadas en el repositorio. No activar ni publicar claves privadas en el frontend.

## Almacenamiento de sesión en navegador

La interfaz actual conserva access token y refresh token en `sessionStorage`, no en cookies HttpOnly. Esto limita la persistencia a la pestaña/sesión del navegador, pero no protege frente a XSS: un script ejecutado en el origen podría leer los tokens.

Antes de abrir el acceso a clientes externos, valorar migrar a cookies `HttpOnly; Secure; SameSite` gestionadas por el backend, con protección CSRF, rotación y revocación. Hasta entonces:

- Mantener dependencias actualizadas y evitar HTML no confiable.
- No insertar contenido de usuarios con `dangerouslySetInnerHTML`.
- No registrar tokens, cabeceras Authorization, enlaces completos de recuperación ni cuerpos sensibles.
- Mantener HTTPS en todo entorno no local.
- Usar CSP y cabeceras de seguridad coherentes con Next.js y el despliegue final.

## Límites operativos pendientes

- Los límites de frecuencia en memoria/proceso no son suficientes para varias réplicas. Antes de escalar, utilizar un limitador compartido y atómico (PostgreSQL/Redis o gateway) y conservar límites en el borde.
- SMTP y URLs de redirect deben probarse desde el dominio real.
- Falta una prueba automatizada E2E con identidades reales de dos organizaciones para verificar que tokens, memberships y RLS impiden cualquier acceso cruzado.
- No hay invitaciones de miembros por email; la administración actual opera sobre usuarios ya asociados a la organización.
- No debe habilitarse registro público hasta cerrar estos puntos y ejecutar el checklist de `docs/product-status.md`.

## Pruebas que deben mantenerse

- Email mal formado y contraseñas que no cumplen política.
- Usuario inexistente y contraseña incorrecta con respuestas que no permitan enumeración.
- Intentos repetidos y límites por cuenta e IP.
- Refresh token válido, expirado, reutilizado y rotado.
- Logout y revocación.
- Enlace de recuperación expirado, reutilizado, manipulado y de otro usuario.
- Usuario sin organización, con una organización y con varias organizaciones.
- Usuario que intenta leer o modificar otra organización cambiando IDs en URL/body.
- Caída temporal de Supabase y SMTP sin pérdida de credenciales ni filtración de información.

## Referencia de configuración

- `docs/supabase.md`: proyecto, esquema, migraciones y RLS.
- `docs/deployment.md`: variables, ejecución de API y worker, HTTPS y persistencia.
- `docs/roles-and-permissions.md`: roles y permisos.
- `docs/product-status.md`: criterios de salida a piloto y bloqueos de producción.

