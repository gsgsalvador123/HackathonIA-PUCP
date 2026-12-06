# Experimentos

- **Oficial**: `official_score` con denominadores fijos (25.360, 2.0652, 2.6776, 2.0876), solo horas 00, 03, …, 21 UTC del periodo de validación.
- **Rel**: score relativo a la climatología horaria del train del fold, en las mismas horas.
- **Folds**: F1 = val 16–30 jun, train < 15 jun · F2 = val 1–14 jun · F3 = val 16–31 may (1 día de separación).
- **Regla de decisión**: se acepta si F1 sube ≥ 0.003 y el promedio F1–F3 no baja.
- Comandos: `python -m src.train --exp <ID> --fold F1 --seed 0` · `python -m src.baselines --fold F1`.

**Ruido por semilla (B2, 3 semillas):** F1 0.4348–0.4363 (±0.001) · F2 0.448–0.460 (±0.006) · F3 0.530–0.532. Decidir con la media de 2–3 semillas (cada corrida del starter tarda ~30 s).

| id | cambio (una idea) | F1 oficial | F1 rel | RMSE RH / T / U / V | mejor ép | prom F1–F3 | LB público | nota |
|---|---|---|---|---|---|---|---|---|
| B0 | climatología horaria (train del fold) | 0.1524 | 0.000 | 16.92 / 2.033 / 2.218 / 1.901 | – | – | (0.000 sample) | piso. La escala local está ~+0.15 sobre el LB |
| B1 | base física: GFS bilineal + T − γ·dz (γ=3.39 K/km) + RH por Clausius-Clapeyron | −0.0941 | −0.255 | 15.49 / 3.314 / 2.481 / 2.577 | – | – | – | peor que la climatología. Sin CC: −0.0900 (RH 15.07). Solo interpolado: −0.1325 |
| B3 | ridge por píxel (MOS): GFS interp. 3 h + clim[h] + armónicos de la hora | 0.3838 | 0.272 | 10.95 / 1.084 / 1.836 / 1.717 | – | – | – | piso estadístico fuerte; candidato a diversidad del ensamble |
| B2 | starter reproducido (StarterNet w64, 25 ép, OneCycle 2e-3, anomalía vs. clim) | 0.4363 (s0) · media 3s 0.4353 | 0.334 | 9.96 / 0.966 / 1.697 / 1.588 | 22 | 0.4734 (F2 0.4544 · F3 0.5306, medias 3s) | **0.42838** | **ancla**. Calibración: LB ≈ F1 − 0.008. 1.1 s/época en RTX 4050 |
| E1a | B2 + relieve completo (dz, pendiente, orientación, TPI 3/5/15, lat, lon) | 0.4388 (media 3s) | 0.338 | 9.78 / 0.974 / 1.685 / 1.582 | 22–25 | – | – | +0.0035 |
| E1b | E1a + clim[h] y base física como inputs finos | **0.4427** (media 3s) | 0.342 | 9.79 / 0.960 / 1.677 / 1.570 | 22–25 | – | – | +0.0074. Mejor de E1 |
| E1c | E1b + GFS de la ventana interpolado (12 canales) | 0.4419 (media 3s) | 0.341 | 9.82 / 0.959 / 1.676 / 1.576 | 22–25 | – | – | neutro respecto de E1b. La red del starter no aprovecha más inputs |
| S1c30 / S1c45 | E1b + climatología solo de los últimos 30/45 días | 0.4399 / 0.4364 (3s) | – | – | – | – | – | empeora |
| S1r20 | E1b + muestreo por recencia τ=20 días | 0.4366 (3s) | – | – | – | – | – | empeora (muy pocos datos efectivos) |
| **S1r45** | E1b + muestreo por recencia τ=45 días | **0.4461** (media 10s) | 0.346 | 9.60 / 0.957 / 1.662 / 1.572 | 17–23 | **0.4806** (F2 0.4569 · F3 0.5387; E1b: 0.4784) | – | aceptado. **Promedio de semillas**: 1→0.447, 3→0.461, 5→0.464, 7→0.466, 10→0.466 |
| E2 | U-Net residual doble rama (w48, 5.7M), inputs E1c, 60 ép cosine, EMA, AMP | 0.4490 (s0) | 0.353 | 9.05 / 1.021 / 1.649 / 1.538 | 39 | – | – | +0.014 vs. B2: pasa la puerta. Sobreajusta (loss train 0.07; val cae después de la ép 39). T empeora vs. starter. 6.5 s/ép |
| E2r0 | E2 con 40 ép | 0.4456 (2s) | – | 9.16 / 1.014 / 1.660 / 1.555 | 38–40 | – | – | ruido por semilla de la U-Net ±0.004 |
| E2r1 | E2r0 + dropout 0.1 + wd 0.05 | **0.4493** (2s) · 0.4578 promedio 2s | 0.353 | 9.04 / 1.024 / 1.639 / 1.542 | 40 | – | – | mejor U-Net. T sigue peor que el starter |
| E2r3 | E2r1 + ruido gaussiano 0.1 en el GFS | 0.4436 (2s) | – | – | 40 | – | – | empeora |
| U1 | E2r1 + recencia τ=45 | 0.4437 (2s) | – | 8.90 / 1.043 / 1.670 / 1.557 | 38 | – | – | en la U-Net la recencia no ayuda |
| U1w32 / U1d2 | U1 con w32 / con dropout 0.2 + wd 0.1 | 0.4395 / 0.4454 (2s) | – | U1d2: 8.82 / 1.035 / 1.665 / 1.561 | 40 | – | – | U1d2 tiene el mejor RH individual; útil en el ensamble |
| E3a | U1 + pérdida MSE física ponderada por 1/D² | 0.4428 (2s) | – | 8.87 / 1.059 / 1.667 / 1.552 | 37 | – | – | no mejora |
| E3b | U1 + pérdida = la métrica por batch | 0.4421 (2s) | – | 8.91 / 1.060 / 1.671 / 1.551 | 36 | – | – | no mejora sola (ruido alto); aporta diversidad |
| E5a | S1r45 + lags t−4…t | 0.4432 (3s) | – | 9.62 / 0.977 / 1.658 / 1.577 | 22 | – | – | más pasado no ayuda |
| **E5b** | S1r45 + t+1 (lags t−2…t+1) | 0.4479 (10s) · **0.4688 promedio 10s** | – | 9.55 / 0.947 / 1.663 / 1.570 | 17–23 | – | – | +0.003 vs. S1r45 con 10s. Usa la hora siguiente del GFS (disponible en test y en el pronóstico del producto) |
| E5c / E5d / E5e | t+2 / t−4…t+3 / t−6…t+6 | 0.4460 / 0.4409 / 0.4434 (3s) | – | – | – | – | – | más contexto empeora |
| S1w128 / S1e40 | S1r45 con w128 / con 40 ép | 0.4484 (4s) / 0.4441 (3s) | – | – | – | – | – | S1w128 aporta diversidad |
| ENS-b | hill climbing por variable en F1: S1r45, E5b, E2r1, U1d2, E3b, S1w128, S1e40 (promedio de semillas) | **0.4800** | – | 8.53 / 0.907 / 1.579 / 1.492 | – | – | – | RH de las U-Net, T de E5b. Pesos ajustados en F1 (algo optimista) |
| V1 / V2 / V3 | E5b con pérdida ponderada (RH,T,U,V) = (0.5,0.5,1.5,1.5) / (0.25,0.25,1.75,1.75) / solo viento (0,0,1,1) | 0.4417 / 0.4313 / especialista (3s) | – | V3: U 1.635, V 1.561 (1 semilla) | 12–24 | – | – | el especialista mejora U ~0.03 m/s por modelo |
| ENS-c | ENS-final + V2 + V3 | 0.4818 | – | 8.51 / 0.907 / 1.568 / 1.487 | – | – | – | +0.0016 vs. ENS-final: dentro del ruido, no se adopta |
| **ENS-final** | hill climbing por variable en F1: E5b (10s), S1w128 (4s), E2r1, U1d2, E3b (2s c/u) | **0.4802** | – | 8.51 / 0.907 / 1.579 / 1.492 | – | – | **0.49101** | notebook final (100 % del train; U-Net 2 semillas por tamaño, pesos fp16; inferencia FP32 sin TF32). Consistencia app 6.1e-5 |
| R30 / R90 | E5b con recencia τ=30 / τ=90 | 0.4441 / 0.4478 (3s) | – | – | – | – | – | τ=45 sigue siendo lo mejor |
| TB | E5b con objetivo = residuo sobre la base física (E4b) | 0.4476 (3s) | – | 9.31 / 0.991 / 1.643 / 1.562 | 16–24 | – | – | mismo score individual pero perfil distinto: aporta diversidad |
| E2r60 | E2r1 con 60 épocas | 0.4497 (2s) | – | – | 42 | – | – | igual que 40 ép |
| **ENS-final2** | ENS-final + TB (10s) | **0.4830** | – | 8.51 / 0.893 / 1.571 / 1.489 | – | – | **0.49500** | +0.0028 en F1 y +0.004 en LB: la base física generaliza mejor al cambio de estación. models/ = 90 MB |
| SB | S1w128 con objetivo = base física | 0.4566 (4s) | – | 9.13 / 0.953 / 1.625 / 1.556 | 17–24 | – | – | +0.008 vs. S1w128 |
| **UB** | U-Net E2r1 con objetivo = base física | **0.4648** (2s) | – | 8.72 / 0.946 / 1.611 / 1.540 | 40 | – | – | **+0.0155 vs. E2r1**: mejor modelo individual. T baja de 1.02 a 0.95 |
| UBd | U-Net U1d2 con objetivo = base física | 0.4557 (2s) | – | 8.87 / 0.953 / 1.658 / 1.560 | 40 | – | – | +0.010 vs. U1d2 |
| ENS-base | ENS-final2 + SB + UB + UBd | 0.4917 | – | 8.36 / 0.865 / 1.545 / 1.478 | – | – | – | +0.0087; supera el límite de 100 MB |
| **ENS-final3** | E5b, TB, SB, S1w128 (10s c/u), UB, UBd (2s c/u) | **0.4911** | – | – | – | – | **0.50436** | 80.6 MB. Casi igual que ENS-base con menos U-Net |
| UB (4s) | 2 semillas más de UB | 0.4640 (s2, s3) | – | – | 40 | – | – | ensamble con UB×4: 0.4911–0.4912, sin cambio |
| **UBm** | U-Net E3b (pérdida = métrica) con objetivo = base física | **0.4647** (2s) | – | 8.79 / 0.923 / 1.627 / 1.546 | 40 | – | – | mejor T individual (0.92) |
| **ENS-final4** | E5b, TB, SB, S1w128 (10s c/u), UB, UBm (2s c/u) | **0.4931** | – | 8.40 / 0.856 / 1.540 / 1.476 | – | – | **0.50670** | UBm reemplaza a UBd (mismo tamaño). **Ensamble actual de models/ y del producto** |
| TBm / SBm | TB / SB con pérdida = la métrica | 0.4555 / 0.4625 (3s) | – | – | 21–24 | – | – | +0.008 / +0.006 por modelo, pero el ensamble solo sube a 0.4937 (+0.0006): no se adopta |
| TM / TMc | E5b sobre base MOS (ridge por píxel; c = con climatología) | 0.4341 / 0.4419 (3s); con ajuste cruzado 0.4176 / 0.4252 | – | – | – | – | – | **peor**: residuos de una regresión ajustada a los mismos datos. Descartado |
| TB2 / TBh / TBh2 | base física sin Clausius-Clapeyron / con γ por hora / ambos | 0.4490 / 0.4477 / 0.4484 (3s) | – | – | – | – | – | dentro del ruido vs. TB 0.4477. γ por hora ≈3.5 K/km salvo 00 UTC (−0.4, reinicio WRF) |
| E5bi / TBi | + GFS de las 00 UTC del día (condición inicial del WRF) | 0.4401 / 0.4425 (3s) | – | – | – | – | – | peor: la deriva del WRF a lo largo del día es caótica |
| suavizado | promedio con la hora anterior y siguiente (post-proceso) | 0.4889 (w=0.8) vs. 0.4931 | – | – | – | – | – | peor en todas las variables |
| UBv / UBr / UB64 | U-Net base física con pérdida hacia el viento / recencia / w64 | 0.4619 / 0.4574 / **0.4670** (2s) | – | UB64: 8.71 / 0.933 / 1.610 / 1.536 | 40 | – | – | ensamble +0.001 c/u (0.4948 con las 3). Todas alcanzan su mejor época en la 40 |
| UB64m / UB64e60 / UB64me60 | U-Net w64: pérdida = métrica / 60 épocas / ambas | 0.4644 / 0.4675 / 0.4648 (2s) | – | – | 40–44 | – | – | más épocas no ayudan (mejor época 42–44 de 60). Aportan diversidad |
| TBd / E5bd | + punto de rocío y velocidad del viento del GFS | 0.4467 / 0.4455 (3s) | – | – | – | – | – | ruido; las redes ya los derivan |
| **G1 (fold nuevo)** | train ≤ 31 may, val 16–30 jun (15 días de separación, como el test) | E5b 0.398 · S1w128 0.398 · TB 0.408 · SB 0.420 · UB 0.419 | – | – | – | – | – | **los de climatología caen −0.05 y los de base física −0.036 a −0.040**: la base física es más robusta al cambio de estación (explica que suba más en LB que en F1) |
| TBnc / SBnc | TB / SB sin la climatología como entrada | F1 0.4486 / 0.4571 · G1 0.4137 / 0.4189 | – | – | – | – | – | TBnc +0.006 en G1; SBnc igual. Entran al ensamble final |
| pesos F1+G1 | hill climbing sobre las OOF de F1 y G1 juntas | F1 0.4911 · G1 0.4591 (media 0.4751) | – | – | – | – | – | pesos solo-F1: media 0.4733; solo-G1: 0.4742 |
| ENS-grande | 10 miembros con peso (4 familias ligeras + 6 U-Net, 2s) | 0.4982 | – | 8.32 / 0.846 / 1.524 / 1.461 | – | – | – | ~242 MB: no entra en el repo |
| **ENS-final6** | E5b, S1w128, TBnc, SBnc (10s) + UBv, UB64m, UB64me60 (1s) | **0.4969** | – | 8.40 / 0.849 / 1.530 / 1.459 | – | – | **0.50778** | mejor subconjunto bajo 100 MB (84 MB). +0.004 en F1 pero solo +0.001 en LB: más miembros parecidos rinden poco |
| SBt0 / SBt20 / SBt90 | SB con recencia τ = 0 / 20 / 90 (vs. 45) | F1 0.4555 / 0.4504 / 0.4556 · G1 0.4171 / 0.4154 / 0.4159 | – | – | – | – | – | τ = 45 es el mejor en F1 (0.4565) y en G1 (0.4204): se mantiene |
| UBm en G1 | U-Net base física + pérdida = métrica | G1 0.4256 (2s) | – | – | 40 | – | – | la U-Net más robusta a la distancia temporal (UB: 0.4189) |
| TBns | TBnc sin el mapa estático aprendible | F1 0.4377 · G1 0.3973 (3s) | – | – | – | – | – | peor en ambos (−0.011 / −0.016): el mapa aprende efectos del terreno, no la estación |
| TBs / SBs | + geometría solar (cos cenit, iluminación de la ladera, insolación diaria) | F1 0.4441 / 0.4512 · G1 0.4043 / 0.4137 (3s) | – | – | – | – | – | peor en ambos. Los dos folds validan a fines de junio (insolación mínima del año, fuera del rango de su train): no se puede validar de forma honesta. Descartado |
| **DB (DilNet)** | red residual dilatada a resolución completa (w64, 12 bloques, dilataciones 1-2-4-8), base física, pérdida = métrica | **0.4748** (2s) | 0.380 | 9.24 / **0.885** / **1.578** / **1.500** | 36 | – | – | **mejor modelo individual** (U-Net: 0.4670). Mejor T y viento. ~1 M de parámetros, 2 MB en fp16. Ensamble: 0.4969 → 0.4989 |
| DBv | DilNet con pérdida orientada al viento | 0.4651 (2s) | – | 9.46 / 0.958 / 1.582 / **1.486** | 37–40 | – | – | mejor V, peor total |
| DBd / DBw | DilNet con 20 bloques / ancho 96 | 0.4749 / 0.4738 (2s) | – | – | 34–35 | – | – | igual que DB (0.4748), más lentas |
| DB en G1 | DilNet, fold con 15 días de separación | **0.4370** (2s) | – | 9.78 / 0.984 / 1.662 / 1.605 | 32–33 | – | – | **la más robusta** (UBm 0.4256, SB 0.4204): cae −0.038 |
| **ENS-final7** | ENS-final6 + DilNet (6s) | **0.4989** | – | 8.40 / 0.843 / 1.523 / 1.454 | – | – | **0.50956** | 97 MB. DilNet con el mayor peso en T, U y V |
| DBnc / DBmse | DilNet sin climatología como entrada / con MSE | F1 0.4741 / 0.4662 · DBnc G1 0.4359 (2s) | – | – | 33–36 | – | – | igual o peor que DB. En el ensamble: DBnc +0.0012, DBmse 0 |
| DB (4s) | 2 semillas más de DilNet en F1 | 0.4706 (s2, s3) | – | – | 34 | – | – | la media de 4 semillas: 0.4727 |
| DBf | DilNet con t+1 | 0.4725 (2s) | – | – | 35–36 | – | – | con DBnc: ensamble 0.4997 (+0.0012), bajo el umbral: no se envía |
| DBse | DilNet con atención por canal (squeeze-excitation) | 0.4695 (2s) | – | – | 34–36 | – | – | peor que DB |
| **ENS-final8** | ENS-final7 con pesos ajustados con F1 + G1 (más fiel al test, 2–35 días después del train) | F1 0.4972 · G1 0.4617 (media 0.4794; pesos solo-F1: 0.4782) | – | – | – | – | **0.51037** | **mejor envío**. Más peso a DilNet, a las redes de base física y a la U-Net ancha más robusta |
| ENS-final8 + DBnc / DBf | variantes de DilNet con pesos F1 + G1 | media F1-G1 0.4803 / 0.4800 (vs. 0.4794) | – | – | – | – | – | +0.0009: bajo el umbral, no se agregan. El ensamble está saturado con estas familias |
| DBh | DilNet + 4 mapas aprendibles por hora UTC | F1 0.4736 · G1 0.4368 (2s) | – | – | 33 | – | – | igual que DB (0.4748 / 0.4370) |
| DBe2 | DilNet con las horas evaluadas sobremuestreadas ×2 | F1 0.4731 · G1 0.4391 (2s) | – | – | 32–36 | – | – | dentro del ruido |
| Ajuste de DilNet (noche) | lr 2e-3 / 5e-4 · batch 16 · dropout 0 / 0.2 · wd 0.01 / 0.1 · 60 épocas (2s c/u, F1) | 0.4671 / 0.4733 · 0.4744 · 0.4687 / 0.4753 · 0.4747 / 0.4746 · 0.4741 | – | – | – | – | – | **todo dentro de ±0.001 de DB (0.4748)** salvo lr alto y sin dropout (peores). La configuración de DB ya es la óptima. Sumar 4 variantes al ensamble: +0.0009 (ruido) |
| DBclim | DilNet con objetivo = anomalía sobre la climatología | 0.4437 (2s) | – | 9.55 / 0.991 / 1.668 / 1.556 | 34–35 | – | – | **−0.031 vs. base física**: la prueba más clara de que la base física es la clave |
| DBb2 / DBbh | DilNet con base sin Clausius-Clapeyron / con γ por hora | 0.4739 / 0.4736 (2s) | – | – | 35–37 | – | – | ruido: la red corrige la base, su forma exacta no importa |
| DBlong | DilNet con contexto t−6…t+2 | 0.4732 (2s) | – | – | 33–36 | – | – | igual que DB: el contexto extra no aporta tampoco a resolución completa |
| DBdia | DilNet con la secuencia diaria completa del GFS (00…23 UTC del mismo día) como entrada, batch 16 | 0.4574 (2s) | 0.361 | 8.98 / 0.908 / 1.659 / 1.581 | 18 | – | – | peor que DB (0.4748) salvo en RH (8.98 vs. 9.24); la mejor época cae en la 18 de 40 → sobreajuste con 96 canales de entrada. Ensamble F1: 0.4985 → 0.5000 (+0.0015, RH 8.397 → 8.307), bajo el umbral |
| DBdia20 | DBdia con 20 épocas y dropout 0.2 | 0.4511 (2s) | 0.354 | 8.97 / 0.934 / 1.662 / 1.606 | 17–19 | – | – | regularizar no arregla T ni viento. Ensamble: 0.5000 (igual que DBdia); con ambos 0.5006 (+0.0021): bajo el umbral |
| DBctx | DilNet (t−2…t) + rama de contexto diario: codificador compartido para las 24 h del GFS y atención temporal según la hora objetivo (32 canales) | 0.4710 (2s) | 0.377 | 8.98 / 0.911 / 1.590 / 1.518 | 31–33 | – | – | ya no sobreajusta y mejora la RH (8.98 vs. 9.24 de DB), pero T y viento quedan algo peores: total igual a DB (media de 4 semillas 0.4727). Ensamble: +0.0007; con DBdia +0.0019. Bajo el umbral, no se envía |
| pesos por hora (CV por días) | hill climbing por variable y por hora UTC sobre las OOF de F1 + G1, validación cruzada de 5 grupos de días | 0.4794 vs. 0.4776 global (ENS-final8) | – | 8.845 / **0.880** / 1.562 / 1.512 | – | – | – | +0.002, todo en T (0.899 → 0.880). En RH empeora levemente: usar pesos por hora solo para T |
| pesos por zona de altitud (CV por días) | hill climbing por variable en 4 zonas de altitud (<2000, 2000–3500, 3500–4500, >4500 m), con y sin T por hora | 0.4771 / 0.4795 vs. 0.4776 / 0.4799 | – | – | – | – | – | no ayuda: la combinación por zona no generaliza entre días. Se descarta el stacking espacial |
| **ENS-final8-Th** (pesos de T por hora) | ENS-final8 con los pesos de T ajustados por hora UTC con todas las OOF de F1 + G1 | F1 0.4979 → 0.4994 · G1 0.4617 → 0.4650 | – | T 0.844 → 0.832 (F1), 0.930 → 0.902 (G1) | – | – | **0.51165** | dentro de la muestra; la CV por días da +0.002. Implementado en final.py, notebook y app/modelo.py |
| DBsim5 / DBsim10 | DilNet con muestreo por parecido al periodo a predecir (clasificador logístico de días con el GFS; mezcla 50 % / 100 % con la recencia) | F1 0.4660 (DBsim5, 2s) · G1 0.4230 (DBsim10, s0) | – | DBsim5 F1: 9.39 / 0.901 / 1.610 / 1.521 | 30–34 | – | – | **peor en todo** (DB: F1 0.4748, G1 s0 0.4340). Concentrar el peso en pocos días parecidos reduce la data efectiva más de lo que gana en parecido. Descartado |
| DBdia / DBctx en G1 | secuencia diaria cruda / contexto diario comprimido, fold con 15 días de separación | G1 0.4313 / 0.4233 (2s) | – | DBdia: 9.48 / 0.980 / 1.717 / 1.639 | 17–34 | – | – | individualmente peores que DB (0.4370) |
| ensamble + DBdia / + DBdia + DBnc | pesos F1 + G1 con T por hora | media F1–G1 0.4839 / 0.4845 (base 0.4823) | – | G1 RH 9.13 → 8.99 | – | – | – | DBdia aporta humedad en los dos folds (+0.0016); con DBnc +0.0022. DBctx no aporta (0.4826). Se reentrenan DBdia y DBnc con el 100 % |
| **ENS-final9-Th** | ENS-final8-Th + DBdia (4s) + DBnc (4s), pesos F1 + G1 con T por hora; menos semillas en miembros de poco peso (E5b 5, S1w128 5, TBnc 6, SBnc 6, DB 2) para quedar en 99.8 MB | media F1–G1 0.4845 | – | – | – | – | **0.51310** | mejor envío. La secuencia diaria mejora la humedad |
| ENS-u4 | ENS-final con 4 semillas por U-Net (s2, s3 nuevas) | 0.4797 | – | 8.55 / 0.907 / 1.579 / 1.493 | – | – | – | las semillas nuevas salieron ~0.006 peores (azar: E5b s0 se reproduce exacto, 0.4465). Más semillas de U-Net no ayudan |
| P1 / P2 (E9) | E5b + pseudo-etiquetas del val (profesor = promedio simple de los 5 miembros), peso 0.5 / 1.0 | 0.4564 / 0.4592 (3s) | – | P2: 8.97 / 0.954 / 1.636 / 1.537 | 22 | – | – | sube cada modelo (3s: 0.4631 → 0.4673) pero profesor + alumno = 0.4733 vs. profesor 0.4728: **no mejora el ensamble, no se adopta** |
| ENS-a | hill climbing por variable en F1: B3, S1r45 (3s), E1b, E2r1, E2r0 | **0.4733** | – | 8.76 / 0.930 / 1.593 / 1.496 | – | – | – | T sale de los modelos tipo starter, RH de la U-Net. Pesos ajustados en F1 (algo optimista) |
| S1r45 ×10 full | S1r45 reentrenado con el 100 % del train, 10 semillas, 25 ép | (F1 equivalente 10s: 0.4658) | – | – | 25 | – | **0.47943** | Esperaba ≈0.458: reentrenar con el 100 % (incluye fines de junio, lo más parecido al test) suma ~+0.014 sobre la calibración del ancla. Nueva regla: LB(full) ≈ F1(promedio semillas) + 0.014 |
