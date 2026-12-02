"""Motor de riesgo: rancha (blight units), ventana de aplicación y heladas.

Entradas por parcela: series horarias del MODELO (RH %, T °C, viento m/s) y lluvia (Open-Meteo,
complemento: el modelo no la predice). Todo en hora de Lima.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime, timedelta

import config_rancha as C

DIAS = ['lunes', 'martes', 'miércoles', 'jueves', 'viernes', 'sábado', 'domingo']


def banda_temperatura(t_media: float) -> str:
    t = round(t_media)
    for lo, hi, nombre in C.BANDAS_T:
        if lo < t <= hi:
            return nombre
    return '<3'


def blight_units(horas: int, t_media: float, clase: str) -> int:
    """BU de un periodo de `horas` consecutivas con RH ≥ 90 % y temperatura media `t_media` (°C)."""
    if horas <= 0:
        return 0
    tabla = C.BLIGHT_UNITS[banda_temperatura(t_media)][clase]
    horas = min(horas, 24)
    for hmax, bu in tabla:
        if horas <= hmax:
            return bu
    return tabla[-1][1]


@dataclass
class Hora:
    t: datetime          # hora de Lima
    rh: float
    tc: float            # °C
    viento: float        # m/s
    lluvia: float = 0.0  # mm


@dataclass
class DiaRancha:
    fecha: str           # fecha del mediodía en que empieza el periodo (Lima)
    bu: int
    racha_max_h: int
    t_media_racha: float | None
    rachas: list = field(default_factory=list)


def periodos_mediodia(horas: list[Hora]) -> list[list[Hora]]:
    """Agrupa en periodos de 24 h de mediodía a mediodía (Fry et al. 1983)."""
    out: dict[datetime, list[Hora]] = {}
    for h in horas:
        ini = h.t.replace(hour=12, minute=0, second=0, microsecond=0)
        if h.t.hour < 12:
            ini -= timedelta(days=1)
        out.setdefault(ini, []).append(h)
    return [out[k] for k in sorted(out)]


def rancha_por_dia(horas: list[Hora], clase: str) -> list[DiaRancha]:
    """BU por periodo: cada racha de horas consecutivas húmedas (RH ≥ umbral o con lluvia) aporta según
    la tabla de Fry."""
    dias = []
    for per in periodos_mediodia(horas):
        rachas, cur = [], []
        for prev, h in zip([None] + per[:-1], per):
            contigua = prev is not None and (h.t - prev.t) == timedelta(hours=1)
            if h.rh >= C.RH_UMBRAL or h.lluvia >= C.LLUVIA_HUMECTA_MM:
                if cur and not contigua:
                    rachas.append(cur); cur = []
                cur.append(h)
            elif cur:
                rachas.append(cur); cur = []
        if cur:
            rachas.append(cur)
        bu, info = 0, []
        for r in rachas:
            tm = sum(x.tc for x in r) / len(r)
            b = blight_units(len(r), tm, clase)
            bu += b
            info.append(dict(inicio=r[0].t.isoformat(), horas=len(r), t_media=round(tm, 1), bu=b))
        larga = max(rachas, key=len) if rachas else None
        dias.append(DiaRancha(
            fecha=per[0].t.replace(hour=12).strftime('%Y-%m-%d'), bu=min(bu, 7),
            racha_max_h=len(larga) if larga else 0,
            t_media_racha=round(sum(x.tc for x in larga) / len(larga), 1) if larga else None,
            rachas=info))
    return dias


def nivel_rancha(dias: list[DiaRancha], clase: str, hoy: datetime,
                 ultima_aplicacion: datetime | None) -> dict:
    """Acumula BU desde la última aplicación hasta hoy y proyecta 3 días con el pronóstico."""
    umbral = C.UMBRAL_BU[clase]
    desde = ultima_aplicacion.strftime('%Y-%m-%d') if ultima_aplicacion else '0000-00-00'
    hoy_s = hoy.strftime('%Y-%m-%d')
    fin_s = (hoy + timedelta(days=3)).strftime('%Y-%m-%d')
    acum = sum(d.bu for d in dias if desde <= d.fecha <= hoy_s)
    proy = sum(d.bu for d in dias if desde <= d.fecha <= fin_s)
    dias_desde = (hoy - ultima_aplicacion).days if ultima_aplicacion else None
    puede = dias_desde is None or dias_desde > C.DIAS_MIN_ENTRE_APLICACIONES
    if acum > umbral and puede:
        nivel = 'APLICAR'
    elif proy > umbral * C.FRACCION_VIGILAR or acum > umbral * C.FRACCION_VIGILAR:
        nivel = 'VIGILAR'
    else:
        nivel = 'NO HACE FALTA'
    return dict(nivel=nivel, acumulado=acum, proyectado_3d=proy, umbral=umbral,
                dias_desde_aplicacion=dias_desde)


def ventana_aplicacion(horas: list[Hora], desde: datetime) -> list[dict]:
    """Bloques diurnos (≥ 2 h) en las próximas 72 h con condiciones aptas para aplicar."""
    fin = desde + timedelta(hours=C.VENTANA_HORAS)
    idx = {h.t: h for h in horas}
    aptas = []
    for h in horas:
        if not (desde <= h.t < fin) or not (C.HORA_LIMA_INICIO <= h.t.hour < C.HORA_LIMA_FIN):
            continue
        lluvia_sig = sum(idx[h.t + timedelta(hours=k)].lluvia for k in range(C.HORAS_SIN_LLUVIA)
                         if (h.t + timedelta(hours=k)) in idx)
        ok = (C.VIENTO_MIN_MS <= h.viento <= C.VIENTO_MAX_MS and h.tc < C.T_MAX_C and h.rh > C.RH_MIN
              and lluvia_sig <= C.LLUVIA_MAX_MM)
        if ok:
            aptas.append(h)
    bloques, cur = [], []
    for h in aptas:
        if cur and h.t - cur[-1].t != timedelta(hours=1):
            bloques.append(cur); cur = []
        cur.append(h)
    if cur:
        bloques.append(cur)
    out = []
    for b in bloques:
        if len(b) < C.BLOQUE_MIN_HORAS:
            continue
        vm = sum(x.viento for x in b) / len(b)
        out.append(dict(inicio=b[0].t.isoformat(), fin=(b[-1].t + timedelta(hours=1)).isoformat(),
                        horas=len(b), viento_kmh=round(vm * 3.6, 1),
                        t_media=round(sum(x.tc for x in b) / len(b), 1),
                        texto=f"{DIAS[b[0].t.weekday()]} {b[0].t:%d/%m} de {b[0].t:%H}:00 a "
                              f"{(b[-1].t + timedelta(hours=1)):%H}:00"))
    # mejores primero: más largos y con viento más cercano al centro del rango
    centro = (C.VIENTO_MIN_MS + C.VIENTO_MAX_MS) / 2 * 3.6
    out.sort(key=lambda b: (-b['horas'], abs(b['viento_kmh'] - centro)))
    return out[:3]


def helada(horas: list[Hora], desde: datetime) -> dict | None:
    fut = [h for h in horas if h.t >= desde]
    if not fut:
        return None
    m = min(fut, key=lambda h: h.tc)
    if m.tc <= C.HELADA_ALERTA_C:
        nivel = 'ALERTA'
    elif m.tc <= C.HELADA_VIGILANCIA_C:
        nivel = 'VIGILANCIA'
    else:
        return dict(nivel='SIN RIESGO', t_min=round(m.tc, 1), hora=m.t.isoformat())
    return dict(nivel=nivel, t_min=round(m.tc, 1), hora=m.t.isoformat(),
                texto=f"{DIAS[m.t.weekday()]} {m.t:%d/%m} a las {m.t:%H}:00 ({m.tc:.1f} °C)")


def porque(dias: list[DiaRancha], niv: dict) -> str:
    """Explicación en lenguaje simple del nivel de rancha."""
    peor = max(dias, key=lambda d: (d.bu, d.racha_max_h), default=None)
    if peor is None or peor.racha_max_h == 0:
        return 'La humedad no se mantiene alta por muchas horas seguidas: el clima no favorece la rancha.'
    d = datetime.strptime(peor.fecha, '%Y-%m-%d')
    t = peor.t_media_racha
    rango = f'entre {math.floor(t) - 2} y {math.floor(t) + 2} °C' if t is not None else ''
    base = (f'{peor.racha_max_h} h seguidas de humedad muy alta {rango} desde el {DIAS[d.weekday()]} '
            f'{d:%d/%m} al mediodía')
    return (f'{base}. Llevas {niv["acumulado"]} de {niv["umbral"]} unidades de riesgo desde tu última '
            f'aplicación.')


def evaluar_parcela(horas: list[Hora], clase: str, hoy: datetime,
                    ultima_aplicacion: datetime | None) -> dict:
    dias = rancha_por_dia(horas, clase)
    niv = nivel_rancha(dias, clase, hoy, ultima_aplicacion)
    return dict(
        rancha=niv,
        dias=[dict(fecha=d.fecha, bu=d.bu, racha_max_h=d.racha_max_h, t_media_racha=d.t_media_racha)
              for d in dias],
        porque=porque(dias, niv),
        ventana=ventana_aplicacion(horas, hoy),
        helada=helada(horas, hoy),
    )
