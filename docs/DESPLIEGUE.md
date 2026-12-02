# Plan de despliegue de RanchaAlerta

**Estado:** prototipo funcionando en local. Este documento describe cómo llevarlo a un servidor público para la demo y luego a un piloto real. **No está desplegado todavía.**

## 1. Objetivo y alcance

| Fase | Para qué | Usuarios | Cuándo |
|---|---|---|---|
| 0 · Local | Desarrollo y video | Equipo | Hoy |
| 1 · Demo pública | Jurado del hackathon, final del 12 dic | < 50 | Antes del 8 dic |
| 2 · Piloto | 1 asociación, ~100 agricultores, temporada de lluvias | ~100 + 3 técnicos | Ene–mar 2027 |
| 3 · Escala | Varias instituciones en Áncash | 1 000–5 000 | Con convenio IA-PUCP |

## 2. Arquitectura en producción

```mermaid
flowchart LR
    U[Navegador / WhatsApp] --> CF[Cloudflare<br/>DNS, WAF, anti-DDoS]
    CF --> CA[caddy :443<br/>HTTPS]
    subgraph VPS [VPS · docker compose]
        CA --> WEB[web · Next.js]
        CA --> API[api · FastAPI ×2 workers]
        WK[worker · corridas y alertas]
        API --> DB[(PostgreSQL 16 + PostGIS)]
        WK --> DB
        API --> RD[(Redis · rate limit)]
        API --> VOL[(volumen /data<br/>corridas y fotos)]
        WK --> VOL
    end
    WK --> OM[Open-Meteo]
    API <--> TW[Twilio WhatsApp]
    DB -. respaldo diario cifrado .-> S3[(Almacenamiento de objetos)]
```

Archivos listos en el repositorio: `docker-compose.yml`, `deploy/Dockerfile.api` (API y worker, PyTorch CPU), `deploy/Dockerfile.web`, `deploy/Caddyfile` y `.env.example`.

## 3. Infraestructura recomendada

| Recurso | Fase 1 (demo) | Fase 2 (piloto) | Costo aprox. |
|---|---|---|---|
| VPS | 2 vCPU, 4 GB RAM, 40 GB SSD (Hetzner CX22, DigitalOcean, Lightsail) | 4 vCPU, 8 GB | USD 5–25/mes |
| GPU | No hace falta: una corrida de 120 h tarda segundos en CPU | — | 0 |
| Dominio + Cloudflare | `.pe` o `.com` + plan gratis | igual | USD 10–40/año |
| WhatsApp | Twilio Sandbox (gratis) | WhatsApp Cloud API (Meta) con plantillas aprobadas | ~USD 0.01 por mensaje de plantilla; 100 agricultores × 3 alertas/semana ≈ USD 13/mes |
| Open-Meteo | Plan gratis (no comercial) | Plan pagado o GFS directo de NOAA (NOMADS) | 0 – USD 30/mes |
| Respaldos | — | Backblaze B2 / S3 | < USD 1/mes |

Alternativa sin servidor propio para la demo: **Railway / Render / Fly.io** con PostgreSQL administrado (los mismos Dockerfiles).

## 4. Pasos de despliegue (fase 1)

1. **Servidor:** crear el VPS con Ubuntu 24.04 LTS, usuario sin root con llave SSH, `ufw` permitiendo solo 22, 80 y 443 (80/443 solo desde los rangos de Cloudflare), `unattended-upgrades` y Docker.
2. **Dominio:** apuntar `ranchaalerta.<dominio>` a Cloudflare (proxy naranja). SSL en modo *Full (strict)*.
3. **Código y datos:** `git clone` del repositorio. Bajar `data/static.npz` de Kaggle: no se versiona por la licencia de la data. Los pesos ya están en `models/`.
4. **Secretos:** `cp .env.example .env` y completar `RA_ENV=production`, `RA_DOMINIO`, `RA_DB_PASSWORD`, `RA_JWT_SECRET`, `RA_FERNET_KEY` y `RA_PII_HMAC_KEY` (generarlos con `python scripts/setup_env.py` en local y copiarlos), `RA_ALLOWED_ORIGINS=https://ranchaalerta.<dominio>`, `RA_PUBLIC_BASE_URL` y las credenciales de Twilio. Permisos `chmod 600 .env`.
5. **Levantar:** `docker compose up -d --build`. Caddy obtiene el certificado solo.
6. **Base y usuarios:** las tablas se crean al iniciar la API. Crear el superadmin con un comando de administración. Pendiente: `scripts/crear_usuario.py`; en producción no se corre `seed.py`.
7. **Primera corrida:** el worker la hace al arrancar; verificar en el panel. Para la demo cargar también un episodio pasado (`POST /api/corridas {modo: "historico"}`).
8. **WhatsApp:** en Twilio, apuntar el webhook a `https://ranchaalerta.<dominio>/api/webhook/whatsapp` y probar la firma.
9. **Prueba de humo:** login, mapa, comparador, registro por WhatsApp de un número de prueba, `pytest` y `app/test_consistencia.py` dentro del contenedor.

## 5. Operación

- **Monitoreo:** Uptime Kuma o Better Stack sobre `/api/salud` (cada minuto) y alerta si la última corrida tiene más de 8 h. Logs JSON de Caddy y la API con rotación.
- **Respaldos:** `pg_dump` diario cifrado (age/GPG) a almacenamiento de objetos, retención 30 días, prueba de restauración mensual. El volumen `/data/runs` se puede regenerar; las fotos se respaldan.
- **Actualizaciones:** CI en GitHub Actions (pytest, test de consistencia, `npm run build`, `pip-audit`, `npm audit`) y despliegue con `docker compose pull && up -d`. Sin tiempo de caída perceptible.
- **Cambio de modelo:** si mejora el score de Kaggle, se reemplazan `models/` y se reenvía la submission. El producto toma los mismos pesos y el test de consistencia debe pasar antes de desplegar.
- **Escala (fase 3):** worker con Celery + Redis para alertas masivas, réplicas de la API detrás de Caddy, PostgreSQL administrado, fotos en S3/MinIO y CDN para los PNG de mapas.

## 6. Checklist antes de abrir al público

- [ ] `RA_ENV=production` (desactiva `/api/docs`, exige secretos, activa HSTS y cookie `Secure`).
- [ ] Credenciales de demo eliminadas; usuarios reales con contraseñas fuertes.
- [ ] Cloudflare activo, firewall solo con sus IPs y regla de rate limit en login.
- [ ] Webhook con firma verificada (`RA_MESSAGING_PROVIDER=twilio`).
- [ ] Respaldo automático probado.
- [ ] Aviso de privacidad publicado y consentimiento en el flujo de WhatsApp.
- [ ] Licencias en el README (data WRF académica, Open-Meteo no comercial, OSM).
- [ ] Teselas del mapa: servidor propio o proveedor con clave (las públicas de OSM no son para tráfico de producción).
