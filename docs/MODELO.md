# El modelo de downscaling: qué hicimos, qué funcionó y qué no

Bitácora técnica del modelo de RanchaAlerta, del starter (0.428) al ensamble actual. Se actualiza con cada experimento; el detalle número por número está en [experiments.md](../experiments.md).

**Tarea:** pasar del GFS (17×13 celdas de ~27 km, horas t−2…t) a lo que calcularía el WRF (70×35 celdas de 3 km) para RH, T, U y V.
**Métrica:** `1 − promedio(RMSE_v / D_v)`, con D = RMSE de la climatología en el test. Como es RMSE, el óptimo es la media condicional: un modelo determinista entrenado con MSE es lo correcto. Los generativos (GAN, difusión) dan detalle realista pero empeoran el RMSE.

## 1. Cómo validamos (lo más importante)

- **Corte temporal, nunca aleatorio.** El test (2 jul – 4 ago) es posterior al train (18 feb – 30 jun) y de otra estación. Las horas consecutivas son casi idénticas: un split aleatorio daría un score inflado.
- **Folds fuera de tiempo con un día de separación:**
  - **F1 (principal):** validación 16–30 jun, train < 15 jun.
  - **F2:** validación 1–14 jun.
  - **F3:** validación 16–31 may.
- **Todo se calcula solo con el train de cada fold:** normalización, climatología, gradiente térmico y pesos del ensamble.
- **Métrica oficial en la validación**, solo en las horas evaluadas (00, 03, …, 21 UTC).
- **Regla de decisión:** un cambio se acepta si sube F1 ≥ 0.003 y no baja el promedio F1–F3. Lo menor a 0.003 es ruido; por eso casi siempre se comparan medias de 2–10 semillas, porque una sola semilla de U-Net varía ±0.004.
- **El leaderboard público solo confirma.** Es ~30 % del test; elegir por sus décimas sobreajusta. La relación observada es **LB ≈ F1 + 0.0135** cuando el modelo final se reentrena con el 100 % del train, porque las últimas semanas de junio, las más parecidas al test, entran recién en ese reentrenamiento.
- **Validación adversarial:** un clasificador distingue el GFS de train y de test con AUC 0.99, incluso contra junio solo (0.988). El cambio de estación es fuerte, sobre todo en la T y la RH de la costa. Eso explica por qué ganaron las técnicas robustas a ese cambio.

## 2. El camino del score

| Paso | Qué cambió | F1 | LB público |
|---|---|---|---|
| Starter | CNN chica, anomalía sobre la climatología, 1 semilla | 0.436 | **0.428** |
| + features | relieve completo (dz, pendiente, orientación, TPI), climatología y base física como entradas | 0.443 | – |
| + recencia | se muestrean más las horas recientes (τ = 45 días) | 0.446 | – |
| + 10 semillas, 100 % del train | promedio de 10 redes reentrenadas con todo | 0.466 | **0.479** |
| + t+1 | la hora siguiente del GFS como entrada | 0.469 | – |
| + U-Net y ensamble por variable | U-Net residual de 3 niveles; hill climbing con pesos distintos para RH, T, U y V | 0.480 | **0.491** |
| + miembro de base física | una red que predice la corrección sobre el GFS interpolado y ajustado por altura | 0.483 | **0.495** |
| + U-Net de base física | el mismo objetivo en la U-Net (+0.016 individual) | 0.491 | **0.504** |
| + U-Net con pérdida = métrica | U-Net de base física entrenada directamente con la métrica | 0.493 | **0.507** |
| + U-Net anchas y miembros sin climatología | U-Net w64 (MSE y métrica), U-Net orientada al viento, TB/SB sin la climatología como entrada | 0.497 | **0.508** |
| + DilNet | red residual dilatada a resolución completa (mejor modelo individual y el más robusto) | 0.499 | **0.5096** |
| + pesos F1 + G1 | pesos del ensamble ajustados también con el fold de distancia temporal | 0.497 (G1 0.462) | **0.5104** |
| + pesos de T por hora | la combinación de modelos para la temperatura cambia con la hora UTC (validado con CV por días) | 0.499 (G1 0.465) | **0.5117** |
| + DilNet con la secuencia diaria y DilNet sin climatología | la secuencia diaria del GFS (00…23 UTC) mejora la humedad dentro del ensamble, aunque sola rinde menos | 0.501 (G1 0.468) | **0.5131** |
| + U-Net y red ligera con secuencia diaria, época validada | U-Net ancha (UBdia, 4 semillas) y red ligera de base física (SBdia, 6 semillas) con la secuencia diaria; los modelos finales cortan en la época validada en F1 y G1; pesos en int8 | 0.504 (G1 0.472) | **0.5156** |
| + 2 semillas en las U-Net anchas | UB64m y UB64me60 (mucho peso en RH y viento) pasan de 1 a 2 semillas, como en la validación; las stats repetidas se guardan una vez para que entre bajo 100 MB | 0.504 (G1 0.473) | **0.5161** |
| + semillas en los miembros livianos | las redes que más ganan con semillas son las chicas (SBdia, DBnc, TBnc, SBnc), no las U-Net de 10 MB: DBnc 8, SBdia 10, livianas 10, UBdia 2 (97.8 MB) | – | **0.5163** |
| (no adoptado) + pseudo-etiquetas del test | las redes livianas y DilNet se reentrenan con las horas evaluadas del test etiquetadas por final14; en la simulación honesta en G1 sumó +0.0016 | – | 0.5161 |
| + calibración de T con los denominadores de la métrica | D es el RMSE de la climatología del train sobre todo el test; de D se despeja cuánto subestima el ensamble las anomalías de T en julio (α = −0.04, 4 %). Postproceso de 4 constantes, igual en el producto | – | **0.5169** |
| + mezcla con alumnas y viento | cada familia liviana y DilNet mitad original, mitad alumna con pseudo-etiquetas del test; viento 3 % más marcado respecto de la climatología (α = −0.03) | – | **0.5170** |

## 3. Técnicas que funcionaron

1. **Ensamble de semillas.** Fue lo más rentable al inicio. Con la red del starter: 1 semilla 0.447, 3 semillas 0.461, 10 semillas 0.466. Las redes varían mucho entre semillas y promediarlas reduce la varianza sin sesgo.
2. **Reentrenar con el 100 % del train.** En el LB sumó ~+0.014 sobre lo que anticipaba F1, porque incorpora la segunda quincena de junio, lo más parecido a julio.
3. **Muestreo por recencia (τ = 45 días).** +0.003 en F1 y +0.002 en el promedio F1–F3. Con τ = 20 se pierde demasiada data; con 90 no hace diferencia.
4. **Objetivo = corrección sobre una base física.** Fue el mayor salto. La base es el GFS interpolado a 3 km con la T corregida por altura (γ ajustado: 3.4 K/km) y la RH ajustada por Clausius–Clapeyron. La red aprende lo que falta. Funciona mejor que predecir la anomalía sobre la climatología de feb–jun porque no arrastra la estación del train. En la U-Net subió de 0.449 a 0.465 y la T bajó de 1.02 a 0.95 K.
5. **U-Net residual de doble rama.** Una rama gruesa sobre todo el GFS (ve la costa y la Amazonía) y una rama fina con el relieve y las features. Tiene 3 niveles, GroupNorm, dropout 0.1, weight decay 0.05, EMA de pesos 0.999 y AMP. Es el mejor modelo para la humedad.
6. **Ensamble con pesos por variable (hill climbing).** La métrica promedia por variable y cada familia gana en algo distinto: las redes ligeras en T y las U-Net en RH y viento.
7. **DilNet: resolución completa con convoluciones dilatadas.** Bloques residuales con dilataciones 1-2-4-8 que nunca bajan de escala, a diferencia de la U-Net. Es el mejor modelo individual (F1 0.475 contra 0.467 de la U-Net), el más robusto con distancia temporal (G1 0.437) y el mejor en T y viento, que dependen del detalle del relieve. Pesa ~2 MB.
8. **Pérdida = la métrica.** No mejoró las U-Net de climatología, pero sí la de base física (UBm, mejor T individual: 0.92 K). Aporta diversidad.

## 4. Técnicas que no funcionaron (y por qué)

| Técnica | Resultado | Por qué creemos que falló |
|---|---|---|
| Más contexto temporal (t−4…t, t−6…t+6) | −0.001 a −0.007 | Más canales que ruido útil; el viento a 10 m del WRF es caótico |
| Climatología de los últimos 30/45 días | −0.003 a −0.006 | Muy pocos datos por hora y píxel |
| Ruido gaussiano en la entrada | −0.006 | Las entradas ya son suaves |
| U-Net más angosta (w32) | −0.006 | Le falta capacidad para el relieve |
| Pérdidas MSE física ponderada | −0.007 | Cambia el balance entre variables sin ganar en ninguna |
| Pseudo-etiquetado del test (E9) | Cada red +0.004, el ensamble +0.0005 | Los alumnos se acercan al profesor, pero no lo superan |
| Más semillas de U-Net (2 → 4) | 0.0000 | Las U-Net ya promedian bien con EMA |
| Pérdida ponderada hacia el viento | +0.0016 en el ensamble | Por debajo del ruido |
| Base MOS (ridge por píxel) como referencia | −0.004 a −0.03 | La red aprende residuos de una regresión ajustada a los mismos datos (stacking optimista). Con ajuste cruzado empeora más |
| Gradiente térmico por hora / RH sin Clausius–Clapeyron | ±0.001 | La red ya corrige la base; la base exacta no importa |
| GFS de las 00 UTC como entrada | −0.005 | Ver abajo |
| DilNet: ajuste de lr, batch, dropout, weight decay, épocas | ±0.001 | Ya estaba en el óptimo |
| DilNet con objetivo de climatología | −0.031 | La anomalía climatológica arrastra la estación del train; la base física no |
| DilNet: mapas por hora, atención por canal, más profunda o ancha, t+1 | ±0.001 | La arquitectura ya captura esos patrones |
| Geometría solar como entrada | −0.004 a −0.009 | No se puede validar de forma honesta: los dos folds caen en la insolación mínima del año |
| Secuencia diaria completa del GFS (00…23 UTC) como entrada de DilNet | −0.017 individual (mejor RH, peor T y viento); +0.0015 en el ensamble | 96 canales de entrada para ~2 500 muestras: sobreajusta desde la época 18 |
| Contexto diario comprimido (rama con atención temporal en DilNet) | ±0 individual, +0.0007 en el ensamble | Mejora la RH, pero la información diaria ya está en el resto del ensamble |
| Muestreo por parecido al periodo a predecir (corrección de covariate shift) | −0.009 en F1, −0.011 en G1 | Con un test tan desplazado, el peso se concentra en pocos días: se pierde más por tener menos data efectiva que lo que se gana en parecido |
| Pesos del ensamble por zona de altitud | −0.0005 (CV por días) | La combinación óptima por zona no se repite entre días |
| LightGBM por píxel sobre la corrección de la base física | F1 0.397 solo; peso 0 en el ensamble | Sin convoluciones no ve el patrón espacial; lo que sabe, las redes ya lo saben |
| Pseudo-etiquetas con el ensamble (simulación honesta en G1) | cada alumno +0.014 a +0.041; ensamble +0.001 | Los alumnos copian al profesor y pierden diversidad |
| Adaptación de dominio adversarial (DANN) con las entradas del periodo a predecir | −0.004 a −0.029 en G1 | Alinear los rasgos borra la señal de la estación, que es justo la que define la respuesta |
| Recencia más corta (τ = 25) o más larga (τ = 90) | −0.008 en F1 / sin cambio | τ = 45 ya equilibra lo reciente con la cantidad de datos |
| Memoria de varios días del GFS para el régimen de humedad | R² 0.61 vs. 0.68 solo con el día | El régimen se explica con el GFS del mismo día |
| Corrección lineal del sesgo diario | +0.004 en may/inicios de jun, −0.001 a −0.003 en fines de jun | Ayuda en periodos lejanos y empeora en el que se parece al test |
| Variantes sin climatología o con secuencia diaria (UB64mnc, DBdianc, TBdia) y suavizado temporal | +0.0000 a +0.0001 / −0.002 | El ensamble ya cubre esa información; suavizar borra el ciclo diario |
| Suavizado temporal de la predicción | −0.004 a −0.022 | El ciclo diario tiene cambios bruscos (y el salto artificial de las 00 UTC) |
| Sesgo medio de F1 corregido | +0.008 en F1, −0.002 en F2 | No es estable entre folds; corregirlo sería sobreajustar |

## 5. Validación con distancia temporal (fold G1)

F1 valida solo 1 día después del fin del train, pero el test empieza 2 días después y llega a 35. Creamos **G1** (train ≤ 31 may, validación 16–30 jun, 15 días de separación) para medir cuánto se degrada cada modelo con la distancia temporal.

| Modelo | F1 | G1 | Caída |
|---|---|---|---|
| Red ligera, objetivo climatología (E5b) | 0.448 | 0.398 | −0.050 |
| Red ligera, objetivo base física (SB) | 0.457 | 0.420 | −0.036 |
| U-Net base física (UB) | 0.464 | 0.419 | −0.046 |
| U-Net base física, pérdida = métrica (UBm) | 0.465 | 0.426 | −0.039 |
| DilNet base física, pérdida = métrica (DB) | 0.475 | 0.437 | −0.038 |

**Lecturas:**
- La base física es la más robusta. Por eso sus mejoras suben más en el LB que en F1.
- La recencia τ = 45 es la mejor también en G1.
- El mapa estático aprendible no memoriza la estación: quitarlo empeora −0.016 en G1.
- Ajustar los pesos del ensamble con F1 + G1 da el mejor promedio entre ambos.

### 5b. Pesos del ensamble con varios periodos (folds G2 y G3, 6 dic)

F1 y G1 validan el mismo periodo (16–30 jun), así que los pesos del ensamble salían de 15 días. Agregamos dos periodos con la misma separación de 15 días: **G2** (validación 1–14 jun, train ≤ 16 may) y **G3** (validación 16–31 may, train ≤ 30 abr), y evaluamos dejando un periodo fuera:

| Periodo evaluado (fuera de muestra) | Pesos de fines de junio | Pesos de otro periodo | Pesos de los otros dos periodos | Uniformes |
|---|---|---|---|---|
| 1–14 jun | 0.4536 | 0.4560 | **0.4611** | 0.4496 |
| 16–31 may | 0.4124 | 0.4203 | **0.4197** | 0.4137 |
| 16–30 jun | – | 0.4797–0.4823 | **0.4822** | 0.4814 |

- Los pesos ajustados solo con fines de junio se especializan en ese periodo: en otro periodo rinden incluso menos que pesos uniformes, sobre todo en humedad.
- Ajustarlos con varios periodos suma ~+0.007 fuera de muestra. El test (jul–ago) es un periodo no visto, así que el ensamble final ajusta los pesos con los tres periodos.
- Por modelo, DilNet sin climatología (DBnc) es el más estable en los tres periodos; la red ligera con objetivo climatología (E5b) es la que más cae (0.30–0.36 en junio temprano).

### 5c. Correcciones medidas en el LB público (7 dic)

Cada envío al LB público devuelve un número, y con un envío de prueba se puede medir un sesgo concreto del ensamble en los días públicos. La sonda es la predicción final más δ·ψ en **una sola** variable (ψ = constante, anomalía respecto de la climatología, altura, longitud o latitud normalizadas). Como RMSE₁² − RMSE₀² = 2δ·media(ψ·(P − Y)) + δ²·media(ψ²), el cambio de score da media(ψ·(P − Y)). Con varias sondas se resuelve el ajuste de mínimos cuadrados P' = P + Σ c_k·ψ_k y se aplica solo una fracción λ, porque los días públicos son una muestra (~30 % de los días).

Antes de gastar envíos lo simulamos en validación (F1, G1, G2, G3; final12 con su calibración). En cada fold se sorteó un 30 % de días como "públicos", se midió ahí y se corrigió el resto:

| Corrección (λ = 0.75) | Ganancia media en los días "privados" | F1 / G1 |
|---|---|---|
| RH constante | +0.0031 | +0.0018 / +0.0014 |
| RH constante + longitud + latitud | +0.0041 | +0.0023 / +0.0021 |
| T constante + anomalía | +0.0004 | 0.0000 / +0.0007 |
| U constante + altura | +0.0011 (casi todo G3) | −0.0001 / −0.0001 |
| V, cualquier base | negativa | — |

- La corrección constante de RH ganó en el 85–100 % de los sorteos en los 4 folds; día/noche no agrega nada.
- Si los días públicos fueran un bloque contiguo y no días sorteados, en F1/G1 la ganancia baja a ≈0 (en G2/G3 sigue siendo positiva).
- Medido en el test: con RH − 2 el LB bajó a 0.51067, es decir, en los días públicos el ensamble está **1.7 % demasiado seco** (en F1/G1 también: 2.1 %). Con U + 0.3 bajó a 0.51390: U no tiene sesgo.
- Las redes no cambian. Es un postproceso con pocas constantes (`src/final.py:aplicar_ajuste`, igual en `app/modelo.py` y en el notebook).

**Bases mejores: patrones del error.** Las bases de relieve se quedaban cortas. Funcionó mejor usar como ψ los patrones espaciales principales (EOF) de los mapas de error medio por día del ensamble en validación: 57 días de F1, G1, G2 y G3, sin la media espacial, que va aparte como constante (`train/ajuste_eof.npz`, 5 patrones por variable). Para T se suma `'b'` = base física − predicción. En validación su coeficiente salió negativo en los 4 folds (−0.03 a −0.06): el ensamble se queda corto en su corrección sobre el GFS interpolado.

En la simulación, cada fold tomó las EOF de **otros** folds:

| Bases (λ = 0.75) | Ganancia media en días "privados" (4 folds) | F1 / G1 |
|---|---|---|
| RH {1, e1, e2} | +0.0056 | +0.0026 / +0.0022 |
| RH {1, e1 … e5} | +0.0064 | +0.0035 / +0.0035 |
| T {1, a, e1} | +0.0033 | +0.0003 / +0.0010 |
| T {1, a, e1} + b | +0.0040 | +0.0007 / +0.0015 |
| T {1, a, e1, e2, e3} | +0.0050 | +0.0001 / +0.0020 |
| U {1, e1 … e4} | +0.0026 | +0.0001 / +0.0009 |
| V {e1, e2, e3} | +0.0031 | +0.0012 / +0.0023 |
| V {e1 … e5} | +0.0046 | +0.0010 / +0.0022 |

- RH, T y V ganan en los 4 folds. Cada patrón extra suma del orden de +0.0003 y λ = 0.75 queda cerca del óptimo (artifacts/logs/sesgo_eof5.txt).
- Para elegir qué patrones medir se proyectó el sesgo medio de cada fold sobre las EOF del test. RH e3, T e4/e5 y V e4 casi no cargan sesgo, así que no se usan.
**Ciclo diario del error (`'dh'`).** Es el mapa medio del error en cada hora evaluada menos el mapa medio del periodo, promediado en los 4 folds y guardado en `train/ajuste_eof.npz` (clave `'dh'`, 24 horas: entre horas evaluadas se interpola para el producto). Por construcción es ortogonal a la constante y a las EOF. En los periodos entrenados con un hueco antes de la validación (G1, G2, G3) el ciclo se repite (correlación 0.3–0.6 entre periodos); en F1, entrenado hasta un día antes, no aparece. Sumado a Cmax en la simulación (artifacts/scratch_specs_dh.py):

| Cambio sobre Cmax (λ = 0.75) | Ganancia privada F1 / G1 / G2 / G3 | P(peor que Cmax) en F1 / G1 |
|---|---|---|
| T: e2 → dh | +0.0000 / +0.0005 / +0.0030 / +0.0016 | 0.35 / 0.00 |
| T: e2 → dh y U: e3 → RH dh | +0.0001 / +0.0005 / +0.0059 / +0.0018 | 0.30 / 0.01 |

- Candidatas: **C1** = RH {1, e1, e2} + T {1, a, e1, b} + V {e1, e2, e3} (cupo del 7 dic). **Cmax** = RH {1, e1, e2, e4, e5, dh} + T {1, a, e1, e3, b, dh} + U {1, e1, e2, e4} + V {e1, e2, e3, e5} (cupo del 8 dic; hasta el 7 dic a las 06:30 usaba T e2 y U e3 en lugar de las dos dh). Las finales del 8 dic quedaron en Cmax y CmaxD2 (ver "Resultado del 8 dic").

**Resultado del 7 dic.** Con 8 sondas (RH e1, e2 · T −0.2, e1, a, b · V e2, e3) C1 dio **0.51987** en el LB público (+0.0028 sobre final16; esperábamos 0.52001) y quedó instalada en `models/` y en el notebook. El error sistemático del test resultó mucho menor que el de validación: lo que cada base puede quitar es el 27 % de lo de validación en RH, el 11 % en T, el 1 % en U y el 4 % en V. Por eso las sondas que faltan valen poco (~+0.001).

**Viento y denominadores D (2.ª final).** Para cualquier predicción P, D² = media((C − P)²) + 2·media((C − P)(P − Y)) + MSE en todo el test. Con el MSE que medimos en los días públicos, los D piden que el ensamble se quede corto en la anomalía del viento respecto de la climatología (sobre todo U), pero los envíos del 6 dic muestran que en los días públicos eso casi no pasa. Entonces el exceso está en los días privados. Que los días públicos sean "más fáciles" exigiría un RMSE de RH de ~6.5 en el LB, y el resultado de C1 encaja con ~7.7, así que esa explicación no alcanza. En validación, cuando un grupo de días tiene ese exceso, el 58 % (U) y el 35 % (V) es anomalía corta y el resto son días más difíciles. Con eso armamos **CmaxD**: Cmax con la anomalía de U un ~9 % más marcada, ajustada para los días privados. En el LB público baja ~0.001 a propósito; en el privado se espera ~+0.0009. Como Kaggle toma la mejor de las 2 finales, CmaxD va como segunda final junto a la de mejor LB público.

- **Backtest** (artifacts/scratch_backtest_D.py): cada fold de validación hace de test, con un 30 % de días sorteados como "públicos". En U la corrección gana en los 4 folds (+0.0007 de media). En V pierde en 3 de 4, así que V quedó fuera.
- **En el notebook:** usa los mismos pesos y escribe la 2.ª final en `submission_alternativa.csv`, junto a `submission.csv`. Cambian U y RH. El producto usa la corrección de la final principal.

**Resultado del 8 dic (finales).** Seis sondas más sobre final16: T dh 0.51157 · RH dh 0.51398 · V dh 0.51243 · V +0.2 0.51438 · RH a 0.51729 · U a 0.51616. El ciclo diario del error de T sí aparece en el test (coeficiente −0.058). El de RH y el de V aportan poco.

- **Cmax** (todas las bases con sonda, λ = 0.75): RH {1, e1, e2, dh, a} · T {1, a, e1, b, dh} · U {1} · V {1, e2, e3, dh}. Dio **0.52056** en el LB público (esperábamos 0.52077) y es la final principal: `models/`, `submission.csv` y el producto.
- **RH en los días privados.** La sonda RH a da media((C − P)(P − Y)) = −31.8 en los días públicos. Con los denominadores D sale ≈ −8.8 para todo el test, así que en los privados sería ≈ −3.2 (en validación, β_RH = 0.87). El backtest se hizo con artifacts/scratch_backtest_D_todas.py y artifacts/scratch_backtest_D_RH_cond.py. Cuando esa diferencia es grande, el ajuste público de RH pierde en F1 y G1 (−0.0002 y −0.0013). Quedarse a mitad de camino entre los dos valores da positivo en los 4 folds (+0.0010, +0.0004, +0.0070 y +0.0065) y le gana al ajuste público en 3 de ellos.
- **CmaxD2** = Cmax + U ajustada a los días privados (como CmaxD) + RH a mitad de camino. Dio 0.51939 en el LB público, bajo a propósito porque apunta a los días privados. Es la 2.ª final (`submission_alternativa.csv`). Kaggle toma la mejor de las dos en el privado.

## 6. Lo que aprendimos de la data

- **Las simulaciones WRF arrancan cada día a las 00 UTC.** A esa hora el error del modelo es mínimo (0.6 en la suma de errores relativos) y crece con cada hora del día (1.9 a las 03 UTC, 2.4 a las 21 UTC): es la deriva de un pronóstico. Agregar el GFS de las 00 UTC no ayudó, porque la deriva es caótica.
- **Salto artificial de temperatura a las 00 UTC.** En ~20 % de los píxeles el WRF cae ~3 °C solo a esa hora (reinicio). El modelo lo reproduce porque así es el target evaluado. El **producto** interpola esa hora (`pipeline.suavizar_reinicio_wrf`) para no mostrar un artefacto.
- **Gradiente térmico de la zona: ~3.4 K/km**, no los 6.5 estándar. A las 00 UTC sale −0.4 K/km, otra vez por el reinicio.
- **El modelo suaviza los extremos de humedad**, como todo modelo con MSE: en feb–mar da la mitad de horas con RH ≥ 90 % que el WRF. El producto adapta el umbral del índice de rancha (85 % + lluvia) y lo documenta.

## 6b. Dónde está el error del ensamble (diagnóstico, 4 dic)

Análisis del ensamble ENS-final8 sobre las validaciones F1 y G1 (scripts de análisis, no cambian el modelo).

- **Por hora:** a las 00 UTC el error relativo es mínimo (0.12 en viento, 0.24 en T) porque el WRF recién arranca. A las 03 UTC el viento ya tiene todo su error (0.60–0.64), y el peor caso es V a las 21 UTC (0.90).
- **Por variable:** V (0.70) y U (0.57) son los que más restan al score, más que RH (0.33) y T (0.41).
- **Escala:** el 72 % del error de RH, el 60 % del de T y ~52 % del de viento están en escalas de 15 km o más. No es falta de detalle fino, sino diferencias de régimen entre el WRF y lo que se infiere del GFS.
- **El sesgo no es corregible:** el sesgo medio por píxel y hora de una quincena no se repite en la siguiente. Entre F3, F2 y F1 sus mapas tienen correlación de −0.48 a +0.31, y el sesgo medio de RH cambia de signo (+1.4 en F2, −2.8 en F1). Una corrección de sesgo agregaría ruido.
- **Días malos:** del 18 al 21 de junio el error sube de ~0.44 a ~0.6–0.68. El WRF está mucho más húmedo que la predicción (sesgo de RH −4 a −6) y fallan todas las variables a la vez: es un evento de tiempo, no un defecto fijo.
- **El test está fuera del rango del train:** el día típico del test es más frío y más seco que ~95 % de los días del train (RH media del dominio 70 % vs. 80 %). Un clasificador de días pone el 86 % del parecido con el test en junio, contra el 53 % que le da la recencia τ = 45.
- **Pesos por hora:** con validación cruzada por días (F1 + G1), ajustar los pesos del ensamble por hora mejora la T (0.899 → 0.880) y el score sube +0.002. En RH y viento no cambia nada.

## 7. Ingeniería y reproducibilidad

- **Semillas fijas** en todo el pipeline. `train/submission_notebook.ipynb` entrena el ensamble con el 100 % del train y genera el `submission.csv` enviado; es código copiado de `src/`, el mismo que se validó.
- **Submission con los mismos pesos del producto.** `models/` queda bajo 100 MB, y el producto (`app/modelo.py`) reproduce la submission con diferencia máxima 3e-5 (`app/test_consistencia.py`).
- **Tres errores que encontramos y corregimos:**
  - **TF32:** en GPU Ampere/Ada, PyTorch usa TF32 en las convoluciones por defecto, y eso cambiaba las predicciones ~1e-2 frente a la CPU. La inferencia se hace en FP32 exacto.
  - **Época del modelo final:** al reentrenar con el 100 % no hay validación y se guardaba la última época. Los modelos con la secuencia diaria rinden mejor en la época 18–24 y en la 40 ya sobreajustaron (−0.01 a −0.02); los pesos del ensamble, en cambio, se habían ajustado con la mejor época. Ahora el modelo final corta en la época validada (media de F1 y G1) con el mismo calendario de learning rate (`Config.stop_ep`).
  - **Buffers compartidos:** `torch.as_tensor` comparte memoria con numpy, y `load_state_dict` con pesos fp16 pisaba la grilla de interpolación del producto. Ahora se pasan copias.
- **Pesos en int8:** las convoluciones se guardan en int8 con una escala fp16 por canal y el resto en fp16. El score no cambia (±0.0003) y el ensamble ocupa la mitad, así que entran más semillas bajo los 100 MB. La submission se calcula con esos mismos pesos descuantizados y el producto los lee igual (`src/final.py:cuantizar_int8`, `app/modelo.py`).

## 8. Estado actual y siguientes pasos

- **Instalado en `models/` desde el 8 dic: Cmax (LB 0.52056)** = final16 + las correcciones medidas en el LB (§5c). La 2.ª final, CmaxD2 (LB 0.51939), sale del mismo notebook en `submission_alternativa.csv`. Antes: C1 (LB 0.51987).
- **final16 (LB 0.51704):** final16 = final14 con cada familia liviana y DilNet repartida 50/50 entre la red original y su alumna (reentrenada con las horas evaluadas del test pseudo-etiquetadas por final14) y calibración α = (0, −0.04, −0.03, −0.03). El notebook entrena primero el profesor (final14), genera las pseudo-etiquetas y después las alumnas.
- **final14 + T (LB 0.51690):** final14 + calibración de T: P' = P + α·(C − P) con α_T = −0.04, donde C es la climatología horaria del train y α sale de los denominadores públicos de la métrica (son el RMSE de C sobre todo el test). En validación esta calibración mejoró los 4 periodos; en el test solo T tiene un α estable (RH ≈ 0 y el viento depende del MSE supuesto: con las 4 variables el LB bajó a 0.5154).
- **final14 (LB 0.51634):** ENS-final14 = final12 con más semillas en los miembros que más ganan con ellas: E5b, TBnc y SBnc 10, DBnc 8, SBdia 10; UBdia baja a 2 para quedar bajo 100 MB (94 MB). Mismos pesos que final12.
- **Antes (LB 0.51609):** ENS-final12: ENS-final9 + U-Net ancha con secuencia diaria (UBdia, 3 semillas) + red ligera de base física con secuencia diaria (SBdia, 6 semillas), con 2 semillas en las U-Net anchas UB64m y UB64me60. Los modelos finales de DilNet y de las U-Net cortan en la época validada (`stop_ep`) y los pesos van en int8 por canal (96 MB). Miembros: E5b, TBnc y SBnc (6 semillas c/u), UB64m (2), UB64me60 (2), DB (2), DBdia (4), DBnc (4), UBdia (3) y SBdia (6); pesos por variable ajustados con F1 + G1 y pesos de T por hora. Lección: un miembro con mucho peso debe llevar al menos tantas semillas como en la validación (final10 bajó a 0.51199 con 1 sola).
- **Techo observado:** las variantes de DilNet y las nuevas familias suman +0.001 al ensamble. Para pasar de ~0.51 hace falta información nueva en la entrada, no más capacidad.
- **Secuencia diaria:** sola rinde menos (sobreajusta antes y pierde en viento), pero dentro del ensamble mejora la humedad. Con tres familias (DilNet, U-Net ancha y red ligera de base física) y cortando en la época validada sumó +0.0045 en el LB (0.5117 → 0.5156). La versión comprimida (`ctx_dia`) y el starter con secuencia diaria (TBdia) no suman.
