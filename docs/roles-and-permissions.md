# Roles y permisos de Client One

Esta matriz describe los permisos del espacio de trabajo en la API v2 de Supabase. La interfaz oculta o desactiva acciones que el rol no puede ejecutar, pero **la API y las políticas RLS son siempre la autoridad**: no se considera seguridad suficiente ocultar un botón.

## Matriz funcional

| Área | Propietario | Administrador | Operador | Solo lectura |
| --- | --- | --- | --- | --- |
| Consultar panel, llamadas, solicitudes, contactos y agenda | Sí | Sí | Sí | Sí |
| Crear y actualizar solicitudes | Sí | Sí | Sí | No |
| Crear contactos y actualizar datos operativos permitidos | Sí | Sí | Sí | No |
| Crear, reprogramar y cancelar citas | Sí | Sí | Sí | No |
| Consultar catálogo de servicios | Sí | Sí | Sí | Sí |
| Crear, editar, activar y desactivar servicios | Sí | Sí | No | No |
| Configurar identidad, horario e instrucciones del recepcionista | Sí | Sí | No | No |
| Editar el perfil y datos públicos de la empresa | Sí | Sí | No | No |
| Cambiar la contraseña de la propia cuenta | Sí | Sí | Sí | Sí |
| Administrar técnicos y otros recursos | Sí | Sí | No | No |
| Asignar recursos elegibles a servicios | Sí | Sí | No | No |
| Crear o retirar cierres de calendario | Sí | Sí | No | No |
| Consultar historial de automatizaciones | Sí | Sí | Sí | Sí |
| Iniciar una sesión de prueba del agente | Sí | Sí | Sí | No |
| Anonimizar un contacto | Sí | Sí | No | No |

Los permisos de propietario y administrador son equivalentes en las áreas funcionales enumeradas aquí, salvo las restricciones adicionales sobre propietarios y la propia membresía. El panel «Equipo» permite consultar miembros, buscar por identificador/rol, cambiar roles y retirar miembros con confirmación; los cambios de rol están protegidos por la API y RLS. Las invitaciones por email todavía no están disponibles. El bloque «Recursos operativos» administra capacidad (técnicos, salas, vehículos y equipos), no cuentas de acceso.

## Comportamiento de la interfaz

- Si una cuenta pertenece a varias organizaciones, el selector de empresa del menú lateral permite cambiar de espacio sin volver a iniciar sesión. Antes de cargar el nuevo espacio se vacían los datos de la organización anterior; la nueva vista solo se habilita cuando la API confirma el acceso.
- La vista de demostración solo se activa cuando no existe ningún token ni identificador de organización. Una configuración parcial o una API no disponible se muestra como sesión sin conexión y no habilita escrituras locales.

- Los controles de escritura de solicitudes, contactos y citas se muestran a propietario, administrador y operador.
- El catálogo, la configuración del recepcionista, los recursos y los cierres de calendario solo son editables por propietario y administrador.
- El usuario de solo lectura ve los datos, pero no botones de creación, edición, cancelación, cambio de estado ni lanzamiento de sesiones de voz.
- En la vista de demostración sin una sesión autenticada, los controles siguen habilitados para permitir explorar el producto. Los cambios de esa vista no son datos persistentes de una empresa.
- Si hay credenciales de una organización configuradas pero la API está conectando o temporalmente fuera de servicio, la interfaz bloquea las escrituras locales de demostración. No convierte un fallo de red en una falsa operación completada.

## Reglas de seguridad

1. El cliente nunca decide el rol. La API obtiene la identidad de Supabase Auth y la pertenencia a la organización.
2. Cada operación incluye el `tenant_id` de la ruta y la API comprueba que la identidad pertenece a esa organización.
3. Las consultas de usuario reenvían el JWT a PostgREST para que RLS aplique el aislamiento.
4. Las operaciones de escritura sensibles usan comprobaciones de rol en backend y, cuando corresponde, RPC transaccionales.
5. Una denegación del servidor debe seguir siendo segura aunque un cliente modificado vuelva a habilitar controles.

## Límites conocidos

- La gestión de invitaciones, altas, bajas y cambios de rol de usuarios todavía no tiene una interfaz completa.
- No existe todavía una prueba E2E de dos usuarios reales en dos organizaciones distintas. La matriz describe las reglas implementadas y las comprobaciones unitarias existentes, no sustituye esa validación antes de producción.
