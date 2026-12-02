# CLAUDE.md · Hackathon IA PUCP 2026 — Downscaling GFS → WRF (Cordillera Blanca)

> Contexto, reglas y plan de implementación para Claude Code. **Léelo completo antes de tocar código.**
> Idioma de trabajo con el usuario: **español**. Versión 2 (incorpora investigación de proyectos similares y buenas prácticas de competencias).

**Objetivo:** score **≥ 0.50** en el leaderboard **privado** de Kaggle. El starter da ~0.40 y el top público está en 0.515–0.534 (1 dic). Hay que llegar con un notebook reproducible y con ese mismo modelo integrado en el producto (`app/`).

**Fecha límite dura:** martes **8 de diciembre de 2026, 23:59 (Lima)**. Después no se acepta nada.

**Principio rector (en este orden):**
1. Una validación en la que se pueda confiar.
2. Optimizar exactamente la métrica oficial.
3. El modelo adecuado al tipo de dato (aquí, campos en grilla → CNN/U-Net).
4. Un ensamble al final.

---

## 1. El problema

- **GFS** (NOAA): pronóstico global, gratis, cada 6 h, celdas de ~27 km (0.25°). Da un solo valor por celda aunque dentro haya valle, puna y nevado, y su relieve es suavizado.
- **WRF**: modelo físico regional a 3 km que "ve" el relieve real. Es caro: horas de cómputo y especialistas. El target son simulaciones WRF v4.5 del proyecto AIRE-ANDINO (PUCP).
- **DEM**: elevación SRTM promediada a 3 km, de ~115 m (costa) a ~5 780 m. Es fijo y es la pista más fuerte.
- **Tarea:** `f(GFS 17×13×4 en t−2, t−1, t; DEM; hora) → WRF 70×35×4 en t`. Es un problema de *image-to-image* / superresolución ×9 con física: regresión densa sobre grilla.
- **Física útil:**
  - En esta data la temperatura baja **~4 °C/km** (ajústalo con datos, no uses 6.5).
  - De madrugada (~11 UTC) hay inversiones térmicas con aire frío estancado en los valles.
  - El viento se encajona en los valles, acelera en crestas y se frena a sotavento.
- **Dónde está el margen** (según los organizadores):
  - El viento (U, V) es donde más fallan los modelos simples.
  - Los cambios bruscos de altura generan los errores más grandes.
  - Los extremos (heladas, RH muy alta o muy baja) son raros pero importantes.

## 2. Datos (Kaggle: `hackathon-ia-pucp-2026`)

| Archivo | Contenido |
|---|---|
| `train.npz` | `X` (2935, 17, 13, 4) GFS · `Y` (2935, 70, 35, 4) WRF · `times` — 18 feb a 30 jun 2024 |
| `test.npz` | `X` (792, 17, 13, 4) · `times` — 2 jul a 4 ago 2024 (sin `Y`) |
| `static.npz` | `dem` (70, 35) m · `wrf_lats` (70,) · `wrf_lons` (35,) · `gfs_lats` (17,) · `gfs_lons` (13,) · `vars` |
| `sample_submission.csv` | Plantilla con todos los ids en orden. Está llena con la climatología: score **0** (la pestaña *Data* dice 1.0 por error) |

**Convenciones (fuente frecuente de bugs):**
- Último eje, siempre en este orden: `RH` (%), `T` (K), `U` (m/s, + hacia el este), `V` (m/s, + hacia el norte).
- GFS (`X`): **fila 0 = norte**. WRF (`Y`), DEM y CSV: **fila 0 = sur**. Columna 0 = oeste en todas.
- Coordenadas:
  - GFS: lat −7.25 a −11.25, lon −79.00 a −76.00 (~1° de margen: costa y Amazonía).
  - WRF: lat −10.26 a −8.40, lon −78.03 a −77.10.
  - El dominio WRF ocupa solo ~8×4 celdas GFS; el resto es contexto.
- `times` = `'YYYYMMDDHH'` en **UTC** (Perú = UTC − 5). La T mínima cae ~11 UTC y la máxima ~19 UTC.
- **Hay huecos en `times`:** 21–25 mar, 24–27 abr, 31 may, 22 jun, 1 jul, 31 jul y horas sueltas. `windows()` del starter repite la hora más cercana si falta t−1 o t−2; reutilízala.
- Rangos de `Y` (p1–p99): RH 17–100, T 272–296 K, U −8.5 a 6.8, V −7.5 a 6.1.
- **CSV de envío:** `id,RH,T,U,V` con `id = YYYYMMDDHH_fila_col` (fila 00–69, 00 = sur; columna 00–34). Unidades físicas, una fila por píxel de cada hora evaluada: 646 800 filas. Pesa ~30 MB y se puede subir en .zip.

## 3. Métrica oficial

```
score = 1 − ( RMSE_RH/25.360 + RMSE_T/2.0652 + RMSE_U/2.6776 + RMSE_V/2.0876 ) / 4
```

- RMSE por variable sobre todos los píxeles y horas evaluadas. Los denominadores son el RMSE de la climatología horaria en el test.
- Se evalúan solo las horas **00, 03, …, 21 UTC** del test (264 h × 2 450 px). `test.npz` trae todas las horas para usarlas como contexto.
- Público ≈ 30 % de los días del test; privado ≈ 70 % (es el que cuenta).
- **Cuánto vale cada mejora:** −1 % de RMSE de RH ≈ +0.010 · −0.1 K de T ≈ +0.012 · −0.1 m/s de U ≈ +0.009 · −0.1 m/s de V ≈ +0.012.
- **Implicación clave:** la métrica es RMSE, cuyo óptimo es la **media condicional**. Un modelo determinista entrenado con MSE es lo correcto. Los campos "suaves" no se castigan; GAN y difusión generan detalle realista, pero **empeoran el RMSE**.
- **Rúbrica del evento:** modelo = 35 × score_privado ÷ mejor_score. De 0.40 a 0.50 son ~7 puntos; de 0.50 a 0.53 son 1–2. Los otros 65 puntos son producto, reproducibilidad y video. **No sacrifiques el producto persiguiendo el primer puesto.**

Implementación local (en `src/metric.py`):

```python
D = np.array([25.360, 2.0652, 2.6776, 2.0876])
EVAL_H = [0, 3, 6, 9, 12, 15, 18, 21]
hour = lambda t: np.array([int(k[-2:]) for k in t])

def official_score(P, Y, t):
    m = np.isin(hour(t), EVAL_H)
    rmse = np.sqrt(((P[m] - Y[m]) ** 2).mean(axis=(0, 1, 2)))
    return 1 - (rmse / D).mean(), dict(zip(['RH', 'T', 'U', 'V'], rmse.round(4)))
```

Reporta siempre **dos números**:
- (a) `official_score` con los denominadores fijos.
- (b) El score relativo a la climatología del propio periodo de validación (como el starter).

La escala absoluta de validación no coincide con el LB: úsala para comparar experimentos entre sí y calibra con el par (score local del starter, ~0.40 en LB).

## 4. Reglas (no negociables)

1. **Solo data oficial de la competencia, para entrenar y para predecir.** Prohibido Open-Meteo u otra fuente para la submission. Se permiten variables derivadas de la data oficial y modelos preentrenados públicos.
2. `app/gfs_forecast.py` es **solo para el producto** (GFS actual como entrada del modelo ya entrenado), nunca para reentrenar.
3. **El modelo del producto = el modelo de la submission final** (mismos pesos). Si mejora, se reenvía a Kaggle y se actualizan los pesos en `app/`.
4. Kaggle: **5 submissions por día**; al cierre se eligen **2 finales**. El nombre del equipo en Kaggle debe ser idéntico al del formulario de registro.
5. Validación con **corte temporal**, nunca split aleatorio.
6. El repositorio (público) debe tener:
   - `train/submission_notebook.ipynb`: corrido de principio a fin solo con la data oficial, entrena y genera el `submission.csv` final. Semillas fijas, rutas relativas, salidas guardadas, corre en Kaggle (GPU T4) o Colab.
   - `models/`: solo `state_dict`. Si pasan de 100 MB, se suben a Drive o Hugging Face con link en el README.
   - `app/`: carga **esos mismos pesos**.
   - `requirements.txt` con versiones · cero API keys en el código (variables de entorno) · `README.md` reescrito (qué hace, para quién, instalación en pocos pasos, link al video, integrantes) · `REPORTE_PRODUCTO.md` (6 preguntas de la plantilla).
7. **Nunca subas a git** `data/`, `artifacts/`, `kaggle.json` ni claves.
8. Ante cualquier duda de reglas, el usuario pregunta en el grupo de participantes. Las bases oficiales prevalecen sobre la guía.

## 5. Lo que aprendimos de proyectos similares (y qué implica)

| Fuente | Hallazgo | Qué hacemos |
|---|---|---|
| Carhuancho et al. 2025, *AI in Geosciences* 6:100143 (la data del reto sale de aquí) | Arquitectura de "doble entrada" (GFS + relieve) para T, RH, U, V a 3 km en la Cordillera Blanca. Según un resumen secundario, el mayor error de viento está en la zona central de montaña. La data fue reprocesada: no comparar métricas. | Dos ramas: GFS grueso y estáticos finos. Vigilar el error de U y V por zona y altitud. |
| Höhlein et al. 2020, *DeepRU* (viento 31 → 9 km, Alpes) | U-Net con conexiones residuales fue el mejor modelo. Añadir topografía de alta resolución y otras variables mejora. | U-Net residual con DEM y derivados. |
| Dupuy et al. 2023, *NPG* (viento WRF 9 → 1 km, Alpes franceses) | La CNN reproduce aceleración en crestas, frenado a sotavento y encajonamiento en valles. Pérdidas MSE personalizadas por objetivo. | Features de pendiente, orientación y TPI. Pérdida alineada con la métrica. |
| U-Net residual "terrain-aware", Austria (EGUsphere 2026) | Aprender la **corrección** sobre ERA5 interpolado bilinealmente, con predictores dinámicos, descriptores del DEM y tiempo cíclico. RMSE 1.22 °C vs. 1.97 del baseline lapse-rate y 2.39 del interpolado. | Objetivo residual sobre una base física (E4). |
| CorrDiff (NVIDIA, Taiwán 25 → 2 km) y su versión China 3 km | Dos etapas: una **U-Net predice la media** y una difusión añade el residuo estocástico. Una conexión residual global mejora la precisión. | Usamos **solo** la parte de regresión (U-Net media): la difusión no ayuda al RMSE. |
| Comparaciones U-Net vs. GAN/difusión (GMD 2026 y otros) | Las U-Net con MSE suavizan y subestiman extremos, pero son estables y eficientes. Los generativos dan realismo a costa del error puntual. | Determinista + MSE. Los extremos se atacan con features y pesos, no con generativos. |
| LEAP/ClimSim, Kaggle 2024 (análisis posterior) | La ventaja de los ganadores casi desaparece al controlar selección de variables, preprocesamiento, normalización, entrenamiento, postproceso y ensambles. | Invertir primero en inputs, normalización y pérdida; la arquitectura exótica va después. |
| Downscaling en grillas no alineadas (arXiv 2410.03945) | Alinear las grillas dentro de la red funciona igual de bien que interpolar antes. | Mantener `grid_sample` del starter (coordenadas reales) y también el interpolado explícito. |
| Guía de competencias (playbook tipo NVIDIA / Kaggle Book) | CV que imite el test, métrica oficial dentro del CV, guardar OOF, semillas, ensamble por *hill climbing*, reentrenar con el 100 %, no perseguir el LB público, sobreajustar un batch para depurar. | Secciones 6 y 7. |

**Qué NO hacer, con base en lo anterior:**
- GAN o difusión.
- Flips o rotaciones como aumento de datos: el dominio es geográfico y fijo, y voltear invierte norte/sur y costa/sierra.
- Día del año como feature: el test cae fuera del rango visto en train.
- Split aleatorio.
- Elegir por décimas en el LB público.
- LLMs/NLP para el modelo: no aplican. Pueden usarse en el producto.

## 6. Validación (lo más importante)

- **El test es posterior a train y de otra estación:** train es feb–jun (lluvias y otoño), test es jul–ago (invierno seco). Haz validación fuera de tiempo, con folds por bloques y un día de separación entre train y validación (las horas consecutivas están autocorrelacionadas):
  - **F1 (principal):** validación 16–30 jun · train < 15 jun. Es el periodo más parecido al test.
  - **F2:** validación 1–14 jun · train = el resto, excluyendo 31 may y 15 jun.
  - **F3:** validación 16–31 may · train = el resto, excluyendo 15 may y 1 jun.
- **Regla de decisión:** un cambio se acepta si sube F1 ≥ 0.003 **y** no baja el promedio F1–F3. Las diferencias menores a ~0.003 se tratan como ruido. Para iterar rápido usa solo F1; confirma con F1–F3 los cambios grandes y la configuración final.
- Normalización y climatología se calculan **solo con el train de cada fold**.
- **Guarda las predicciones de validación (OOF) por fold y semilla**, y las de test, en `artifacts/`. Alimentan el ensamble.
- **Validación adversarial** (una vez, en el EDA): resume cada hora del GFS (medias y desviaciones por variable y región) y entrena un clasificador train-vs-test. Si el AUC es alto, mira qué variables delatan el cambio (se espera RH más baja en julio). Así sabes qué tan fuerte es el cambio de estación y si la base física (E4) es más robusta que la climatología.
- **Calibración con el LB:** el LB público solo confirma que validación y LB se mueven en la misma dirección. Si divergen, se confía en la validación.

## 7. Plan de implementación

### Fase 0 · Setup
1. Verifica `data/` (`train.npz`, `test.npz`, `static.npz`, `sample_submission.csv`). Si falta, pide al usuario que la baje de la pestaña *Data* o que configure `~/.kaggle/kaggle.json` de su cuenta **universitaria** y corre `kaggle competitions download -c hackathon-ia-pucp-2026 && unzip hackathon-ia-pucp-2026.zip -d data/`.
2. Revisa el hardware (`torch.cuda.is_available()`) y mide el tiempo por época. El problema es chico: carga todo el dataset **en memoria de GPU** y arma los batches por índice, sin DataLoader. Si no hay GPU local, haz corridas cortas en local y las completas en Kaggle (GPU T4; con internet se puede hacer `git clone` del repo público y correr los scripts).
3. Añade `artifacts/` al `.gitignore`.

### Fase 1 · Harness y baselines
Estructura:

```
src/
  config.py          # dataclass Config + registro EXPS = {"E1": {...overrides}}
  data.py            # carga, windows(), folds F1–F3, máscara de horas evaluadas
  features.py        # estáticos, base física, climatología, normalización
  models/starter.py  # red del starter (ancla)
  models/unet.py     # U-Net residual de doble rama
  losses.py          # pérdidas alineadas con la métrica
  train.py           # python -m src.train --exp E2 --fold F1 --seed 0
  predict.py         # predicción de test por exp/semilla
  ensemble.py        # hill climbing por variable sobre OOF
  make_submission.py # CSV + verificaciones
  metric.py
experiments.md       # tabla de experimentos
artifacts/           # oof/, test/, ckpt/ (gitignored)
```

- `train.py`:
  - Semillas fijas (torch, numpy, random; `cudnn.deterministic` cuando no cueste mucho).
  - AMP en GPU, **EMA** de pesos (`torch.optim.swa_utils.AveragedModel` con decay 0.999).
  - Early stopping por `official_score` de validación (solo horas evaluadas).
  - Guarda la mejor época, el checkpoint, OOF y test.
  - **Sanity check:** antes del primer entrenamiento largo, sobreajusta un solo batch y verifica que la pérdida baje a ~0.
- `make_submission.py`: verifica 646 800 filas, ids en el orden exacto del sample, sin NaN y `RH ∈ [0, 100]`.
- `experiments.md`, una fila por experimento: id · cambio (una sola idea) · F1 oficial · F1 relativo · RMSE por variable · mejor época · promedio F1–F3 (si se corrió) · LB (si se envió) · nota.

**Baselines de la Fase 1** (pisos y detectores de bugs):
- **B0:** climatología horaria. Debe dar ~0 relativo.
- **B1:** base física = GFS interpolado bilineal a 3 km, con T corregida por altura `T − γ·dz`, γ ajustado por regresión en train.
- **B2:** starter reproducido. Es el **ancla** para calibrar con el ~0.40 del LB.
- **B3** (opcional, rápido): regresión ridge **por píxel** (MOS clásico) sobre GFS local + hora (sin/cos) + base. Es un piso fuerte de downscaling estadístico y sirve para dar diversidad al ensamble.

### Fase 2 · Experimentos (en orden de impacto esperado; una idea por vez)

**E1 — Inputs y features, con la red del starter.** Todo en la grilla fina 70×35, normalizado:
- `dem`.
- `dz = dem − suavizado(dem, 9×9)`: el relieve que el GFS no ve.
- Pendiente y orientación (sin, cos) con `np.gradient(dem, 3000.0)`. La fila 0 es el sur.
- TPI multiescala `dem − suavizado(dem, r)`, r ∈ {3, 5, 9, 15}: valles vs. crestas.
- Latitud y longitud normalizadas.
- **Climatología horaria `clim[h]`** (4 canales).
- **Base física** de B1 (4 canales).
- GFS de las 3 horas interpolado a la grilla fina (12 canales) además de la rama gruesa.

Implementa el suavizado con numpy (padding `edge`, como `_suavizar` en `app/ejemplo_producto.py`) o con `avg_pool2d` en torch. Sin dependencias nuevas, salvo que se justifique; si añades alguna, va en `requirements.txt` con versión.

**E2 — U-Net residual de doble rama** (patrón DeepRU / doble entrada):
- **Rama gruesa:** convoluciones sobre los 17×13 completos (ven el margen de costa y Amazonía; incluye sin/cos de la hora) → `grid_sample` a 70×35 con el `GRID` del starter.
- **Rama fina:** concatena lo anterior con los 12 canales GFS interpolados, las features de E1, el mapa estático aprendible (8–16 canales) y sin/cos de la hora.
- **U-Net:**
  - *Pad* a 72×40 → 3 niveles (72×40 → 36×20 → 18×10 → 9×5), anchos ~48/96/192/256.
  - Bloques residuales [conv3×3–GroupNorm–GELU]×2, *downsampling* con conv de stride 2, *upsampling* bilineal + conv, *skip connections*.
  - *Crop* a 70×35 → conv 1×1 → 4 canales.
  - Conexión residual global: salida = base + corrección.
- **Entrenamiento:** AdamW lr 1e-3, wd 1e-4, cosine con warmup (5 % de los pasos), 40–80 épocas, batch 32, EMA y AMP. Entrena con todas las horas y valida solo en las evaluadas.
- **Puerta:** si E2 no supera claramente a B2 en F1, **para y depura** (orientación, `GRID`, normalización, fuga de stats) antes de seguir.

**E3 — Pérdida alineada con la métrica.** Elige por F1:
- (a) MSE en unidades físicas ponderada por 1/D_v².
- (b) Pérdida directa `mean_v( sqrt(MSE_v) / D_v )` por batch: es la métrica misma.
- (c) MSE normalizada por desviación (starter).
- (d) Smooth L1 / Huber sobre lo normalizado (ayudó en LEAP), solo si (a)–(c) se estancan.

**E4 — Objetivo robusto al cambio de estación.** Compara:
- (a) Anomalía vs. climatología de feb–jun (starter).
- (b) Residuo vs. la base física de B1.

Deja ambas (`base` y `clim`) como canales de entrada en los dos casos. Decide con F1 (fines de junio) y con lo que diga la validación adversarial. **No uses el día del año.**

**E5 — Contexto temporal.**
- Ventana de 5 horas (t−4..t) y/o tendencias (X_t − X_{t−1}).
- Opcional: t+1. Está en `test.npz`, y en el producto el GFS también trae horas futuras. Pero si se usa, `app/` tiene que armar las ventanas igual y descartar la última hora del pronóstico. **Consulta con el usuario antes de adoptarlo.**

**E6 — Capacidad y regularización.** Ancho (32/48/64), dropout 0–0.1, épocas, tamaño del mapa estático aprendible, ruido gaussiano leve en el input GFS. Optimiza hiperparámetros solo cuando los inputs estén estables.

**E7 — Diversidad para el ensamble** (prioridad media; solo si E2–E6 ya rondan el objetivo):
- **LightGBM por píxel**, un modelo por variable, prediciendo el residuo vs. la base. Features: GFS local de las 3 horas, base, `clim[h]`, estáticos, fila y columna, hora (sin/cos), estadísticas de la vecindad gruesa 3×3. Submuestrea horas (p. ej. solo las evaluadas: ~1 000 h × 2 450 px). GPU si hay.
- Una segunda arquitectura o configuración (p. ej. otra ventana temporal o el starter mejorado).

**E8 — Ensamble.**
- Promedia 3–5 semillas de la mejor configuración. Después, **hill climbing con pesos por variable** sobre las OOF de F1: la métrica promedia por variable, así que un modelo puede ganar en T y otro en viento.
- Conserva solo las adiciones que suben F1 y no bajan el promedio F1–F3.
- Postproceso: `RH = clip(RH, 0, 100)`.

**E9 — Pseudo-etiquetado** (opcional, prioridad baja). Etiqueta las horas de test con el ensamble y reentrena con peso 0.3–0.5 en esas muestras.
- **Validación honesta:** simúlalo en F1, pseudo-etiquetando el periodo de validación con un modelo que no lo vio, y mide.
- Solo se adopta si mejora más que el ruido.
- Usa solo data oficial, pero confirma con el usuario antes y documéntalo en el notebook.

**E10 — Entrenamiento final.**
- Reentrena con **todo** el train (sin separar validación), con la configuración ganadora y épocas fijas ≈ la mejor época de F1 × 1.1, N semillas, y los mismos pesos de ensamble → `submission.csv`.
- **Las 2 submissions finales:**
  - (1) El ensamble reentrenado con el 100 % (mejor validación).
  - (2) Una alternativa robusta: la mejor variante distinta y consistente entre validación y LB (p. ej. sin pseudo-etiquetas, u otro objetivo de E4).
- **No elijas por el LB público.**

**Presupuesto de envíos:** 5 por día, unos 35 en total. Envía solo cambios que mejoren claramente en F1 y deja 1–2 diarios de margen. Si hay `kaggle.json`: `kaggle competitions submit -c hackathon-ia-pucp-2026 -f submission.csv -m "<id exp>"`. **Pide confirmación al usuario antes de cada envío.**

### Fase 3 · Notebook final reproducible
- `train/submission_notebook.ipynb` **autocontenido** (código inline, sin depender de `src/` ni de internet): carga → features → entrenamiento (semillas fijas) → reentrenamiento final → ensamble → `submission.csv` → pesos.
- Usa rutas relativas con la función `find()` del starter (funciona en Kaggle y en local). Déjalo con las salidas guardadas. Tiene que correr en Kaggle T4 en un tiempo razonable; mídelo.
- Guarda en `models/`:
  - `modelo_seed{k}.pt` (solo `state_dict`).
  - `stats.npz`: `mu_x`, `sd_x`, `clim` (24, 70, 35, 4), desviaciones del objetivo, features estáticas ya calculadas, γ, pesos del ensamble por variable.
  - `config.json`: arquitectura, ancho, ventana temporal, semillas, versión.
  - `check_pred.npz`: predicciones del notebook para ~20 horas de train, para la prueba de consistencia.
- Verifica que el total esté por debajo de 100 MB (si no, link externo en el README).
- Si se usó LightGBM, sus modelos también van en `models/` y el producto tiene que cargarlos.

### Fase 4 · Integración con el producto (`app/`)
- `app/modelo.py`: **la misma** clase de red que el notebook, `cargar_modelo()` (lee `models/`) y `predecir(Xw, times, static)`.
  - Entrada: `Xw` (N, 3, 17, 13, 4) en unidades físicas, fila 0 = norte, como lo entregan `get_gfs_forecast()` + `make_windows()`.
  - Salida: (N, 70, 35, 4), fila 0 = sur, unidades físicas, promedio del ensamble con sus pesos.
  - Reemplaza el modelo de relleno de `app/ejemplo_producto.py`. Ojo: la firma original no recibe `times` y el modelo necesita la hora UTC.
- `app/test_consistencia.py`: compara `app/modelo.py` contra `models/check_pred.npz`. Debe dar una diferencia máxima < 1e-3. Garantiza que el producto usa exactamente el modelo de Kaggle.
- Corre `python app/ejemplo_producto.py` de punta a punta: GFS actual con caché → modelo → mapa.

### Fase 5 · Producto: "RanchaAlerta" (nombre tentativo)

**Resumen.** Plataforma de alerta temprana y asesoría agronómica para la papa del Callejón de Huaylas (Carhuaz, Yungay, Huaraz).
- **El agricultor** la usa solo por **WhatsApp**: no instala nada, y la recibe en castellano o en quechua de Áncash.
- **Las instituciones que pagan** la usan desde un **panel web**: asociaciones de productores, ONG, programas agrícolas de empresas, municipios y agencias agrarias.
- **El núcleo es el modelo de downscaling.** Toda recomendación sale de los mapas horarios de 3 km (RH, T, U, V) del modelo de Kaggle.

#### Reglas del producto (no negociables)
- Usa el **mismo modelo y los mismos pesos** de la submission final. Si el producto funciona igual sin el modelo, no cumple.
- Corre de punta a punta con el **GFS actual** (`app/gfs_forecast.py`, con caché).
- La **lluvia** viene de Open-Meteo como complemento permitido. **El modelo no la predice**; nunca la presentes como salida del modelo.
- **Lenguaje:**
  - Se presenta como "índice de riesgo agronómico", **nunca** como "aviso meteorológico" (esos son del Senamhi). Enlaza los avisos oficiales.
  - Recomienda **solo el momento** de aplicar, nunca productos ni dosis: "siga la etiqueta y a su técnico".
  - El diagnóstico por foto es orientativo: "confírmelo con su técnico".
- **Datos personales:** consentimiento explícito al registrarse (Ley 29733 y reglamento DS 016-2024-JUS), aviso de privacidad y opción de darse de baja (`BAJA`).
- **Licencias a documentar en el README y en `REPORTE_PRODUCTO.md`:**
  - Data WRF de Kaggle: solo académica y no comercial.
  - Open-Meteo gratis: solo no comercial.
  - `facebook/mms-tts-qwh`: CC-BY-NC 4.0.
  - Datasets de imágenes: verificar la licencia de cada uno.
  - Para uso comercial real hacen falta: licencia o convenio con IA-PUCP, plan de pago de Open-Meteo o GFS directo de NOAA, y audios grabados por hablantes.
- **Secretos:** solo en `.env` (con `.env.example` en el repo), nunca en el código.

#### Usuarios y roles

| Rol | Canal | Qué hace |
|---|---|---|
| Agricultor | WhatsApp | Se registra, recibe alertas, responde (fumigué / vi rancha / foto / audio / pronóstico) |
| Técnico de campo | Panel web (adaptado a celular) | Ve las chacras priorizadas, valida fotos y reportes, registra visitas |
| Administrador institucional (quien paga) | Panel web | Ve a sus productores, mapas, indicadores y reportes; exporta |
| Superadmin | Panel web | Gestiona instituciones, plantillas y umbrales |

#### Arquitectura (`docker compose up -d` levanta todo)
- `db`: **PostgreSQL 16 + PostGIS 3**.
- `redis`: cola y caché.
- `api`: **FastAPI** (Python 3.11), SQLAlchemy 2 + Alembic, Pydantic v2. Autenticación JWT para el panel. Webhook de WhatsApp. Carga el modelo (PyTorch CPU) y el clasificador de fotos.
- `worker`: **Celery** worker + Celery beat (tareas programadas); misma imagen que `api`.
- `web`: **Next.js 14** (App Router) + TypeScript + Tailwind + **MapLibre GL JS** (capas raster del riesgo y puntos de parcelas, tiles de OpenStreetMap).
- `caddy`: proxy inverso con HTTPS automático.
- Fotos en un volumen (`/data/photos`) detrás de una interfaz de almacenamiento, para poder pasarlas a S3/MinIO después. Corridas del modelo en `/data/runs/<run_id>.npz`.
- Mensajería con un adaptador `MessagingProvider`:
  - **Twilio WhatsApp** (sandbox para la demo; WhatsApp Cloud API para producción).
  - **Telegram** como respaldo.
- Archivos de soporte: `Makefile` (`make up`, `make seed`, `make test`, `make demo`), `.env.example`, `scripts/seed.py`.

#### Modelo de datos (PostGIS)
- `caserio`: id, nombre, distrito, provincia, ubigeo, geom (Point), altitud.
  - Semilla: el **Directorio Nacional de Centros Poblados del INEI (Censos 2017)**, filtrado al dominio del modelo.
  - Si no se consigue en formato tabular a tiempo, semilla manual de ~30 caseríos de Carhuaz, Yungay y Huaraz con coordenadas verificadas.
- `pixel`: i, j, geom (Polygon de la celda de 3 km), dem. Son las 70×35 celdas, fila 0 = sur.
- `institucion`, `usuario_panel` (con rol).
- `agricultor`: teléfono, nombre, idioma (`es`/`qu`), fecha de consentimiento, institucion_id, activo.
- `parcela`: agricultor_id, geom (Point; Polygon opcional dibujado por el técnico), caserio_id, pixel_id, variedad, clase de resistencia (S/MS/MR), fecha de siembra.
- `corrida`: hora de la corrida GFS, creado, estado, ruta del npz con:
  - `Y_modelo` (H, 70, 35, 4).
  - `Y_base` = GFS interpolado sin modelo, para el comparador.
  - `lluvia`.
- `pronostico_parcela_hora`: corrida_id, parcela_id, valid_time, rh, t, u, v, lluvia.
- `riesgo_parcela_dia`: parcela_id, fecha, blight_units, acumulado, nivel, `porque` (json), `ventana` (json), `helada` (json), y la misma lógica calculada con `Y_base` para el comparador.
- `aplicacion`: parcela_id, fecha, fuente (whatsapp / técnico).
- `reporte_campo`: agricultor_id, parcela_id, geom, tipo (`rancha` / `helada` / `otro`), foto, clase de diagnóstico, probabilidad, estado (`pendiente` / `confirmado` / `descartado`), validado_por.
- `alerta_vecinal`, `mensaje` (registro de entrada y salida, plantilla, costo estimado), `plantilla` (por idioma).

#### Tareas programadas (worker; horas de Lima)
1. **`fetch_gfs`**, cada 6 h: `get_gfs_forecast(forecast_hours=120, cache_path=...)` más la lluvia horaria de Open-Meteo en los puntos de las parcelas. Si falla, usa la última caché y lo marca en el panel.
2. **`downscale`**: `make_windows` → `app/modelo.py:predecir(Xw, times, static)` → guarda `Y_modelo` y `Y_base` en npz. Materializa `pronostico_parcela_hora`.
3. **`compute_risk`**, por parcela:
   - **Rancha:** método de *blight units* (Fry et al. 1983; tabla en `ipm.ucanr.edu/DISEASE/DATABASE/potatolateblight.html`).
     - Por cada periodo de mediodía a mediodía, cuenta las horas **consecutivas** con RH ≥ 90 % y su T media, y busca las unidades en la tabla según la clase S/MS/MR.
     - Acumula desde la última `aplicacion`.
     - "APLICAR" si pasaron más de 5 días desde la última aplicación y el acumulado supera 30 (S), 35 (MS) o 40 (MR). "VIGILAR" si está cerca. "NO HACE FALTA" en otro caso.
   - **Ventana de aplicación** (próximas 72 h, de día):
     - Viento √(U²+V²) entre ~1.7 y 2.8 m/s (6–10 km/h).
     - T < 30 °C y RH > 50 %.
     - Sin lluvia en las 4–6 h siguientes.
     - Devuelve los mejores bloques.
   - **Helada:** T mínima ≤ 0 °C → alerta; ≤ 2 °C → vigilancia, con la hora.
   - **Porqué en lenguaje simple:** p. ej. "14 h seguidas de humedad muy alta entre 8 y 12 °C el miércoles".
   - Tablas y umbrales en `app/config_rancha.py`, con las fuentes citadas.
4. **`send_alerts`** (06:00): envía solo si cambia el nivel, más un resumen semanal (evita la fatiga y el costo). Usa la plantilla del idioma del agricultor y adjunta el audio si lo pidió.
5. **`neighbor_alert`**, cuando un reporte de rancha queda confirmado (foto con probabilidad ≥ umbral o validación de un técnico):
   - Toma el viento medio de las próximas 24–48 h **del modelo** en el píxel del reporte.
   - Marca las parcelas dentro de un radio R (config, p. ej. 5 km) y en un sector de ±45° a sotavento.
   - Les sube el nivel a "VIGILAR" y les avisa.
   - Se documenta como **heurística**, no como un modelo epidemiológico validado.

#### Funcionalidades por prioridad

**P0 (la demo depende de esto):**
- **Registro por WhatsApp:**
  - Idioma: Castellano / Runasimi.
  - Consentimiento.
  - Ubicación con el pin de WhatsApp (se asigna el píxel y el caserío más cercano) o caserío de una lista.
  - Variedad: Yungay / Canchán / Única / nativa / otra → clase S/MS/MR.
- **Alerta diaria y comandos:** `1` fumigué · `2` vi rancha · `3` audio · `4` pronóstico de 3 días de mi chacra · `AYUDA` · `BAJA`.
- **Riesgo de rancha + ventana + porqué** (punto 3).
- **Panel web:**
  - Mapa del riesgo a 3 km (capa raster) con las parcelas y un selector de día y hora.
  - Ficha de parcela con curvas horarias de RH, T y viento.
  - **Comparador lado a lado** "GFS 27 km sin modelo" vs. "nuestro modelo 3 km", con dos parcelas a distinta altitud que reciben recomendaciones distintas.
  - Selector de fecha pasada (`get_gfs_forecast(start_date=...)`) para mostrar un episodio lluvioso si no hay riesgo el día de la demo.
- **Quechua de Áncash:**
  - Plantillas de texto en `plantilla` (idioma `qu`), **validadas por un hablante nativo** (el usuario las conseguirá). No uses traducción automática.
  - Audios generados con `facebook/mms-tts-qwh` (Transformers ≥ 4.33) para la demo, cacheados por plantilla y variable. Aclara su licencia no comercial.
- `docker compose`, seed de demo (1 institución, 1 técnico, 10 agricultores ficticios en caseríos reales), README con 3 comandos.

**P1:**
- **Diagnóstico por foto** (el agricultor manda una foto de la hoja):
  - Clasificador **EfficientNet-B0 o MobileNetV3** (`timm`, preentrenado en ImageNet) ajustado con datasets públicos de **campo**:
    - Mendeley "Field-acquired RGB image dataset of potato leaves with late blight and healthy leaves from Cajamarca, Peru" (DOI 10.17632/kh8xjh2zyh.1).
    - Mendeley "Potato Leaf Disease Dataset in Uncontrolled Environment" (DOI 10.17632/ptz377bwb8.1).
    - Evita depender de PlantVillage (fotos de laboratorio).
  - Clases: `rancha`, `sana`, `otra_afeccion`, `no_es_hoja_de_papa` (agrega imágenes negativas).
  - Evalúa con un split por fuente o lugar. Registra la matriz de confusión en `REPORTE_PRODUCTO.md`. Grad-CAM para marcar la zona sospechosa.
  - **Fusión con el modelo:** la respuesta combina la foto y el riesgo climático de esa chacra. Ej.: "Probable rancha (81 %). El clima en tu chacra favorece la rancha esta semana (riesgo ALTO)". Pide confirmación de un técnico.
  - Las fotos validadas por técnicos se guardan como nuevas etiquetas para reentrenar después.
- **Alerta vecinal por viento** (punto 5) y capa de reportes confirmados en el mapa.
- **Módulo de heladas** (temporada seca, misma infraestructura).
- **Panel institucional:**
  - KPIs: productores activos, % en riesgo alto, alertas enviadas, fumigaciones reportadas, **fumigaciones evitadas estimadas** vs. un calendario semanal.
  - Tabla filtrable y exportación a CSV.
- **Panel del técnico:** cola de fotos para validar y lista priorizada de chacras a visitar mañana (riesgo × reportes × distancia).
- **Bitácora de aplicaciones** por parcela (fecha, fuente) exportable, útil como registro de buenas prácticas agrícolas.

**P2 (solo si sobra tiempo):**
- Asistente conversacional en castellano (LLM por API, con clave en `.env`) que responde **solo con datos del sistema** de esa parcela. Nunca recomienda productos ni dosis.
- Reporte PDF semanal por distrito.
- Roadmap documentado (sin implementar): integración con el **Padrón de Productores Agrarios (PPA) del MIDAGRI**, que tiene parcelas georreferenciadas pero no API pública y requiere convenio.

#### Pruebas y demo
- **Tests:**
  - Tabla de blight units (casos frontera).
  - Ventana de aplicación.
  - Asignación de píxel desde lat/lon (orientación fila 0 = sur).
  - Webhook (mensajes simulados).
  - Comparador.
  - `app/test_consistencia.py` (Fase 4).
- **`make demo`:** carga la semilla y una fecha pasada lluviosa, corre todo el pipeline y deja el panel listo, aunque Open-Meteo no responda.
- **Guion de la demo (para el video):**
  1. El agricultor se registra por WhatsApp en quechua.
  2. Recibe la alerta con la ventana.
  3. Manda una foto → diagnóstico + riesgo.
  4. Se dispara la alerta al vecino a sotavento.
  5. Panel institucional.
  6. Comparador 27 km vs. 3 km.

#### Orden de construcción
1. Base de datos, seed y pipeline (con el `predecir()` de relleno).
2. Motor de riesgo.
3. Panel con el comparador.
4. Bot.
5. Quechua y audios.
6. Docker y deploy.
7. P1 en el orden listado.
8. Cambiar a `app/modelo.py` en cuanto la Fase 4 esté lista.

Pregunta al usuario antes de añadir funciones fuera de esta lista.


## 8. Cronograma (hora de Lima)

| Día | Meta | Envíos sugeridos |
|---|---|---|
| mié 2 dic | Fases 0–1 (harness, folds, métrica, B0–B3, sanity check) · E1 · **en paralelo: Fase 5 P0 con el `predecir()` de relleno** | 1–2 (ancla + E1) |
| jue 3 dic | E2 (U-Net) · E3 (pérdida) · E4 (objetivo) | 2–3 |
| vie 4 dic | E5 · E6 · confirmar con F1–F3 → **≥ 0.50 en LB** | 2–3 |
| sáb 5 dic | E7–E8 (diversidad y ensamble) · E10 · Fase 3 (notebook y pesos) · Fase 4 (integración) | 2 |
| dom 6 – lun 7 dic | Cerrar el producto (P0 completo y P1 posible), README, REPORTE_PRODUCTO.md, prueba de clonado limpio y despliegue. El video lo graba el equipo. (E9 solo si sobra tiempo) | 0–2 |
| mar 8 dic | Elegir las 2 finales y llenar el formulario **temprano** | — |

Si al cierre del viernes 4 el LB sigue por debajo de 0.48, prioriza un ensamble de semillas de la mejor U-Net y reentrenar con el 100 %, antes de probar ideas nuevas.

## 9. Errores comunes
- Mezclar la orientación norte/sur entre GFS y WRF/DEM/CSV. Usa `GRID` y `grid_sample`, y comprueba visualmente con `np.flipud`.
- Asumir horas consecutivas, o confundir UTC con la hora de Lima.
- Fuga en la validación: stats, climatología o γ calculados con datos de validación.
- No guardar las stats para el producto, o que el producto preprocese distinto.
- Split aleatorio o selección por LB público.
- Pesos de más de 100 MB en git. `data/`, `artifacts/` o claves en el repo.
- RH fuera de [0, 100], NaN en el CSV, filas fuera del orden del `sample_submission.csv`.

## 10. Cómo trabajar con el usuario
- Antes de cada fase: un plan corto y confirmación del hardware.
- Después de cada experimento: actualiza `experiments.md` y reporta en 2–3 líneas (F1 por variable, si conviene enviarlo y por qué).
- Commits pequeños con mensajes claros. No hagas push sin que el usuario lo pida.
- **Pide confirmación** antes de cada submission, antes de adoptar t+1 (E5) y antes de usar pseudo-etiquetas (E9).

## Referencias
- Carhuancho, C., Villanueva, E., Yarlequé, C., Principe, R. E., & Castromonte, M. (2025). *Generating high-resolution climate data in the Andes using artificial intelligence: A lightweight alternative to the WRF model.* Artificial Intelligence in Geosciences, 6, 100143. https://doi.org/10.1016/j.aiig.2025.100143
- Höhlein et al. (2020). *A comparative study of convolutional neural network models for wind field downscaling* (DeepRU). https://arxiv.org/abs/2008.12257
- Dupuy, Durand & Hedde (2023). *Downscaling of surface wind forecasts using convolutional neural networks.* NPG 30, 553–570. https://npg.copernicus.org/articles/30/553/2023/
- *A Terrain-Aware Residual U-Net Framework for Hourly Kilometre-Scale 2 m Temperature Downscaling over Austria* (EGUsphere 2026). https://egusphere.copernicus.org/preprints/2026/egusphere-2026-4059/
- Mardani et al. *Residual Corrective Diffusion Modeling for Km-scale Atmospheric Downscaling* (CorrDiff). https://arxiv.org/abs/2309.15214
- Lin et al. *Crowdsourcing the Frontier* (lecciones de la competencia LEAP/ClimSim en Kaggle). https://arxiv.org/abs/2511.20963
- *Interpolation-Free Deep Learning for Meteorological Downscaling on Unaligned Grids.* https://arxiv.org/html/2410.03945v1
