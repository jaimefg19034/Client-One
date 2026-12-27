# Suscripción, cancelación y salida del servicio

## Principio de producto

Client One debe ser fácil de contratar y, con la misma claridad, fácil de abandonar. La cancelación no puede convertirse en una herramienta de retención forzada ni depender de una conversación con ventas o soporte.

Este documento define el comportamiento que deberá cumplir la facturación antes de aceptar suscripciones reales. No implica que exista ya una pasarela, un contrato activo o un mecanismo de cobro: el checkout y la facturación siguen sin estar implementados.

## Experiencia de cancelación obligatoria

1. La sección **Configuración → Suscripción y cancelación** mostrará el plan, el importe, la periodicidad, la próxima fecha de renovación, el método de pago y el estado de la suscripción.
2. El botón **Cancelar suscripción** estará visible en esa misma sección, con contraste y texto inequívocos. No se esconderá en submenús ni se sustituirá por un enlace de contacto.
3. El cliente podrá cancelar en línea en un flujo breve. Se permitirá una confirmación final para evitar errores, pero no encuestas obligatorias, llamadas, chats, negociaciones ni pasos repetitivos.
4. Antes de confirmar se explicarán, en lenguaje sencillo, la fecha efectiva, el último cobro, el acceso restante y el tratamiento de los datos.
5. Tras confirmar, el servidor registrará la solicitud de forma idempotente y devolverá una confirmación con identificador, fecha y estado. Se enviará un recibo por correo cuando el proveedor de correo esté configurado.
6. La renovación automática quedará desactivada. No se volverá a cobrar al cliente por ese plan.
7. El cliente conservará las funciones contratadas hasta el final del periodo ya pagado, salvo que solicite expresamente el cierre inmediato o exista una causa de seguridad/legal que requiera otra actuación.
8. La cuenta mostrará el estado **Cancelada — acceso hasta [fecha]** y permitirá consultar la confirmación. Si el proveedor admite reactivar antes de esa fecha, la acción será opcional y nunca revertirá la cancelación por sí sola.

## Reglas comerciales

- La oferta inicial se diseñará como suscripción mensual sin permanencia.
- La cancelación evitará futuras renovaciones; no se impondrán penalizaciones por abandonar un plan mensual.
- No se prometerán reembolsos automáticos o prorrateados sin definirlos contractualmente. Antes de pagar, se mostrarán las reglas de reembolso, impuestos, consumo variable y posibles costes de terceros.
- El precio, la periodicidad y cualquier cambio se comunicarán antes de confirmar el alta o la renovación correspondiente.
- No habrá casillas premarcadas para extras, ampliaciones o servicios de pago.
- Una tarjeta caducada o un fallo de cobro no se tratarán como autorización para cobrar importes distintos a los informados.
- La cancelación del plan y la eliminación de la cuenta serán acciones distintas, explicadas por separado.

## Datos, exportación y eliminación

Cancelar una suscripción no debe borrar datos empresariales de forma sorpresiva. Antes de la fecha de cierre se facilitará una vía de exportación de los datos operativos disponibles. La política de conservación y borrado deberá indicar qué datos se eliminan, cuáles se conservan por obligaciones legales o de seguridad, los plazos aplicables y cómo solicitar la eliminación. No se conservarán datos indefinidamente por conveniencia comercial.

## Requisitos técnicos para el futuro módulo de billing

- El backend, no el navegador, será la autoridad sobre el estado de la suscripción.
- Cada suscripción estará asociada a una organización y a un cliente del proveedor de pagos mediante identificadores no sensibles.
- Solo el propietario de la organización podrá contratar, cambiar de plan o cancelar; los permisos de administrador deberán definirse expresamente antes de habilitarlos.
- La API de cancelación será autenticada, tenant-scoped, idempotente y protegida contra CSRF si se usan cookies.
- Se utilizará el portal/API oficial del proveedor para cancelar al final del periodo, sin almacenar datos completos de tarjetas.
- Los webhooks se verificarán criptográficamente, se deduplicarán y se procesarán de forma idempotente. No se confiará en una redirección del navegador como prueba de pago o cancelación.
- Los estados deberán distinguir al menos: `trialing`, `active`, `past_due`, `cancel_at_period_end`, `canceled`, `incomplete` y `unpaid`, adaptados al proveedor elegido.
- Se guardarán timestamps de solicitud, confirmación y fin de acceso, así como el actor y el evento del proveedor, sin registrar secretos ni datos completos de pago.
- Los fallos del proveedor no podrán mostrar una cancelación como completada si el servidor no ha confirmado el cambio. La interfaz mostrará el estado real y una vía de reintento sencilla.
- El sistema evitará dobles cancelaciones, renovaciones después de una cancelación confirmada y carreras entre una renovación y una solicitud de baja.

## Estado actual

- No hay proveedor de pagos conectado.
- No hay checkout ni suscripciones activas.
- No se realizan cobros.
- La sección de configuración y la FAQ explican el compromiso de cancelación, pero no muestran un botón operativo porque todavía no existe una suscripción real que gestionar.
- La implementación del módulo de billing deberá hacerse cuando se elija y configure el proveedor, antes de abrir la contratación pública.

## Criterio de aceptación

La funcionalidad no se considerará terminada hasta que una persona pueda iniciar sesión, encontrar su plan, cancelar por sí misma en un flujo corto, recibir confirmación verificable, comprobar que no habrá otro cobro y seguir utilizando el servicio hasta la fecha indicada, sin intervención del equipo de Client One.


## Prueba gratuita prevista

La oferta de lanzamiento prevista es una prueba de **14 días**, sin tarjeta bancaria y sin renovación automática. El contador comenzará cuando el canal incluido en el plan elegido esté configurado y listo para probarse, no cuando se cree la cuenta. La prueba permitirá experimentar las funciones del plan elegido con límites razonables de consumo para controlar los costes externos de WhatsApp, IA y, en el plan Omnicanal, voz y telefonía.

Al terminar, no se realizará ningún cobro automático. El cliente decidirá expresamente si contrata. Si no continúa, el espacio pasará a un estado limitado y se conservará la configuración durante el plazo que se comunique antes del alta, con opción de exportación. La prueba no se considerará activa hasta que el onboarding, la medición de consumo, el estado de prueba y el cierre/continuidad estén implementados y probados.

## Criterios adicionales para el trial

- El estado de prueba y sus fechas se calcularán en servidor y se vincularán a la organización; no dependerán del reloj del navegador.
- No se reiniciará creando organizaciones repetidas para la misma empresa o usuario; se definirán límites antifraude proporcionados.
- El usuario verá fecha de inicio, fecha de finalización, consumo y límites restantes.
- Se enviarán avisos antes de finalizar, sin presión ni casillas preseleccionadas.
- La conversión a pago requerirá aceptación expresa del plan, precio, periodicidad, costes variables y condiciones.
- La cancelación o el fin de prueba no borrarán datos de forma inmediata ni generarán cargos.
