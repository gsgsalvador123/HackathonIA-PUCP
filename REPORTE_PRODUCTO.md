# Reporte del producto · Los Prompteros

**Integrantes:** [Nombre 1], [Nombre 2], [Nombre 3], [Nombre 4]
**Producto:** RanchaAlerta. Se ejecuta en local, ver [README](README.md) (plan de despliegue en [docs/DESPLIEGUE.md](docs/DESPLIEGUE.md))
**Video pitch:** [link]

---

## 1. ¿Qué modelo o arquitectura usaron?

Un **ensamble de 60 redes convolucionales de doble entrada**, con pesos por variable (y por hora en la temperatura):
- **Rama gruesa:** convoluciones sobre los 17×13 del GFS, que ven la costa y la Amazonía, proyectadas a la grilla de 3 km con `grid_sample` y las coordenadas reales.
- **Rama fina:** relieve y sus derivados (DEM, desnivel frente al relieve suavizado, pendiente, orientación, TPI multiescala, lat/lon), climatología horaria, una base física (GFS interpolado con corrección de T por altura, γ ajustado = 3.4 K/km) y la hora (sin/cos).
- **Tres familias:**
  - redes ligeras con contexto t−2…t+1 (algunas ven la secuencia diaria completa del GFS);
  - **U-Net residuales** de 3 niveles, las mejores en humedad;
  - **DilNet**, bloques residuales con convoluciones dilatadas a resolución completa: el mejor modelo individual y el más robusto al cambio de estación.
- **Salida:** según el miembro, la anomalía respecto de la climatología horaria o la **corrección sobre la base física**. La segunda generaliza mejor al cambio de estación.
- **Pseudo-etiquetas:** en las redes ligeras y las DilNet, la mitad son "alumnas" reentrenadas con las horas del test etiquetadas por el ensamble anterior. Usa solo la data oficial.
- **Pérdida:** MSE (en una U-Net, la métrica oficial).
- **Entrenamiento:** se muestrean más las horas recientes (τ = 45 días), porque julio–agosto se parece más a junio que a febrero (validación adversarial: AUC 0.99 train vs. test). Usa EMA de pesos y AMP. Los modelos finales se reentrenan con el 100 % del train, cortan en la época validada y promedian 2–5 semillas por miembro.
- **Validación:** corte temporal (val 16–30 jun, train < 15 jun, un día de separación) y un fold con 15 días de separación (train ≤ 31 may), como el test; confirmada en otros periodos con la métrica oficial. Los pesos del ensamble se ajustan con las predicciones fuera de muestra de ambos folds.
- **Postproceso:**
  - Calibración con los denominadores publicados de la métrica: las anomalías de T y del viento se marcan 3–4 % más.
  - Una corrección lineal por variable medida con envíos de prueba al LB público: el sesgo y los patrones espaciales principales del error. Por ejemplo, en julio la RH salía 1.7 % seca.
  - Detalle en [docs/MODELO.md](docs/MODELO.md) §5c.

| | |
|---|---|
| Arquitectura | Ensamble de 60 redes con pesos por variable: 40 ligeras de doble rama (0.2–0.6 M parámetros c/u), 14 DilNet (1.1 M c/u) y 6 U-Net residuales (10 M c/u) |
| Parámetros / tamaño de los pesos | ≈ 91 M parámetros · 98 MB (convoluciones en int8 con escala por canal, el resto en fp16; `models/`) |
| Score en el leaderboard público | **0.51987** con las correcciones medidas en el LB; 0.51704 sin ellas (starter: 0.428; una sola arquitectura con 10 semillas: 0.479) |
| Score en tu validación local | Ensamble: 0.505 en F1 (16–30 jun) y 0.473 en G1 (15 días de separación); starter: 0.436 en F1 |
| Tiempo de inferencia (24 horas de pronóstico) y hardware | ~19 s en la CPU de una laptop (30 h de GFS, incluye el contexto temporal) |

## 2. ¿Para quién es y qué problema le resuelve?

**Para el productor de papa del Callejón de Huaylas** (Carhuaz, Yungay, Huaraz) y las **instituciones que lo acompañan**: asociaciones, ONG, programas agrarios y municipios.

La rancha (*Phytophthora infestans*) es la enfermedad más destructiva de la papa en la sierra. Hoy el agricultor fumiga por calendario o cuando ya ve la mancha, con un pronóstico de 27 km que no distingue su chacra a 2 800 m de la puna a 4 000 m.

La decisión que cambia es **cuándo aplicar**:
- solo cuando el clima de *su* chacra acumuló riesgo;
- en una ventana con viento suave y sin lluvia, para que el producto no se lave;
- y con aviso de helada.

## 3. ¿Cuál es la propuesta de valor del producto?

Una alerta por WhatsApp que dice, para **cada chacra a 3 km**, si conviene aplicar y cuándo, sin instalar nada y en castellano o runasimi.

En el episodio de demostración (lluvias de fin de enero de 2026), el GFS sin modelo deja en riesgo bajo a parcelas que el modelo marca en vigilancia o para aplicar, y viceversa en la puna. Frente a un calendario fijo semanal, el sistema indica aplicar solo en las chacras que lo necesitan: menos aplicaciones innecesarias y menos aplicaciones tardías.

## 4. ¿Por qué tu producto es diferente a algo usual?

- **Resolución de chacra:** una app de clima muestra el GFS de 27 km. RanchaAlerta usa un modelo entrenado con el WRF de la PUCP que ve el relieve: valles fríos, crestas y laderas. El panel tiene un **comparador** que muestra lado a lado qué cambia en la recomendación.
- **Convierte clima en decisión:** riesgo de rancha (método de *blight units* de Fry et al., 1983, ajustado a la variedad), mejor ventana para aplicar y heladas, con un porqué en lenguaje simple.
- **Llega donde está el agricultor:** WhatsApp, sin app ni registro web, con consentimiento y baja por mensaje.
- **Cierra el ciclo con el técnico:** los reportes con foto que un técnico confirma avisan a las chacras **a sotavento** según el viento del propio modelo.

## 5. ¿Cómo usa el producto la salida de tu modelo?

1. Cada 6 h el worker baja el GFS (17×13, 5 días) de Open-Meteo con `app/gfs_forecast.py`, con caché y respaldo.
2. `app/modelo.py` carga **los mismos pesos de la submission** (`models/`; `app/test_consistencia.py` < 1e-3) y produce mapas horarios de RH, T, U y V a 3 km.
3. Por cada chacra se toma la serie horaria de su píxel y se calculan las unidades de riesgo de rancha (rachas húmedas por temperatura y clase de resistencia), la ventana de aplicación (viento √(U²+V²) entre 6 y 10 km/h, T < 30 °C, RH > 50 %, sin lluvia) y la helada (T mínima ≤ 0 °C).
4. La misma lógica se corre con el GFS interpolado **sin** modelo para el comparador.
5. A las 06:00 se envían alertas solo a quien cambió de nivel. El panel muestra mapas de riesgo y variables a 3 km, fichas por chacra e indicadores.

Herramientas alrededor del modelo:
- **Lluvia de Open-Meteo**, solo como complemento: el modelo no la predice.
- **WhatsApp** (Twilio / Cloud API).
- **MapLibre + OpenStreetMap** para los mapas.
- Previsto: audios en runasimi con `facebook/mms-tts-qwh` y diagnóstico por foto con un clasificador ajustado a fotos de campo de Cajamarca.

## 6. Limitaciones y próximos pasos

- **Modelo:**
  - Como todo modelo entrenado con MSE, suaviza los extremos: da cerca de la mitad de horas con RH ≥ 90 % que el WRF. Por eso el umbral de humedad del índice se adaptó (85 % + horas con lluvia) y debe **calibrarse con datos de campo**.
  - El viento es la variable con más error.
  - El WRF de entrenamiento tiene un salto artificial a las 00 UTC (reinicio diario); el producto lo suaviza.
  - Se entrenó con feb–jun 2024; en otras temporadas o años el sesgo puede cambiar.
  - El postproceso (calibración α y corrección por patrones) se midió para julio–agosto 2024. El producto aplica las mismas constantes para ser idéntico a la submission, pero en temporada de lluvias habría que medirlas de nuevo con datos de esa época.
- **Producto:**
  - Las plantillas en runasimi necesitan un hablante nativo que las valide. No se usa traducción automática.
  - Los caseríos tienen coordenadas aproximadas: hay que reemplazarlos por el directorio del INEI.
  - El diagnóstico por foto y los audios están diseñados pero no entrenados.
  - Hay un umbral de vecindad heurístico.
- **Con más tiempo:**
  - Piloto con una asociación en la campaña de lluvias, con estaciones o sensores de mojado para calibrar.
  - Integración con el Padrón de Productores Agrarios del MIDAGRI (requiere convenio).
  - Módulo de heladas para la temporada seca.
  - Asistente conversacional que responda solo con los datos de la chacra.
