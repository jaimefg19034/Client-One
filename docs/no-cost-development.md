# Desarrollo de Client One sin gastos hasta la decisión de lanzamiento

## Regla de gasto

Hasta que el producto esté funcional y el propietario autorice expresamente el lanzamiento, no se debe:

- Desplegar workers o agentes en servicios facturables.
- Crear números telefónicos, troncales SIP o destinos de llamada.
- Activar planes de pago, créditos de inferencia, bases de datos gestionadas o almacenamiento de pago.
- Configurar servicios con renovación automática, pruebas gratuitas que se conviertan en suscripciones o límites de gasto desconocidos.
- Ejecutar pruebas de carga o llamadas de larga duración contra proveedores facturables.

Una prueba gratuita no equivale a coste cero garantizado. Antes de activar cualquier servicio se debe revisar el método de pago, el periodo de prueba, las cuotas, los límites y la política de facturación.

## Qué se puede construir ahora

1. Código y diseño: desarrollo local, GitHub y revisión de cambios.
2. Frontend estático: vista previa en GitHub Pages mientras el repositorio y las cuotas de GitHub lo permitan.
3. Backend local: FastAPI y SQLite para desarrollo en el equipo del desarrollador.
4. Pruebas automatizadas: tests unitarios con proveedores simulados, sin llamar a LiveKit ni a servicios externos.
5. Integraciones: contratos, adaptadores, validación de configuración y mocks locales.
6. Agente: prompt, herramientas, lógica de negocio, límites de seguridad y escenarios de prueba preparados sin desplegar el agente.
7. Telefonía: diseño del flujo y pruebas unitarias; no comprar números ni originar llamadas.

## Arquitectura por perfiles

- local: SQLite, servicios simulados y adaptadores externos desactivados por defecto.
- preview: frontend estático y backend local o temporal solo cuando exista una opción sin coste verificado; nunca debe contener secretos.
- production: PostgreSQL, HTTPS, gestión de secretos, backups, observabilidad, cuotas, alertas y proveedores de voz/telefonía elegidos conscientemente.

No se deben confundir los perfiles: GitHub Pages publica archivos estáticos y no ejecuta FastAPI ni mantiene procesos de agente.

## Condiciones para habilitar un proveedor

Cada integración externa debe tener activación explícita por variable de entorno, validación al inicio, modo mock/local sin credenciales, timeout, reintentos limitados, idempotencia, registro de consumo sin datos personales innecesarios, límites de duración/concurrencia/frecuencia y una guía de posibles cargos.

## Puerta de lanzamiento

No se cambia a producción hasta revisar flujos completos y aislamiento multiempresa; alta/login/verificación/recuperación seguros; integración de voz de extremo a extremo; llamadas interrumpidas y fallos de proveedor; consentimiento, privacidad, retención y borrado; cuotas y protección contra abuso; coste medido por minuto y cliente; precios con margen; backups/restauración/monitorización; y aprobación explícita de los servicios y gastos.

## Estado actual

Client One sigue en desarrollo. La web pública es estática. El backend se puede desarrollar y probar localmente. La configuración de Agent Builder, el despliegue público del backend, la activación del agente y la telefonía real siguen pendientes. No presentar una sesión de voz como disponible hasta verificar todo el recorrido con una llamada real autorizada.