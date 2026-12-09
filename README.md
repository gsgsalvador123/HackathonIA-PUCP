# RanchaAlerta

**Riesgo de rancha y heladas a 3 km para la papa del Callejón de Huaylas, por WhatsApp.**

Hackathon IA PUCP 2026 · Downscaling GFS → WRF (Cordillera Blanca).

En la Cordillera Blanca, a la misma hora, un valle y una chacra en la puna pueden tener 10 °C y horas de humedad muy distintas, pero el pronóstico global (GFS) ve una sola celda de 27 km. RanchaAlerta usa nuestro modelo de inteligencia artificial, entrenado con simulaciones WRF de la PUCP, para bajar ese pronóstico a **3 km** y decirle a cada agricultor:

- si el clima de **su chacra** favorece la **rancha** (tizón tardío) y si conviene aplicar,
- **cuándo** aplicar (ventana con viento, temperatura y sin lluvia),
- si viene una **helada**.

| Usuario | Canal | Qué obtiene |
|---|---|---|
| Agricultor | WhatsApp, en castellano o runasimi (plantillas por validar) | Alerta diaria solo cuando cambia su riesgo, pronóstico de 3 días de su chacra, reporte con foto |
| Técnico de campo | Panel web (también en celular) | Chacras priorizadas para visitar, validación de reportes, alerta a vecinos a sotavento |
| Institución (asociación, ONG, municipio) | Panel web | Mapa de riesgo a 3 km, indicadores, comparador "sin modelo vs. con modelo" |

> Índice de riesgo **agronómico**, no aviso meteorológico (los avisos oficiales son del Senamhi). Recomienda solo el **momento** de aplicar, nunca productos ni dosis.

**Video pitch:** https://youtu.be/EMwmojXVG_Y

**Equipo Los Prompteros:** Joseph Romero Huahuasonco, Gonzalo Salvador Guevara, Carlos Junior Villareal Bautista y Anthony Josue Erazo.

## El modelo

- **Ensamble de 60 CNN** con dos ramas: GFS grueso (17×13, horas t−2…t+1) y relieve fino (DEM, pendiente, orientación, TPI, climatología y base física a 3 km). Combina redes ligeras, DilNet (convoluciones dilatadas a resolución completa) y U-Net residuales, con pesos por variable. Un postproceso corrige el sesgo de julio por variable. El camino completo, lo que funcionó y lo que no está en [docs/MODELO.md](docs/MODELO.md).
- **Validación** fuera de tiempo (16–30 jun, un día de separación) con la métrica oficial. Detalle de cada experimento en [experiments.md](experiments.md).
- **Pesos** en `models/`: son los mismos que la submission final de Kaggle. `app/test_consistencia.py` verifica que el producto da las mismas predicciones (diferencia < 1e-3).
- Código de entrenamiento: `src/` (harness de experimentos) y `train/submission_notebook.ipynb` (reproducible de punta a punta).

## Probarlo en local (Windows, Linux o Mac)

Requisitos: Python 3.11+ y Node 20+. La demo **no necesita internet**: trae un episodio lluvioso real (28 ene – 6 feb 2026).

```bash
# 1. Entorno y dependencias
python -m venv .venv
.venv\Scripts\activate            # Linux/Mac: source .venv/bin/activate
pip install -r requirements.txt
cd app/web && npm ci && npm run build && cd ../..

# 2. Data de Kaggle (solo static.npz para el producto; train/test para entrenar)
kaggle competitions download -c hackathon-ia-pucp-2026 -p data && unzip data/hackathon-ia-pucp-2026.zip -d data

# 3. Secretos, demo y servidores
python scripts/setup_env.py       # crea .env con claves aleatorias
python scripts/seed.py            # BD de demo + corrida del modelo; imprime los usuarios del panel
uvicorn api.main:app --app-dir app --port 8000
cd app/web && npx next start -p 3000      # en otra terminal
```

Abre http://localhost:3000: la portada (`/inicio`) muestra el relieve 3D con la salida de la última corrida y da acceso al panel. Los usuarios de la demo quedan en `app/data_runtime/CREDENCIALES_DEMO.txt`. En Windows, `powershell -ExecutionPolicy Bypass -File iniciar.ps1` hace los pasos 3 y abre el navegador.

**Qué probar:**
1. **Panel:** resumen del día, mapa de riesgo a 3 km con curvas de nivel reales, capas de temperatura, humedad y viento por hora, y chacras por prioridad. La vista **Relieve 3D** muestra la misma salida del modelo sobre el DEM, con partículas que siguen el viento U, V del modelo y las chacras como postes de color.
2. **Chacras:** filtros y búsqueda, CSV de chacras y bitácora de aplicaciones, alta de una chacra haciendo clic en el mapa. En la ficha: porqué, unidades por día, ventana para aplicar, curvas con y sin modelo, registro de aplicaciones y edición.
3. **Productores:** registro con consentimiento, pausar o reactivar alertas.
4. **Heladas:** temperatura mínima por noche a 3 km, desde qué altitud hiela y chacras de la más fría a la menos fría.
5. **Reportes de campo:** mapa de reportes y alertas vecinales, validación de fotos y visitas sugeridas.
6. **Comparador** y **Historial:** el aporte del modelo frente al pronóstico global, por corrida.
7. **WhatsApp:** simulador del registro y los comandos (el real se configura con [docs/WHATSAPP_META.md](docs/WHATSAPP_META.md)).

**Pronóstico real de hoy:** con internet, un admin puede crear una corrida con el GFS actual (`POST /api/corridas {"modo":"actual"}`) o con fechas pasadas (`"historico"`).

**Pruebas:** `python -m pytest app/tests -q` (39 pruebas) y `python app/test_consistencia.py`.

## Estructura

```text
├── app/
│   ├── modelo.py            ← carga models/ y predice (mismo modelo que Kaggle)
│   ├── gfs_forecast.py      ← GFS actual de Open-Meteo (oficial del hackathon)
│   ├── config_rancha.py     ← tablas y umbrales del riesgo, con fuentes
│   ├── api/                 ← FastAPI: pipeline, motor de riesgo, bot, seguridad
│   ├── web/                 ← panel Next.js + Tailwind + MapLibre
│   ├── demo/gfs_demo.npz    ← episodio guardado para la demo sin internet
│   └── tests/
├── models/                  ← pesos (state_dict) + stats + config del ensamble
├── src/                     ← harness de experimentos del modelo
├── train/                   ← notebooks (starter y submission reproducible)
├── docs/                    ← arquitectura, datos, seguridad, despliegue
├── deploy/ + docker-compose.yml
└── experiments.md           ← bitácora de experimentos y scores
```

## Documentación

- [Arquitectura y diagramas de secuencia](docs/ARQUITECTURA.md)
- [Datos, modelo de datos y datos personales](docs/DATOS.md)
- [Seguridad](docs/SEGURIDAD.md)
- [Plan de despliegue](docs/DESPLIEGUE.md)
- [Guion de la demo](docs/GUION_DEMO.md)
- [WhatsApp real con Meta](docs/WHATSAPP_META.md)
- [Reporte del producto](REPORTE_PRODUCTO.md)

## Licencias y uso de datos

- **Código de este repositorio:** licencia MIT ([LICENSE](LICENSE)), © 2026 Los Prompteros.
- **Data WRF de la competencia** (IA-PUCP, AIRE-ANDINO): solo uso académico y no comercial. No se incluye en el repositorio.
- **Open-Meteo** (GFS y lluvia): plan gratis solo para uso no comercial (CC-BY 4.0).
- **Mapa base:** Esri World Dark Gray y World Hillshade (© Esri, datos © OpenStreetMap).
- **Audios en runasimi** (`facebook/mms-tts-qwh`, previsto): CC-BY-NC 4.0.
- Para un uso comercial real hacen falta un convenio con IA-PUCP, un plan pagado de Open-Meteo (o GFS directo de NOAA) y audios grabados por hablantes nativos.

Cita de la data: Carhuancho, C., Villanueva, E., Yarlequé, C., Principe, R. E., & Castromonte, M. (2025). *Generating high-resolution climate data in the Andes using artificial intelligence: A lightweight alternative to the WRF model.* Artificial Intelligence in Geosciences, 6, 100143. https://doi.org/10.1016/j.aiig.2025.100143
