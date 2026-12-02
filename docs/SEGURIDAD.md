# Seguridad de RanchaAlerta

Prototipo con controles de producción desde el inicio. Lo marcado **(prod)** se activa al desplegar (HTTPS, Postgres, Cloudflare); el resto ya está implementado y probado (`app/tests/test_producto.py`).

## 1. Qué protegemos y de quién

| Activo | Amenaza principal | Control |
|---|---|---|
| Teléfonos y ubicación de agricultores | Fuga de la base de datos | Cifrado en reposo (Fernet) + HMAC para búsquedas + mínimo acceso por institución |
| Cuentas del panel | Fuerza bruta, robo de sesión | scrypt, bloqueo tras 5 fallos, rate limit de login, cookie httpOnly |
| Webhook de WhatsApp | Mensajes falsos que suplantan agricultores | Firma `X-Twilio-Signature` (HMAC-SHA1) obligatoria |
| Disponibilidad (demo y temporada de lluvias) | DDoS, abuso de la API | Rate limit por IP, límite de cuerpo, Caddy y Cloudflare **(prod)** |
| Pesos del modelo y data WRF | Uso comercial no autorizado | Licencias documentadas; data WRF fuera del repositorio |
| Secretos (JWT, Fernet, Twilio) | Exposición en el código | Solo en `.env` (no versionado); en producción son obligatorios o la API no arranca |

## 2. Controles implementados

**Autenticación y sesiones** (`app/api/security.py`, `app/api/main.py`)
- Contraseñas con **scrypt** (N = 2¹⁴, r = 8, p = 1, sal de 16 bytes) y comparación en tiempo constante.
- **JWT HS256** de 60 min en cookie `httpOnly`, `SameSite=Lax` y `Secure` en producción. El JavaScript del navegador nunca ve el token (mitiga robo por XSS).
- **Bloqueo de cuenta** 15 min tras 5 intentos fallidos. Los mensajes de error no revelan si el correo existe.
- **Roles** `superadmin`, `admin` y `tecnico`; cada consulta filtra por la institución del token.

**Protección de la API**
- **Rate limiting** por IP y grupo: login 5/min, webhook 60/min, resto 240/min. Responde 429 con `Retry-After`. En memoria en el prototipo; Redis **(prod)** para varias réplicas.
- **Anti-CSRF:** toda petición que cambia estado exige la cabecera `X-RA-CSRF`, que un formulario de otro sitio no puede enviar. Se suma a `SameSite=Lax`.
- **CORS** restringido a los orígenes de `RA_ALLOWED_ORIGINS`. El panel usa el mismo origen (proxy de Next), así que CORS no se abre.
- **Validación de entradas** con Pydantic: longitudes, rangos de lat/lon y patrones de fecha. Rango histórico máximo de 7 días, para que nadie agote la cuota de Open-Meteo.
- **Límite de cuerpo** de 6 MB en la API y en Caddy **(prod)**.
- **Cabeceras:** `Content-Security-Policy` (API: `default-src 'none'`; panel: solo `self` y los servidores de teselas), `X-Frame-Options: DENY`, `X-Content-Type-Options`, `Referrer-Policy`, `Permissions-Policy`, `Cross-Origin-Opener-Policy`, y `HSTS` con preload **(prod)**.
- La documentación interactiva (`/api/docs`) solo existe en desarrollo.
- SQLAlchemy con parámetros enlazados (sin SQL armado a mano) y React escapa todo el texto, también los mensajes de WhatsApp.

**Datos personales**
- Teléfono **cifrado con Fernet** (AES-128-CBC + HMAC-SHA256) y localizado por **HMAC-SHA256** con otra clave. Un volcado de la base no expone números.
- Consentimiento explícito, baja con borrado (`BAJA`) y auditoría (ver [DATOS.md](DATOS.md)).

**Webhook**
- Con `RA_MESSAGING_PROVIDER=twilio`, se rechaza todo mensaje sin firma válida (prueba `test_firma_twilio`).
- En producción el webhook no existe si no hay proveedor configurado.

## 3. Anti-DDoS y resiliencia (capas)

1. **Cloudflare (plan gratis) delante del dominio (prod):** absorbe ataques volumétricos L3/L4/L7, con WAF administrado, *Bot Fight Mode* y regla de rate limit en `/api/auth/login`. El servidor solo acepta tráfico desde los rangos IP de Cloudflare (firewall del VPS).
2. **Caddy:** HTTPS automático, compresión, límite de cuerpo, logs JSON.
3. **API:** rate limit por IP y bloqueo de cuentas.
4. **Diseño barato de servir:** los mapas son PNG pequeños (~8 KB) cacheables y las corridas pesadas las hace el worker, nunca una petición del usuario. Una petición no puede disparar el modelo; solo un admin crea corridas.
5. **Degradación controlada:** si Open-Meteo falla se usa la última caché y el panel lo indica. La demo funciona sin internet (`app/demo/gfs_demo.npz`).

## 4. Pendiente antes de producción

- Rotar todas las credenciales de demo y crear usuarios reales con contraseñas de ≥ 10 caracteres.
- Rate limit compartido en Redis y alertas de seguridad (fallos de login, 429) en el monitoreo.
- Escaneo de dependencias en CI (`pip-audit`, `npm audit`) y Dependabot.
- Copias de seguridad cifradas de PostgreSQL (diarias, retención 30 días) y prueba de restauración.
- Registro del banco de datos personales ante la ANPD y contrato de encargo con el proveedor de WhatsApp.
- Pentest básico (OWASP ZAP) del panel y del webhook.
