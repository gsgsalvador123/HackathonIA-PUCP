"""Pipeline: GFS (Open-Meteo) → modelo de downscaling → corrida (.npz) → riesgo por parcela.

Tareas (equivalen a las tareas programadas del worker en producción):
  fetch_gfs     : pronóstico GFS actual (con caché) o fechas pasadas, más lluvia de Open-Meteo
  downscale     : app/modelo.py:predecir() → Y_modelo; GFS interpolado sin modelo → Y_base
  compute_risk  : motor de riesgo por parcela, con el modelo y con la base (comparador)
"""
from __future__ import annotations

import json
import logging
import math
import os
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import requests

import gfs_forecast
import modelo as modelo_ds
from . import settings as S
from .models import Aplicacion, Corrida, Parcela, RiesgoParcelaDia
from .risk import Hora, blight_units, evaluar_parcela

log = logging.getLogger('ranchaalerta.pipeline')
LIMA = timezone(timedelta(hours=-5))
DEMO_NPZ = S.APP / 'demo' / 'gfs_demo.npz'

_STATIC = None


def static():
    global _STATIC
    if _STATIC is None:
        _STATIC = {k: v for k, v in np.load(S.STATIC_NPZ).items()}
    return _STATIC


def pixel_de(lat: float, lon: float) -> tuple[int, int]:
    """Celda WRF más cercana. Fila 0 = SUR (wrf_lats crece hacia el norte), columna 0 = oeste."""
    st = static()
    i = int(np.abs(st['wrf_lats'] - lat).argmin())
    j = int(np.abs(st['wrf_lons'] - lon).argmin())
    return i, j


def dentro_del_dominio(lat: float, lon: float) -> bool:
    st = static()
    m = 0.015
    return (st['wrf_lats'].min() - m <= lat <= st['wrf_lats'].max() + m
            and st['wrf_lons'].min() - m <= lon <= st['wrf_lons'].max() + m)


def utc_a_lima(t: str) -> datetime:
    return datetime.strptime(t, '%Y%m%d%H').replace(tzinfo=timezone.utc).astimezone(LIMA)


# ---------------------------------------------------------------------------
# Lluvia (complemento de Open-Meteo; el modelo NO predice lluvia)
# ---------------------------------------------------------------------------
def lluvia_open_meteo(puntos: list[tuple[float, float]], times: np.ndarray,
                      start_date: str | None = None, end_date: str | None = None) -> np.ndarray:
    """(P, H) mm/h alineada con `times` (UTC). Si falla, ceros y se marca en la corrida."""
    if not puntos:
        return np.zeros((0, len(times)), np.float32)
    params = {'latitude': ','.join(f'{a:.3f}' for a, _ in puntos),
              'longitude': ','.join(f'{b:.3f}' for _, b in puntos),
              'hourly': 'precipitation', 'models': 'gfs_global', 'timezone': 'GMT'}
    if start_date:
        url = gfs_forecast.API_HIST
        params.update(start_date=start_date, end_date=end_date or start_date)
    else:
        url = gfs_forecast.API
        params.update(past_hours=S.PAST_HOURS, forecast_hours=S.FORECAST_HOURS)
    r = requests.get(url, params=params, timeout=60)
    r.raise_for_status()
    js = r.json()
    js = js if isinstance(js, list) else [js]
    out = np.zeros((len(puntos), len(times)), np.float32)
    pos = {k: i for i, k in enumerate(times)}
    for p, j in enumerate(js):
        for t, v in zip(j['hourly']['time'], j['hourly']['precipitation']):
            k = t.replace('-', '').replace('T', '')[:10]
            if k in pos and v is not None:
                out[p, pos[k]] = v
    return out


# ---------------------------------------------------------------------------
# Corrida
# ---------------------------------------------------------------------------
def obtener_gfs(modo: str, desde: str | None = None, hasta: str | None = None):
    """Devuelve (X, times, fuente, nota)."""
    if modo == 'demo':
        d = np.load(DEMO_NPZ)
        return d['X'], d['times'].astype(str), 'demo', f'Episodio guardado ({d["times"][0]}–{d["times"][-1]} UTC)'
    if modo == 'historico':
        X, t = gfs_forecast.get_gfs_forecast(start_date=desde, end_date=hasta)
        return X, t, 'historico', f'GFS histórico {desde} a {hasta}'
    try:
        X, t = gfs_forecast.get_gfs_forecast(forecast_hours=S.FORECAST_HOURS, past_hours=S.PAST_HOURS,
                                             cache_path=str(S.GFS_CACHE), cache_max_age_h=S.GFS_REFRESH_H)
        return X, t, 'actual', 'GFS actual (Open-Meteo)'
    except Exception as e:                         # la API falló: última caché disponible
        if S.GFS_CACHE.exists():
            d = np.load(S.GFS_CACHE)
            return d['X'], d['times'], 'cache', f'Open-Meteo no respondió ({type(e).__name__}); se usa la última caché'
        raise


def suavizar_reinicio_wrf(Y: np.ndarray, times: np.ndarray) -> np.ndarray:
    """Las simulaciones WRF de entrenamiento se reinician a las 00 UTC: en ~20 % de los píxeles la T cae ~3 °C
    solo en esa hora (artefacto del dato, no física). El modelo lo reproduce porque así es el target de Kaggle.
    En el PRODUCTO esa hora se reemplaza por el promedio de 23 y 01 UTC. No cambia el modelo ni sus pesos."""
    from datetime import datetime as _dt
    ts = [_dt.strptime(t, '%Y%m%d%H') for t in times]
    Y = Y.copy()
    for k in range(1, len(times) - 1):
        if times[k].endswith('00') and (ts[k] - ts[k - 1]).seconds == 3600 and (ts[k + 1] - ts[k]).seconds == 3600:
            Y[k] = (Y[k - 1] + Y[k + 1]) / 2
    return Y


def mapa_riesgo_bu(Y: np.ndarray, times: np.ndarray, ref_idx: int, clase: str = 'S', horas: int = 72) -> np.ndarray:
    """BU acumuladas por píxel en las próximas `horas` (clase S), con rachas de RH ≥ 90 %."""
    seg = slice(ref_idx, min(len(times), ref_idx + horas))
    RH = Y[seg, ..., 0]
    T = Y[seg, ..., 1] - 273.15
    lima = [utc_a_lima(t) for t in times[seg]]
    per = np.array([(l - timedelta(hours=12)).date().toordinal() for l in lima])   # periodo de mediodía
    H, ni, nj = RH.shape
    out = np.zeros((ni, nj), np.float32)
    import config_rancha as C
    hum = RH >= C.RH_UMBRAL
    for i in range(ni):
        for j in range(nj):
            tot, run, tsum, last_p = 0, 0, 0.0, None
            day_bu = {}
            for k in range(H):
                p = per[k]
                if hum[k, i, j] and (p == last_p or run == 0):
                    run += 1; tsum += T[k, i, j]
                else:
                    if run:
                        day_bu[last_p] = day_bu.get(last_p, 0) + blight_units(run, tsum / run, clase)
                    run, tsum = (1, float(T[k, i, j])) if hum[k, i, j] else (0, 0.0)
                last_p = p
            if run:
                day_bu[last_p] = day_bu.get(last_p, 0) + blight_units(run, tsum / run, clase)
            out[i, j] = sum(min(v, 7) for v in day_bu.values())
    return out


def ejecutar_corrida(db, modo: str = 'actual', desde: str | None = None, hasta: str | None = None,
                     referencia: str | None = None) -> Corrida:
    t0 = time.time()
    X, times, fuente, nota = obtener_gfs(modo, desde, hasta)
    times = np.asarray(times).astype(str)
    st = static()
    Y = suavizar_reinicio_wrf(modelo_ds.predecir(X, times, st), times)   # (H, 70, 35, 4) modelo 3 km
    Yb = modelo_ds.predecir_base(X, st)                                # GFS 27 km interpolado, sin modelo
    # "ahora" de la corrida: hora actual (pronóstico) o 3 días antes del final (episodios pasados)
    if referencia is None:
        if fuente in ('actual', 'cache'):
            referencia = datetime.now(timezone.utc).strftime('%Y%m%d%H')
        else:                                  # episodio pasado: todo menos los últimos 3 días es "historia"
            referencia = times[max(0, len(times) - 72)]
    ref_idx = int(np.searchsorted(times, referencia))
    ref_idx = min(max(ref_idx, 0), len(times) - 1)

    parcelas = db.query(Parcela).all()
    pix = sorted({(p.pixel_i, p.pixel_j) for p in parcelas})
    puntos = [(float(st['wrf_lats'][i]), float(st['wrf_lons'][j])) for i, j in pix]
    lluvia = np.zeros((len(pix), len(times)), np.float32)
    try:
        if fuente == 'demo' and 'lluvia' in np.load(DEMO_NPZ).files:
            d = np.load(DEMO_NPZ)
            mapa = {tuple(k): v for k, v in zip(d['lluvia_pix'], d['lluvia'])}
            lluvia = np.stack([mapa.get(k, np.zeros(len(times), np.float32)) for k in pix]) if pix else lluvia
        elif fuente == 'historico':
            lluvia = lluvia_open_meteo(puntos, times, desde, hasta)
        elif fuente == 'actual':
            lluvia = lluvia_open_meteo(puntos, times)
    except Exception as e:
        nota += f' · lluvia no disponible ({type(e).__name__})'

    bu_map = mapa_riesgo_bu(Y, times, ref_idx)
    bu_map_base = mapa_riesgo_bu(Yb, times, ref_idx)
    run_id = f'{times[0]}_{int(time.time())}'
    ruta = S.RUNS_DIR / f'{run_id}.npz'
    np.savez_compressed(ruta, times=times, Y=Y.astype(np.float32), Yb=Yb.astype(np.float32),
                        bu=bu_map, bu_base=bu_map_base, lluvia=lluvia, lluvia_pix=np.array(pix).reshape(-1, 2))
    c = Corrida(fuente=fuente, gfs_desde=times[0], gfs_hasta=times[-1], referencia=times[ref_idx],
                estado='ok', ruta_npz=str(ruta), nota=nota)
    db.add(c); db.flush()
    calcular_riesgo(db, c, Y, Yb, times, ref_idx, pix, lluvia)
    db.commit()
    log.info('corrida %s lista en %.1fs (%s)', c.id, time.time() - t0, nota)
    return c


def serie_parcela(Y, times, i, j, lluvia_p=None) -> list[Hora]:
    out = []
    for k, t in enumerate(times):
        rh, T, u, v = (float(x) for x in Y[k, i, j])
        out.append(Hora(t=utc_a_lima(t).replace(tzinfo=None), rh=rh, tc=T - 273.15,
                        viento=math.hypot(u, v), lluvia=float(lluvia_p[k]) if lluvia_p is not None else 0.0))
    return out


def calcular_riesgo(db, corrida, Y, Yb, times, ref_idx, pix, lluvia):
    pidx = {k: n for n, k in enumerate(pix)}
    hoy = utc_a_lima(times[ref_idx]).replace(tzinfo=None)
    for p in db.query(Parcela).all():
        ap = (db.query(Aplicacion).filter(Aplicacion.parcela_id == p.id)
              .order_by(Aplicacion.fecha.desc()).first())
        ultima = ap.fecha.astimezone(LIMA).replace(tzinfo=None) if ap and ap.fecha.tzinfo else (ap.fecha if ap else None)
        ll = lluvia[pidx[(p.pixel_i, p.pixel_j)]] if (p.pixel_i, p.pixel_j) in pidx else None
        r = evaluar_parcela(serie_parcela(Y, times, p.pixel_i, p.pixel_j, ll), p.clase, hoy, ultima)
        rb = evaluar_parcela(serie_parcela(Yb, times, p.pixel_i, p.pixel_j, ll), p.clase, hoy, ultima)
        db.add(RiesgoParcelaDia(corrida_id=corrida.id, parcela_id=p.id, nivel=r['rancha']['nivel'],
                                acumulado=r['rancha']['acumulado'], resultado=r, resultado_base=rb))


def cargar_corrida(c: Corrida) -> dict:
    d = np.load(c.ruta_npz)
    return {k: d[k] for k in d.files}
