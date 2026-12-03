# WhatsApp real con Meta (WhatsApp Cloud API)

El código ya está listo (`app/api/whatsapp_meta.py`, webhook `/api/webhook/meta`). Solo hace falta crear la app en Meta, poner las claves en `.env` y exponer la API con HTTPS.

> **Empieza por el paso 6 (plantillas):** Meta las revisa antes de usarlas (minutos a 1–2 días) y sin ellas no salen las alertas automáticas.

## 1. Crear la app en Meta (15 min)

1. Entra a https://developers.facebook.com con tu cuenta de Facebook → **Mis apps → Crear app**.
2. Tipo/caso de uso: **Empresa (Business)** → conéctala a un portafolio comercial (Meta Business). Si no tienes uno, el asistente lo crea.
3. En la app, agrega el producto **WhatsApp** → **Configuración de la API (API Setup)**.
4. Ahí verás:
   - un **número de prueba** de Meta (gratis, sirve para la demo);
   - el **Phone number ID** → va a `META_WA_PHONE_NUMBER_ID`;
   - un **token temporal** (dura 24 h) → sirve para probar hoy; abajo cómo sacar uno permanente.
5. En **"Para" / destinatarios** agrega los celulares que van a probar (hasta 5) y confírmalos con el código que llega por WhatsApp. Con el número de prueba solo se puede escribir a esos números.

## 2. Token permanente y secreto de la app

- **Token permanente:** business.facebook.com → **Configuración del negocio → Usuarios → Usuarios del sistema** → crear uno (rol administrador) → **Generar token** para tu app con los permisos `whatsapp_business_messaging` y `whatsapp_business_management` → copia a `META_WA_TOKEN`. En el mismo lugar asigna la app y la cuenta de WhatsApp al usuario del sistema.
- **App secret:** en developers.facebook.com → tu app → **Configuración → Básica → Clave secreta de la app** → `META_APP_SECRET`. Sirve para verificar que cada mensaje del webhook viene de Meta (firma `X-Hub-Signature-256`).
- **Verify token:** inventa una cadena larga (por ejemplo, `python -c "import secrets;print(secrets.token_urlsafe(24))"`) → `META_WA_VERIFY_TOKEN`.

## 3. `.env`

```ini
RA_MESSAGING_PROVIDER=meta
META_WA_TOKEN=EAAG...            # nunca lo subas a git
META_WA_PHONE_NUMBER_ID=123456789012345
META_WA_VERIFY_TOKEN=una-cadena-larga-que-inventaste
META_APP_SECRET=abcdef0123...
META_TEMPLATE_LANG=es
META_TEMPLATE_ALERTA=alerta_rancha
META_TEMPLATE_VECINAL=alerta_vecinal
```

Reinicia la API después de editar `.env`.

## 4. URL pública con HTTPS para el webhook

Meta necesita llegar a tu API por HTTPS. Para la demo desde tu laptop, usa un túnel:

```powershell
winget install Cloudflare.cloudflared
cloudflared tunnel --url http://localhost:8000
```

Te da una URL como `https://algo-al-azar.trycloudflare.com`. Cambia cada vez que lo reinicias; en producción será tu dominio (ver [DESPLIEGUE.md](DESPLIEGUE.md)). Pon también `RA_PUBLIC_BASE_URL` con esa URL.

## 5. Configurar el webhook en Meta

1. App → WhatsApp → **Configuración (Configuration)** → **Webhook → Editar**.
2. **URL de devolución de llamada:** `https://algo-al-azar.trycloudflare.com/api/webhook/meta`
3. **Token de verificación:** el mismo `META_WA_VERIFY_TOKEN`. Al guardar, Meta llama a la URL y la API responde el `hub.challenge` (si falla: revisa que la API esté corriendo, el túnel activo y el token idéntico).
4. En **Campos del webhook**, suscríbete a **`messages`**.

Prueba: desde uno de los celulares autorizados, escribe **Hola** al número de prueba. Debe llegar la bienvenida de RanchaAlerta. En el panel (Simulador o Mensajes) verás la conversación.

## 6. Plantillas (para alertas fuera de la ventana de 24 h)

Regla de WhatsApp: el negocio puede responder con texto libre **solo dentro de 24 h** desde el último mensaje del usuario. Las alertas diarias y vecinales llegan sin que el agricultor haya escrito, así que necesitan **plantillas aprobadas**. El código ya decide solo: dentro de la ventana manda texto; fuera, la plantilla.

En **WhatsApp Manager → Plantillas de mensajes → Crear plantilla**, categoría **Utilidad (Utility)**, idioma **Español (es)**:

**`alerta_rancha`** (4 variables):
```text
RanchaAlerta · {{1}}
Riesgo de rancha en tu chacra: {{2}}.
{{3}}
Mejor momento para aplicar: {{4}}.
Índice de riesgo agronómico, no es un aviso meteorológico (avisos oficiales: Senamhi). Siga la etiqueta del producto y a su técnico. Responde AYUDA para ver opciones.
```
Ejemplos para la revisión: `03/02` · `ALTO, conviene aplicar` · `16 h seguidas de humedad muy alta entre 11 y 15 °C desde el domingo 01/02.` · `viernes 06/02 de 10:00 a 13:00`

**`alerta_vecinal`** (1 variable):
```text
RanchaAlerta: se confirmó rancha a {{1}} km de tu chacra y el viento de los próximos días sopla hacia tu zona. Tu riesgo sube a VIGILAR. Revisa tus plantas y consulta a tu técnico.
```
Ejemplo: `3.2`

Para runasimi: crea las mismas plantillas con idioma **Quechua** solo cuando un hablante nativo valide el texto.

## 7. Qué hace el código

| Evento | Comportamiento |
|---|---|
| `GET /api/webhook/meta` | Verificación: responde `hub.challenge` si el token coincide |
| `POST /api/webhook/meta` | Verifica `X-Hub-Signature-256` con `META_APP_SECRET` (si no, 403); procesa texto, ubicación, foto y respuestas de botones; ignora estados (entregado/leído) y eventos repetidos |
| Foto del agricultor | Se descarga con el token (máx. 5 MB) a `/data/photos` y queda como reporte pendiente para el técnico |
| Respuesta del bot | Texto libre (está dentro de las 24 h porque el agricultor acaba de escribir) |
| Alerta diaria / vecinal | Plantilla `alerta_rancha` / `alerta_vecinal` si pasaron más de 24 h; texto libre si no |
| Otro mensaje fuera de la ventana | No se envía; queda registrado como "no enviado" |

## 8. Pasar a producción

- Registra un **número propio** (no puede estar usando la app de WhatsApp normal), verifica el negocio en Meta y pide aprobación del **nombre visible** ("RanchaAlerta").
- Costo: Meta cobra por mensaje de plantilla de utilidad (en Perú, del orden de centavos de dólar). 100 agricultores × 3 alertas/semana ≈ 1 300 plantillas/mes. Las respuestas dentro de la ventana de 24 h no se cobran como plantilla.
- El token permanente va solo en el `.env` del servidor (o un gestor de secretos), nunca en el repositorio.
