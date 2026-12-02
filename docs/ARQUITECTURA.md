# Arquitectura de RanchaAlerta

RanchaAlerta convierte el pronóstico global GFS (27 km) en recomendaciones por chacra para la papa del Callejón de Huaylas. El núcleo es el modelo de downscaling de la competencia de Kaggle: el producto carga **exactamente los mismos pesos** (`models/`) y la prueba `app/test_consistencia.py` lo verifica (diferencia máxima < 1e-3).

## 1. Componentes

```mermaid
flowchart LR
    subgraph Externo
        OM[Open-Meteo<br/>GFS + lluvia]
        WA[WhatsApp<br/>Twilio / Cloud API]
    end
    subgraph Servidor
        W[worker<br/>tareas programadas]
        API[api · FastAPI]
        M[[app/modelo.py<br/>modelo de Kaggle]]
        R[[motor de riesgo<br/>rancha · ventana · helada]]
        DB[(PostgreSQL + PostGIS<br/>SQLite en local)]
        FS[(/data/runs/*.npz<br/>/data/photos)]
        WEB[web · Next.js]
        C[caddy · HTTPS]
    end
    U1((Agricultor)) -- mensajes --> WA
    WA -- webhook firmado --> C --> API
    U2((Técnico / institución)) -- navegador --> C --> WEB -- /api --> API
    W -- fetch_gfs --> OM
    W --> M --> FS
    W --> R --> DB
    API --> DB
    API --> FS
    API -- alertas --> WA
```

| Componente | Tecnología | Rol |
|---|---|---|
| `app/modelo.py` | PyTorch (CPU basta) | Carga `models/config.json` y los `state_dict`; `predecir(X, times, static)` → mapas (H, 70, 35, 4). Autocontenido. |
| `app/api/pipeline.py` | numpy | `fetch_gfs` (con caché y respaldo), `downscale`, `compute_risk`. Guarda cada corrida en un `.npz`. |
| `app/api/risk.py` + `app/config_rancha.py` | Python puro | Blight units de Fry et al. (1983), ventana de aplicación, heladas y explicación en lenguaje simple. |
| `app/api/bot.py` | — | Conversación por WhatsApp (registro, comandos), proveedores de mensajería, alertas y alerta vecinal. |
| `app/api/main.py` | FastAPI | API REST del panel, webhook de WhatsApp, mapas PNG, comparador. |
| `app/api/security.py` | scrypt, JWT, Fernet, HMAC | Autenticación, cifrado de datos personales, rate limiting, cabeceras, firma de Twilio. |
| `app/web/` | Next.js 14, TypeScript, Tailwind, MapLibre GL | Panel web para instituciones y técnicos (adaptado a celular). |

En local (prototipo) todo corre en dos procesos: `uvicorn` (API) y `next start` (panel), con SQLite. En producción, `docker compose` levanta `db`, `redis`, `api`, `worker`, `web` y `caddy` (ver [DESPLIEGUE.md](DESPLIEGUE.md)).

## 2. Flujo de datos del modelo

```mermaid
flowchart TD
    A[Open-Meteo GFS<br/>17×13 celdas, horario, 5 días] --> B[X: H×17×13×4<br/>RH, T, U, V · fila 0 = norte]
    B --> C[ventanas por miembro del ensamble<br/>t-2, t-1, t]
    C --> D[normalización con stats del entrenamiento<br/>models/stats_*.npz]
    D --> E[redes del ensamble<br/>pesos por variable]
    E --> F[Y_modelo: H×70×35×4<br/>fila 0 = sur, unidades físicas]
    B --> G[Y_base: GFS interpolado sin modelo]
    F --> H[suavizado de la hora 00 UTC<br/>artefacto de reinicio del WRF]
    H --> I[serie horaria por parcela<br/>píxel de 3 km más cercano]
    G --> I2[misma lógica con la base<br/>para el comparador]
    I --> J[riesgo de rancha · ventana · helada]
    J --> K[(riesgo_parcela)]
    K --> L[alertas WhatsApp]
    K --> M2[panel web]
```

## 3. Diagramas de secuencia

### 3.1 Registro de un agricultor por WhatsApp

```mermaid
sequenceDiagram
    autonumber
    actor A as Agricultor
    participant WA as WhatsApp (Twilio)
    participant API as api /webhook/whatsapp
    participant SEC as security
    participant BOT as bot
    participant DB as Base de datos
    A->>WA: "Hola"
    WA->>API: POST form (From, Body) + X-Twilio-Signature
    API->>SEC: verificar firma HMAC-SHA1 y rate limit
    SEC-->>API: ok
    API->>BOT: manejar_mensaje(tel, "Hola")
    BOT->>SEC: hash_telefono(tel) (HMAC-SHA256)
    BOT->>DB: buscar agricultor por hash → no existe
    BOT->>DB: crear agricultor (teléfono cifrado con Fernet)
    BOT-->>WA: bienvenida + elegir idioma
    A->>WA: "1" (Castellano)
    WA->>API: webhook
    API->>BOT: estado idioma → consentimiento
    BOT-->>WA: aviso de privacidad (Ley 29733) · ¿aceptas?
    A->>WA: "SI"
    BOT->>DB: guardar fecha de consentimiento
    BOT-->>WA: pedir ubicación o caserío
    A->>WA: 📍 ubicación (lat, lon)
    BOT->>BOT: dentro del dominio → píxel (fila 0 = sur), caserío más cercano
    BOT-->>WA: ¿qué variedad?
    A->>WA: "1" (Yungay)
    BOT->>DB: crear parcela (clase S, píxel, altitud del DEM)
    BOT->>DB: riesgo de la parcela con la última corrida
    BOT-->>WA: registro OK + alerta actual con ventana y porqué
```

### 3.2 Corrida programada y alerta diaria

```mermaid
sequenceDiagram
    autonumber
    participant B as worker (beat)
    participant P as pipeline
    participant OM as Open-Meteo
    participant MOD as app/modelo.py
    participant R as motor de riesgo
    participant DB as Base de datos
    participant BOT as bot
    participant WA as WhatsApp
    B->>P: fetch_gfs (cada 6 h)
    P->>OM: GFS 17×13, 120 h (caché 6 h)
    alt Open-Meteo falla
        P->>P: usar última caché y marcar la corrida
    end
    P->>OM: lluvia horaria en los píxeles con parcelas
    P->>MOD: predecir(X, times, static)
    MOD-->>P: Y_modelo (H, 70, 35, 4)
    P->>P: Y_base = GFS interpolado (comparador)
    P->>DB: corrida + npz (Y_modelo, Y_base, mapas de riesgo, lluvia)
    loop cada parcela
        P->>R: serie horaria del píxel (modelo y base)
        R-->>P: nivel, unidades, porqué, ventana, helada
        P->>DB: riesgo_parcela
    end
    B->>BOT: send_alerts (06:00 Lima)
    loop agricultores activos
        BOT->>DB: nivel actual vs. corrida anterior
        alt cambió el nivel
            BOT->>WA: alerta en su idioma
            BOT->>DB: registrar mensaje y costo
        end
    end
```

### 3.3 Reporte con foto, validación del técnico y alerta vecinal

```mermaid
sequenceDiagram
    autonumber
    actor A as Agricultor
    participant BOT as bot
    participant DB as Base de datos
    actor T as Técnico (panel)
    participant API as api
    participant V as alerta_vecinal
    actor N as Vecinos a sotavento
    A->>BOT: "2" (vi rancha)
    BOT-->>A: envía una foto de la hoja
    A->>BOT: 📷 foto
    BOT->>DB: reporte_campo (pendiente) + foto
    BOT-->>A: foto recibida + riesgo climático de su chacra
    T->>API: PATCH /api/reportes/{id} {confirmado}
    API->>DB: estado = confirmado, validado_por
    API->>V: alerta_vecinal(reporte)
    V->>V: viento medio del MODELO (36 h) en el píxel del reporte
    V->>DB: parcelas a ≤ 5 km en un sector de ±45° a sotavento
    V->>DB: subir a VIGILAR + alerta_vecinal
    V->>N: aviso por WhatsApp
    API-->>T: n chacras avisadas
```

### 3.4 Panel: inicio de sesión, mapa y comparador

```mermaid
sequenceDiagram
    autonumber
    actor U as Usuario institucional
    participant WEB as web (Next.js)
    participant API as api
    participant DB as Base de datos
    U->>WEB: correo y contraseña
    WEB->>API: POST /api/auth/login + X-RA-CSRF
    API->>DB: usuario, intentos fallidos, bloqueo
    API->>API: scrypt verify
    API-->>WEB: Set-Cookie ra_session (JWT, httpOnly, SameSite=Lax)
    U->>WEB: abrir panel
    WEB->>API: GET /api/kpis, /api/parcelas, /api/corridas/0/meta
    API->>DB: filtrar por institución del usuario (rol)
    API-->>WEB: JSON
    WEB->>API: GET /api/corridas/{id}/mapa.png?capa=riesgo
    API-->>WEB: PNG 70×35 (norte arriba) con esquinas para MapLibre
    U->>WEB: Comparador
    WEB->>API: GET /api/comparador + mapas fuente=base y fuente=modelo
    API-->>WEB: par de chacras cercanas con recomendaciones distintas
```

## 4. Decisiones de diseño

- **El modelo es el núcleo, no un adorno.** Toda variable que usa el motor de riesgo (RH, T y viento horarios en el píxel de la chacra) sale de `predecir()`. El comparador corre la misma lógica con el GFS sin modelo para mostrar la diferencia.
- **Una corrida = un `.npz`.** Los mapas horarios (H×70×35×4) no van a la base de datos; se guardan comprimidos y la base guarda resultados por parcela. Una corrida de 120 h pesa ~5 MB.
- **Mapas como imágenes.** La API rinde PNG de 70×35 (ampliados ×4) con paletas fijas; MapLibre los coloca con las esquinas exactas de la grilla. No hace falta un servidor de teselas.
- **Lluvia como complemento.** Viene de Open-Meteo y solo se usa para la ventana de aplicación y el mojado de hoja. Nunca se presenta como salida del modelo.
- **Artefacto del WRF a las 00 UTC.** El WRF de entrenamiento se reinicia a las 00 UTC y en ~20 % de los píxeles la T cae ~3 °C solo en esa hora. Para Kaggle se conserva (es el target). En el producto esa hora se interpola entre 23 y 01 UTC (`suavizar_reinicio_wrf`).
- **Umbral de humedad adaptado.** La tabla de Fry usa RH ≥ 90 % medida en el cultivo. La RH a 2 m de una grilla de 3 km es menor y el modelo suaviza los extremos, así que se usa 85 % más las horas con lluvia. Está en `config_rancha.py` y debe calibrarse con datos de campo.
