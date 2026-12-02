# Datos de RanchaAlerta

## 1. Fuentes

| Dato | Fuente | Uso | Licencia / condición |
|---|---|---|---|
| Pronóstico GFS 0.25° (RH, T, viento) | NOAA vía Open-Meteo (`app/gfs_forecast.py`) | Entrada del modelo | Open-Meteo gratis: solo no comercial, CC-BY 4.0. Uso comercial: plan pagado o GFS directo de NOAA |
| Lluvia horaria | Open-Meteo (modelo GFS) | Ventana de aplicación y mojado de hoja | Igual que arriba |
| Mapas a 3 km (RH, T, U, V) | **Modelo propio** entrenado con la data de Kaggle | Núcleo de todas las recomendaciones | Data WRF (IA-PUCP, AIRE-ANDINO): solo académica y no comercial |
| Relieve (DEM) | `static.npz` de la competencia (SRTM, NASA) | Altitud de cada chacra | Dominio público (SRTM) |
| Caseríos | Lista de demo con coordenadas aproximadas (`app/api/catalogos.py`) | Registro por número de caserío | Reemplazar por el Directorio Nacional de Centros Poblados del INEI (Censos 2017) |
| Tabla de blight units | Fry et al. (1983), Phytopathology 73:1054-1059; UC IPM | Riesgo de rancha | Cita académica |
| Mapa base | OpenStreetMap + sombreado Esri World Hillshade | Panel | ODbL (OSM) con atribución; teselas públicas solo para el prototipo |

## 2. Modelo de datos

```mermaid
erDiagram
    INSTITUCION ||--o{ USUARIO_PANEL : tiene
    INSTITUCION ||--o{ AGRICULTOR : agrupa
    AGRICULTOR ||--o{ PARCELA : tiene
    CASERIO ||--o{ PARCELA : "más cercano"
    PARCELA ||--o{ RIESGO_PARCELA : "una por corrida"
    CORRIDA ||--o{ RIESGO_PARCELA : produce
    PARCELA ||--o{ APLICACION : registra
    AGRICULTOR ||--o{ REPORTE_CAMPO : envía
    REPORTE_CAMPO ||--o{ ALERTA_VECINAL : dispara
    PARCELA ||--o{ ALERTA_VECINAL : recibe
    AGRICULTOR ||--o{ MENSAJE : "entrada y salida"
    USUARIO_PANEL ||--o{ REPORTE_CAMPO : valida

    INSTITUCION { int id PK; string nombre; string tipo }
    USUARIO_PANEL { int id PK; string email UK; string rol; string password_hash "scrypt"; int fallos_login; datetime bloqueado_hasta }
    AGRICULTOR { int id PK; text telefono_cifrado "Fernet"; string telefono_hash UK "HMAC-SHA256"; string idioma "es|qu"; datetime consentimiento; string estado_bot; bool activo }
    CASERIO { int id PK; string nombre; string distrito; string provincia; float lat; float lon; float altitud; bool verificado }
    PARCELA { int id PK; float lat; float lon; int pixel_i "fila, 0 = sur"; int pixel_j; float altitud; string variedad; string clase "S|MS|MR" }
    CORRIDA { int id PK; string fuente "actual|historico|demo|cache"; string gfs_desde; string gfs_hasta; string referencia; string ruta_npz }
    RIESGO_PARCELA { int id PK; string nivel; float acumulado; json resultado "modelo 3 km"; json resultado_base "GFS sin modelo" }
    APLICACION { int id PK; datetime fecha; string fuente "whatsapp|tecnico" }
    REPORTE_CAMPO { int id PK; string tipo; string foto; string estado "pendiente|confirmado|descartado" }
    ALERTA_VECINAL { int id PK; float distancia_km; float rumbo_viento }
    MENSAJE { int id PK; string direccion "in|out"; string plantilla; text texto; float costo_usd }
    PLANTILLA { int id PK; string clave; string idioma; text texto; bool validado }
    AUDITORIA { int id PK; int usuario_id; string accion; json detalle; string ip }
```

En producción (PostgreSQL + PostGIS) `lat`/`lon` se materializan como `geometry(Point, 4326)` con índice GiST, y `pixel` como tabla de 2 450 polígonos de 3 km. Las búsquedas de vecinos de la alerta vecinal pasan a `ST_DWithin`.

### Archivo de corrida (`/data/runs/<run_id>.npz`)

| Clave | Forma | Contenido |
|---|---|---|
| `times` | (H,) | `YYYYMMDDHH` UTC |
| `Y` | (H, 70, 35, 4) float32 | Modelo 3 km: RH %, T K, U, V m/s; fila 0 = sur |
| `Yb` | (H, 70, 35, 4) float32 | GFS interpolado sin modelo (comparador) |
| `bu`, `bu_base` | (70, 35) | Unidades de riesgo acumuladas en las próximas 72 h (clase S) |
| `lluvia`, `lluvia_pix` | (P, H), (P, 2) | Lluvia horaria en los píxeles con parcelas |

## 3. Datos personales (Ley 29733 y DS 016-2024-JUS)

- **Qué se guarda:** teléfono, nombre (opcional), idioma, ubicación de la chacra, variedad, fecha del consentimiento, mensajes, fotos y aplicaciones reportadas.
- **Consentimiento explícito** en el registro, con la finalidad (alertas y su institución) antes de pedir la ubicación.
- **Teléfono cifrado** con Fernet (AES-128-CBC + HMAC-SHA256). La búsqueda usa un HMAC-SHA256 con clave separada, así que la base no expone números aunque se filtre. En el panel solo se ven los 4 últimos dígitos.
- **Baja (`BAJA`):** desactiva al agricultor, borra nombre y consentimiento y redondea la ubicación a ~1 km.
- **Mínimo acceso:** cada institución ve solo a sus productores (filtro por rol en la API).
- **Auditoría** de inicios de sesión, corridas, validaciones y envíos.
- Pendiente para producción: registro del banco de datos ante la ANPD, política de retención (p. ej. mensajes 12 meses) y encargo de tratamiento con el proveedor de WhatsApp.

## 4. Datos de demostración

- `app/demo/gfs_demo.npz`: GFS real del 28 ene al 6 feb de 2026 (Open-Meteo, archivo histórico), elegido automáticamente como la ventana de 10 días con más unidades de riesgo en las parcelas de la demo, más su lluvia. Permite correr la demo sin internet.
- 10 agricultores **ficticios** (teléfonos de prueba `+51 900 000 1xx`) en caseríos reales.
- Usuarios del panel con contraseñas aleatorias en `app/data_runtime/CREDENCIALES_DEMO.txt` (no versionado).
