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
| B2 | starter reproducido (StarterNet w64, 25 ép, OneCycle 2e-3, anomalía vs. clim) | 0.4363 (s0) · media 3s 0.4353 | 0.334 | 9.96 / 0.966 / 1.697 / 1.588 | 22 | 0.4734 (F2 0.4544 · F3 0.5306, medias 3s) | pendiente | **ancla**. 1.1 s/época en RTX 4050 |
