# Client One — modelo de costes y fijación de precios

> Estado: marco de cálculo interno. Los precios que aparecen en la landing son hipótesis de lanzamiento, no tarifas validadas ni una oferta contractual.

## Principio

No cerrar precios ni prometer minutos incluidos hasta medir el coste real de servir a cada empresa. Separar siempre:
1. cuota de software;
2. consumo variable de voz y telefonía;
3. configuración o servicios extraordinarios.

La cuota debe sostener el producto incluso con un uso bajo; el consumo variable no debe convertir una cuenta intensiva en una cuenta deficitaria. La base comercial propuesta es Mensajes (WhatsApp) y Omnicanal (WhatsApp + voz).

## Costes que deben medirse

### Costes variables por conversación/minuto
- WhatsApp Business: cargos de Meta según categoría, país, tipo de mensaje y reglas vigentes; revisar la tarifa oficial antes de cada contrato.
- Mensajería de plantillas, mensajes iniciados por empresa, medios y almacenamiento, cuando proceda.
- Telefonía: numeración, recepción/emisión, SIP y minutos según país/destino.
- Transporte y salas de voz: sesiones, participantes y tiempo conectado.
- STT: minutos de audio procesados, idioma y modalidad.
- TTS: caracteres/audio generado, voz y modalidad.
- Modelo conversacional: tokens de entrada/salida, contexto, herramientas y reintentos.
- Transferencias, grabaciones, transcripción y almacenamiento, si se habilitan.
- Integraciones externas que cobren por operación o volumen.

### Costes por cliente/mes
- Infraestructura API, base de datos, colas, almacenamiento, logs y monitorización.
- Aislamiento, copias de seguridad y retención.
- Mensajería, correo y proveedores de autenticación.
- Soporte, onboarding y tiempo de configuración.
- Comisiones de pago, contracargos y facturación.
- Coste de incidencias y margen de seguridad ante picos de consumo.

### Costes fijos del negocio
- Dominio, herramientas operativas y servicios mínimos.
- Desarrollo y mantenimiento.
- Seguridad, privacidad, cumplimiento y asesoría.
- Atención comercial y soporte general.

## Fórmulas

Para cada plan y segmento de cliente:

`coste_variable_cliente = minutos_telefonia × coste_minuto_telefonia + minutos_STT × coste_minuto_STT + minutos_TTS × coste_minuto_TTS + tokens_entrada × coste_token_entrada + tokens_salida × coste_token_salida + otros_consumos`

`coste_total_cliente = coste_variable_cliente + infraestructura_asignada + soporte_asignado + pagos + reserva_de_riesgo`

`precio_suelo = coste_total_cliente / (1 - margen_bruto_objetivo)`

El precio publicado debe cubrir el percentil de uso que se decida incluir, no únicamente el usuario medio. Modelar al menos un cliente ligero, medio, intensivo y un escenario de pico. Definir límites de uso, alertas y precio de exceso antes de vender.

## Reglas comerciales

- No anunciar llamadas o minutos ilimitados.
- No incluir minutos hasta tener mediciones de extremo a extremo.
- Mantener consumo de telefonía/voz separado o empaquetado con límites transparentes.
- Comunicar el precio final con IVA, impuestos y cualquier cargo adicional claramente desglosados.
- No vender un plan si el escenario de uso razonable deja margen bruto negativo.
- Revisar precios cuando cambien los modelos, proveedores, tarifas o patrones de uso.
- Los costes de onboarding extraordinario deben presupuestarse aparte o limitarse explícitamente.

## Datos necesarios antes de fijar tarifas definitivas

| Dato | Fuente que debe aportar el valor |
| --- | --- |
| Coste real de telefonía/SIP por minuto y número | Proveedor de telefonía elegido |
| Coste LiveKit por sesión/participante/tiempo | Plan y medición real de LiveKit |
| Coste STT por minuto | Proveedor y modalidad configurada |
| Coste TTS por minuto/caracteres | Proveedor y voz elegida |
| Coste LLM por tokens y herramientas | Modelo, precios y telemetría |
| Duración y volumen de llamadas por cliente | Piloto con datos reales |
| Infraestructura fija y por cliente | Despliegue elegido y métricas |
| Tiempo de soporte/onboarding | Registro operativo del piloto |
| Comisiones y fiscalidad | Proveedor de pagos y asesoría |

## Decisión actual

Mantener dos referencias provisionales: **Mensajes (WhatsApp) a 149 €/mes** y **Omnicanal (WhatsApp + teléfono) a 299 €/mes**. No hay un tercer plan. No activar checkout, contratos, mensajes/minutos incluidos ni promesas de capacidad basadas en esas cifras. La tarifa final se calculará cuando estén elegidos los proveedores y exista telemetría real de Meta, voz, modelos e infraestructura.
