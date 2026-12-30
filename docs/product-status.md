# Estado de producto y criterios de salida

Última revisión: 30 de diciembre de 2026.

Este documento separa lo que existe en el repositorio de lo que ya está operativo para un cliente real. Un endpoint implementado no equivale a un servicio desplegado, y una configuración documentada no equivale a una integración verificada.

## Modelo comercial decidido

Client One tendrá exactamente dos planes propuestos: **Mensajes (149 €/mes, solo WhatsApp)** y **Omnicanal (299 €/mes, WhatsApp + teléfono)**. No se ofrecerá un tercer plan. Mensajes es el nivel de entrada centrado en WhatsApp; Omnicanal añade recepción telefónica al mismo backend, identidad de contacto, historial, solicitudes, agenda y automatizaciones. Ambos precios siguen siendo hipótesis y no hay checkout activo.

## Resumen ejecutivo

Client One tiene una base de producto sustancial: frontend Next.js, dashboard operativo, API FastAPI, autenticación Supabase v2, modelo multiempresa con RLS, gestión de equipo, operaciones, agenda, automatizaciones y adaptadores LiveKit.

**Todavía no es un servicio listo para vender o recibir llamadas reales.** La API no está desplegada públicamente, el agente no está conectado a las herramientas HTTP de producción, no existe número telefónico y falta completar pruebas E2E con identidades reales.

## Matriz de capacidades

### Disponible en el código

- Landing pública y navegación hacia acceso/registro.
- Acceso, registro, refresh de tokens, selección/creación de organización y recuperación de contraseña en el cliente y API v2.
- Gestión de perfil y datos de empresa.
- Aislamiento por organización en las consultas v2 mediante JWT del usuario y políticas RLS.
- RLS activado también en las seis tablas operativas del esquema privado; anon/authenticated no tienen acceso directo y `service_role` conserva los permisos internos necesarios.
- Gestión de miembros y roles con protección de propietarios y de la propia membresía.
- Contactos, llamadas, solicitudes de servicio y estados operativos.
- Detalle de llamada con línea temporal de herramientas, solicitudes y citas asociadas; solo campos operativos permitidos, sin exponer el contexto interno ni los resultados JSON privados del agente.
- Anonimización de teléfono y correo de contactos desde la interfaz, reservada a propietarios y administradores; conserva las referencias operativas.
- Catálogo de servicios, recursos, elegibilidad y disponibilidad.
- Creación, cancelación y reprogramación de citas desde la agenda semanal, con validación de disponibilidad y asignación de recursos en servidor.
- Eventos de automatización con outbox, firma HMAC, idempotencia y reintentos.
- Sesiones LiveKit, dispatch explícito, validación de webhooks y herramientas de Agent Builder.
- Contrato de arquitectura y requisitos de seguridad documentados para el canal WhatsApp Business y la continuidad omnicanal.
- Endpoint HTTP GET/POST del webhook de Meta, validación de challenge y firma HMAC, parser acotado y persistencia atómica vía RPC de service role implementados y cubiertos por tests. La migración PostgreSQL `20261229154226_whatsapp_conversation_storage` ya está aplicada y verificada: tablas, RLS y RPCs existen. Sin secretos de servidor, vínculo de número y alta Meta, el webhook sigue fallando de forma cerrada con 503.
- Contenedor Docker y healthchecks para ejecutar la API.

### Requiere configuración externa antes de ser utilizable

- API desplegada detrás de HTTPS, con almacenamiento persistente.
- Variables privadas en un gestor de secretos: Supabase, CORS, URL pública, SMTP y secretos LiveKit.
- Supabase Auth con URLs de redirect y proveedor de correo configurados.
- Limitación de intentos compartida entre instancias: migraciones `shared_auth_rate_limit` y `auth_rate_limit_health` aplicadas y registradas en Supabase; he verificado la sonda de readiness y el límite atómico (dos intentos permitidos, tercero bloqueado) con transacción revertida. Falta configurar `SUPABASE_SECRET_KEY` en el backend y activar `CLIENT_ONE_SHARED_AUTH_RATE_LIMIT=true`; hasta entonces sigue activo el límite local.
- Pruebas reales de alta, confirmación de correo, login, refresh, recuperación y cierre de sesión.
- Pruebas RLS con dos cuentas de usuario y dos organizaciones independientes.
- Agent Builder configurado con las herramientas HTTP, cabeceras compartidas y webhook de fin de llamada.
- Agente desplegado y prueba de una sesión real, incluyendo cierre de sala y persistencia de eventos.
- Telefonía/SIP y número entrante, si se quiere responder llamadas telefónicas.

### Aún no disponible como producto comercial

- Persistencia local de desarrollo, API de lectura autenticada y endpoint webhook firmado de WhatsApp implementados. La migración PostgreSQL y las RPC atómicas ya están aplicadas y verificadas; faltan secretos de servidor, onboarding Meta, número verificado y pruebas reales, por lo que la ingesta de producción responde 503 y el canal no está conectado.
- Agente WhatsApp Business operativo: no existe aún onboarding Meta, número verificado, secretos configurados ni envío de respuestas, orquestación conversacional completa, evaluación de consentimiento conectada al envío, media segura ni pruebas E2E. El ledger append-only de consentimiento está aplicado y sus permisos/RLS verificados. Existe una cola saliente transaccional con RPC de política, endpoint autenticado de alta y lectura de estados, y ciclo SQL de leases/claim/complete/fail. El dashboard incluye una vista de WhatsApp con bandeja e historial. Se ha añadido un adaptador de transporte Meta aislado que recibe credenciales explícitas por tenant, valida tenant y phone-number binding, no sigue redirecciones y sanitiza errores. También existe un vault de credenciales con cifrado AES-256-GCM en aplicación, AAD ligada a tenant/número/versión, fingerprint HMAC, rotación por versión y borrado. La tabla privada y sus RPCs service-role-only ya están aplicados en Supabase; RLS está activo, no hay grants de lectura a anon/authenticated y la tabla está vacía. El worker separado ya está implementado con activación explícita, claim/complete/fail por lease y tratamiento conservador de resultados ambiguos. También existen endpoints autenticados de provisionamiento y revocación de credenciales, restringidos a owner/admin, con rate limit y payload SecretStr; la escritura se cifra en el backend y nunca devuelve el token. Aún no se ha habilitado ni desplegado: no hay clave de cifrado, token Meta ni número verificado configurados, y el vault no se ha conectado a un flujo de onboarding. No se envían mensajes. El webhook está implementado pero responde 503 mientras falte la persistencia PostgreSQL o la configuración. No debe mostrarse como conectado.
- Checkout, pagos, suscripciones, facturas y portal de cliente.
- Invitaciones de equipo por email.
- Reproducción de grabaciones y transcripciones completas en la interfaz.
- Gestión individual de turnos, vacaciones, desplazamientos y capacidad horaria de técnicos; la agenda ya permite crear, cancelar y reprogramar citas, pero aún no modela toda la disponibilidad operativa del equipo.
- Panel de consumo, cuotas, alertas de uso y límites comerciales por plan.
- Monitorización operativa con alertas, trazas y métricas de calidad de llamadas.
- Garantías de disponibilidad o SLA.

## Bloqueos prioritarios

1. **Runtime de producción:** desplegar API y worker de forma segura, con persistencia, HTTPS, logs redactados, backups y monitorización.
2. **Identidad:** terminar configuración Supabase Auth/SMTP y probar todos los flujos con cuentas reales. Mantener el alta pública cerrada hasta superar estas pruebas.
3. **Aislamiento:** validar que un usuario de una empresa no puede leer ni modificar datos de otra, incluyendo endpoints, RPC, relaciones, cachés y miembros.
4. **Recepcionista:** configurar las herramientas de Builder y el webhook con secretos compartidos; verificar que cada llamada obtiene exclusivamente el contexto del tenant correcto.
5. **Calidad de conversación:** probar interrupciones, silencio, ruido, acentos, teléfonos dictados, nombres, horarios, solicitudes ambiguas, fuera de horario, urgencias y transferencia a humano.
6. **Telefonía:** integrar SIP/número entrante solo después de validar la experiencia web y conocer el coste recurrente.
7. **Operación comercial:** añadir cuotas, medición de minutos, límites por plan, pagos, cancelación y facturación antes de cobrar a clientes.

## Reglas de seguridad y honestidad de producto

- No activar registro público mientras SMTP, confirmación y recuperación no estén verificados.
- No exponer claves secretas en el navegador, repositorio, metadata de LiveKit, prompts ni logs.
- No usar una clave de servicio para solicitudes normales de usuarios; las rutas multiempresa deben conservar el JWT del usuario para que RLS autorice cada operación.
- No confiar en el tenant enviado por el modelo o por el navegador. El tenant debe derivarse de la sesión/sala validada y de su vinculación de servidor.
- No crear ni confirmar citas sin disponibilidad consultada y confirmación explícita del usuario final.
- No anunciar una notificación enviada hasta que el worker confirme la entrega.
- No afirmar que una llamada se ha registrado o que una acción se ha completado si la API no devuelve confirmación.
- No desplegar agentes, comprar números, activar servicios facturables o habilitar pagos sin aprobación explícita.
- No aceptar ni enviar mensajes de WhatsApp hasta verificar la firma de Meta, el vínculo de número y tenant, la idempotencia, el consentimiento y las reglas de ventana/plantillas.
- Mantener la demo claramente separada de datos reales.

## Definición de «listo para piloto»

Un piloto controlado solo puede comenzar cuando se cumplan todos estos puntos:

- API HTTPS desplegada y healthcheck de readiness correcto.
- Persistencia y backups verificados; procedimiento de restauración probado.
- Auth y correo verificados en producción/staging.
- Pruebas RLS multiusuario superadas.
- Agent Builder conectado con contexto por tenant y herramientas autenticadas.
- Una llamada de prueba completa crea el evento correcto y el resumen final sin duplicados.
- Las acciones de cita y solicitud requieren consentimiento/confirmación y son idempotentes.
- Logs y telemetría no almacenan tokens, secretos ni contenido personal innecesario.
- Límites de uso y procedimiento de parada/rollback documentados.

El piloto debe ser de alcance limitado, con supervisión humana y sin prometer disponibilidad telefónica permanente.

## Criterio de lanzamiento comercial

No cobrar hasta tener medición fiable de consumo, límites por plan, checkout, cancelación, facturación, política de privacidad/retención, soporte y pruebas de carga/recuperación. Los precios que aparecen en la landing son hipótesis comerciales, no contratos ni funcionalidades de facturación activas.
