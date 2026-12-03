"""Gestión de productores y chacras, heladas, reportes de campo, historial y relieve."""
from __future__ import annotations

import csv
import io
import math
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache

import numpy as np
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

import config_rancha as C
from .bot import _riesgo_parcela_nueva, caserio_mas_cercano, ultima_corrida
from .db import get_db
from .deps import Usuario, _parcela_json, _parcelas_visibles, auditar, corrida_o_404, requiere, usuario_actual
from .models import (Agricultor, AlertaVecinal, Aplicacion, Corrida, Parcela, ReporteCampo, RiesgoParcelaDia)
from .pipeline import LIMA, cargar_corrida, dentro_del_dominio, pixel_de, static, utc_a_lima
from .raster import colorear, png_rgba
from .risk import DIAS
from .security import cifrar, hash_telefono, normalizar_telefono

router = APIRouter()
EDITORES = ('superadmin', 'admin', 'tecnico')


# ---------------------------------------------------------------------------
# Productores
# ---------------------------------------------------------------------------
def _agricultor_json(a: Agricultor):
    return dict(id=a.id, nombre=a.nombre or f'Productor ···{a.telefono_ultimos4}', telefono=f'···{a.telefono_ultimos4}',
                idioma=a.idioma, activo=a.activo, consentimiento=a.consentimiento.isoformat() if a.consentimiento else None,
                registrado=a.creado.isoformat(), estado_bot=a.estado_bot,
                parcelas=[dict(id=p.id, nombre=p.nombre, variedad=p.variedad, altitud=round(p.altitud)) for p in a.parcelas])


def _agricultores_visibles(db, u: Usuario):
    q = db.query(Agricultor)
    return q if u.rol == 'superadmin' else q.filter(Agricultor.institucion_id == u.inst)


@router.get('/api/agricultores')
def agricultores(u: Usuario = Depends(usuario_actual), db: Session = Depends(get_db)):
    return [_agricultor_json(a) for a in _agricultores_visibles(db, u).order_by(Agricultor.id.desc())]


class AgricultorIn(BaseModel):
    nombre: str = Field(min_length=2, max_length=120)
    telefono: str = Field(min_length=9, max_length=20)
    idioma: str = Field(default='es', pattern='^(es|qu)$')
    consentimiento: bool                      # el técnico confirma que el agricultor aceptó (Ley 29733)


@router.post('/api/agricultores')
def crear_agricultor(data: AgricultorIn, request: Request, u: Usuario = Depends(requiere(*EDITORES)),
                     db: Session = Depends(get_db)):
    if not data.consentimiento:
        raise HTTPException(422, 'Se necesita el consentimiento del agricultor para registrarlo')
    tel = normalizar_telefono(data.telefono)
    if not (11 <= len(tel) <= 16):
        raise HTTPException(422, 'Teléfono inválido')
    if db.query(Agricultor).filter_by(telefono_hash=hash_telefono(tel)).first():
        raise HTTPException(409, 'Ese teléfono ya está registrado')
    a = Agricultor(telefono_cifrado=cifrar(tel), telefono_hash=hash_telefono(tel), telefono_ultimos4=tel[-4:],
                   nombre=data.nombre.strip(), idioma=data.idioma, consentimiento=datetime.now(timezone.utc),
                   institucion_id=u.inst, estado_bot='activo')
    db.add(a); db.flush()
    auditar(db, u, 'crear_agricultor', request, id=a.id)
    db.commit()
    return _agricultor_json(a)


class AgricultorPatch(BaseModel):
    nombre: str | None = Field(default=None, min_length=2, max_length=120)
    idioma: str | None = Field(default=None, pattern='^(es|qu)$')
    activo: bool | None = None


@router.patch('/api/agricultores/{aid}')
def editar_agricultor(aid: int, data: AgricultorPatch, request: Request, u: Usuario = Depends(requiere(*EDITORES)),
                      db: Session = Depends(get_db)):
    a = _agricultores_visibles(db, u).filter(Agricultor.id == aid).first()
    if not a:
        raise HTTPException(404, 'Productor no encontrado')
    for k, v in data.model_dump(exclude_none=True).items():
        setattr(a, k, v.strip() if isinstance(v, str) else v)
    auditar(db, u, 'editar_agricultor', request, id=aid, campos=list(data.model_dump(exclude_none=True)))
    db.commit()
    return _agricultor_json(a)


# ---------------------------------------------------------------------------
# Chacras
# ---------------------------------------------------------------------------
class ParcelaIn(BaseModel):
    agricultor_id: int
    nombre: str = Field(min_length=2, max_length=80)
    lat: float = Field(ge=-11, le=-8)
    lon: float = Field(ge=-79, le=-76)
    variedad: str = Field(pattern='^(yungay|canchan|unica|nativa|otra)$')
    fecha_siembra: date | None = None


def _ubicar(p: Parcela, db):
    if not dentro_del_dominio(p.lat, p.lon):
        raise HTTPException(422, 'La ubicación está fuera de la zona del modelo (Callejón de Huaylas)')
    i, j = pixel_de(p.lat, p.lon)
    p.pixel_i, p.pixel_j, p.altitud = i, j, float(static()['dem'][i, j])
    cas = caserio_mas_cercano(db, p.lat, p.lon)
    p.caserio_id = cas.id if cas else None


def _recalcular_riesgo(db, p: Parcela):
    c = ultima_corrida(db)
    if c:
        db.query(RiesgoParcelaDia).filter_by(corrida_id=c.id, parcela_id=p.id).delete()
        _riesgo_parcela_nueva(db, c, p)


@router.post('/api/parcelas')
def crear_parcela(data: ParcelaIn, request: Request, u: Usuario = Depends(requiere(*EDITORES)),
                  db: Session = Depends(get_db)):
    a = _agricultores_visibles(db, u).filter(Agricultor.id == data.agricultor_id).first()
    if not a:
        raise HTTPException(404, 'Productor no encontrado')
    p = Parcela(agricultor_id=a.id, nombre=data.nombre.strip(), lat=data.lat, lon=data.lon, variedad=data.variedad,
                clase=C.VARIEDADES[data.variedad], pixel_i=0, pixel_j=0, altitud=0,
                fecha_siembra=datetime.combine(data.fecha_siembra, datetime.min.time(), timezone.utc) if data.fecha_siembra else None)
    _ubicar(p, db)
    db.add(p); db.flush()
    _recalcular_riesgo(db, p)
    auditar(db, u, 'crear_parcela', request, id=p.id)
    db.commit()
    return {'id': p.id}


class ParcelaPatch(BaseModel):
    nombre: str | None = Field(default=None, min_length=2, max_length=80)
    lat: float | None = Field(default=None, ge=-11, le=-8)
    lon: float | None = Field(default=None, ge=-79, le=-76)
    variedad: str | None = Field(default=None, pattern='^(yungay|canchan|unica|nativa|otra)$')


@router.patch('/api/parcelas/{pid}')
def editar_parcela(pid: int, data: ParcelaPatch, request: Request, u: Usuario = Depends(requiere(*EDITORES)),
                   db: Session = Depends(get_db)):
    p = _parcelas_visibles(db, u).filter(Parcela.id == pid).first()
    if not p:
        raise HTTPException(404, 'Chacra no encontrada')
    cambios = data.model_dump(exclude_none=True)
    for k, v in cambios.items():
        setattr(p, k, v)
    if 'variedad' in cambios:
        p.clase = C.VARIEDADES[p.variedad]
    if {'lat', 'lon'} & set(cambios):
        _ubicar(p, db)
    _recalcular_riesgo(db, p)
    auditar(db, u, 'editar_parcela', request, id=pid, campos=list(cambios))
    db.commit()
    return {'ok': True}


class AplicacionIn(BaseModel):
    fecha: date


@router.post('/api/parcelas/{pid}/aplicaciones')
def registrar_aplicacion(pid: int, data: AplicacionIn, request: Request, u: Usuario = Depends(requiere(*EDITORES)),
                         db: Session = Depends(get_db)):
    p = _parcelas_visibles(db, u).filter(Parcela.id == pid).first()
    if not p:
        raise HTTPException(404, 'Chacra no encontrada')
    if data.fecha > date.today():
        raise HTTPException(422, 'La fecha no puede ser futura')
    db.add(Aplicacion(parcela_id=p.id, fecha=datetime.combine(data.fecha, datetime.min.time().replace(hour=12), LIMA),
                      fuente='tecnico'))
    db.flush()
    _recalcular_riesgo(db, p)
    auditar(db, u, 'aplicacion', request, parcela=pid)
    db.commit()
    return {'ok': True}


# ---------------------------------------------------------------------------
# Exportación (CSV sin datos personales sensibles; protegido contra inyección de fórmulas)
# ---------------------------------------------------------------------------
def _celda(v):
    if isinstance(v, (int, float)):                       # números (p. ej. latitudes negativas) van tal cual
        return str(v)
    s = '' if v is None else str(v)
    return "'" + s if s[:1] in ('=', '+', '-', '@', '\t', '\r') else s


def _csv(filas: list[list], nombre: str) -> Response:
    buf = io.StringIO()
    w = csv.writer(buf)
    for f in filas:
        w.writerow([_celda(x) for x in f])
    return Response('﻿' + buf.getvalue(), media_type='text/csv; charset=utf-8',
                    headers={'Content-Disposition': f'attachment; filename="{nombre}"'})


@router.get('/api/export/chacras.csv')
def export_chacras(u: Usuario = Depends(usuario_actual), db: Session = Depends(get_db)):
    c = ultima_corrida(db)
    rs = {r.parcela_id: r for r in db.query(RiesgoParcelaDia).filter_by(corrida_id=c.id)} if c else {}
    filas = [['id', 'chacra', 'productor', 'caserio', 'distrito', 'lat', 'lon', 'altitud_m', 'variedad', 'clase',
              'nivel_rancha', 'unidades_acumuladas', 'nivel_sin_modelo', 'helada', 'corrida']]
    for p in _parcelas_visibles(db, u).all():
        j = _parcela_json(p, rs.get(p.id))
        filas.append([p.id, p.nombre, j['agricultor'], j['caserio'], j['distrito'], round(p.lat, 4), round(p.lon, 4),
                      j['altitud'], p.variedad, p.clase, j['nivel'], j['acumulado'], j['nivel_base'],
                      (j['helada'] or {}).get('nivel'), c.referencia if c else ''])
    return _csv(filas, 'chacras.csv')


@router.get('/api/export/aplicaciones.csv')
def export_aplicaciones(u: Usuario = Depends(usuario_actual), db: Session = Depends(get_db)):
    ids = {p.id: p for p in _parcelas_visibles(db, u).all()}
    filas = [['chacra_id', 'chacra', 'productor', 'fecha', 'fuente']]
    for a in db.query(Aplicacion).filter(Aplicacion.parcela_id.in_(list(ids))).order_by(Aplicacion.fecha.desc()):
        p = ids[a.parcela_id]
        filas.append([p.id, p.nombre, p.agricultor.nombre or '', a.fecha.astimezone(LIMA).strftime('%Y-%m-%d'), a.fuente])
    return _csv(filas, 'bitacora_aplicaciones.csv')


@router.get('/api/parcelas/{pid}/aplicaciones')
def aplicaciones_parcela(pid: int, u: Usuario = Depends(usuario_actual), db: Session = Depends(get_db)):
    p = _parcelas_visibles(db, u).filter(Parcela.id == pid).first()
    if not p:
        raise HTTPException(404, 'Chacra no encontrada')
    return [dict(fecha=a.fecha.astimezone(LIMA).strftime('%Y-%m-%d'), fuente=a.fuente)
            for a in db.query(Aplicacion).filter_by(parcela_id=pid).order_by(Aplicacion.fecha.desc())]


# ---------------------------------------------------------------------------
# Heladas: temperatura mínima por noche (18:00 → 08:00 hora de Lima)
# ---------------------------------------------------------------------------
def _noches(times: np.ndarray, ref_idx: int, n: int = 3):
    lima = [utc_a_lima(t) for t in times]
    out = []
    for k in range(n + 1):
        ini = (lima[ref_idx] + timedelta(days=k)).replace(hour=18, minute=0)
        if lima[ref_idx].hour < 8 and k == 0:
            ini -= timedelta(days=1)
        fin = ini + timedelta(hours=14)
        idx = [i for i, l in enumerate(lima) if ini <= l <= fin and i >= ref_idx - 6]
        if len(idx) >= 6:
            out.append((ini, idx))
    return out[:n]


@router.get('/api/heladas')
def heladas(corrida: int | None = None, u: Usuario = Depends(usuario_actual), db: Session = Depends(get_db)):
    c = corrida_o_404(db, corrida)
    d = cargar_corrida(c)
    times = d['times'].astype(str)
    ref = int(np.searchsorted(times, c.referencia))
    T = d['Y'][..., 1] - 273.15
    Tb = d['Yb'][..., 1] - 273.15
    dem = static()['dem']
    noches = []
    for k, (ini, idx) in enumerate(_noches(times, ref)):
        tmin = T[idx].min(0)
        noches.append(dict(
            indice=k, etiqueta=f"Noche del {DIAS[ini.weekday()]} {ini:%d/%m}",
            area_helada_pct=round(100 * float((tmin <= C.HELADA_ALERTA_C).mean()), 1),
            area_vigilancia_pct=round(100 * float(((tmin > C.HELADA_ALERTA_C) & (tmin <= C.HELADA_VIGILANCIA_C)).mean()), 1),
            altitud_helada_m=int(np.percentile(dem[tmin <= C.HELADA_ALERTA_C], 10)) if (tmin <= C.HELADA_ALERTA_C).any() else None,
            tmin_dominio=round(float(tmin.min()), 1)))
    chacras = []
    for p in _parcelas_visibles(db, u).all():
        filas = []
        for k, (ini, idx) in enumerate(_noches(times, ref)):
            serie = T[idx, p.pixel_i, p.pixel_j]
            m = int(serie.argmin())
            tm = float(serie[m])
            filas.append(dict(noche=k, tmin=round(tm, 1), tmin_sin_modelo=round(float(Tb[idx, p.pixel_i, p.pixel_j].min()), 1),
                              hora=utc_a_lima(times[idx[m]]).strftime('%H:00'),
                              nivel='ALERTA' if tm <= C.HELADA_ALERTA_C else 'VIGILANCIA' if tm <= C.HELADA_VIGILANCIA_C else 'SIN RIESGO'))
        chacras.append(dict(_parcela_json(p, None), noches=filas,
                            peor=min((f['tmin'] for f in filas), default=None)))
    chacras.sort(key=lambda x: (x['peor'] if x['peor'] is not None else 99))
    return dict(corrida=c.id, umbral_alerta=C.HELADA_ALERTA_C, umbral_vigilancia=C.HELADA_VIGILANCIA_C,
                noches=noches, chacras=chacras)


@router.get('/api/corridas/{cid}/heladas.png')
def heladas_png(cid: int, noche: int = Query(0, ge=0, le=5), fuente: str = Query('modelo', pattern='^(modelo|base)$'),
                u: Usuario = Depends(usuario_actual), db: Session = Depends(get_db)):
    c = corrida_o_404(db, cid if cid > 0 else None)
    d = cargar_corrida(c)
    times = d['times'].astype(str)
    ns = _noches(times, int(np.searchsorted(times, c.referencia)))
    if not ns:
        raise HTTPException(404, 'No hay noches en esta corrida')
    idx = ns[min(noche, len(ns) - 1)][1]
    Y = d['Y'] if fuente == 'modelo' else d['Yb']
    tmin = Y[idx, ..., 1].min(0) - 273.15
    return Response(png_rgba(colorear(tmin, 'helada', -8, 16, alpha=190)), media_type='image/png',
                    headers={'Cache-Control': 'private, max-age=600'})


# ---------------------------------------------------------------------------
# Reportes de campo (mapa) e historial de corridas
# ---------------------------------------------------------------------------
@router.get('/api/reportes/geo')
def reportes_geo(u: Usuario = Depends(usuario_actual), db: Session = Depends(get_db)):
    feats = []
    for r in db.query(ReporteCampo).order_by(ReporteCampo.creado.desc()).limit(300):
        feats.append({'type': 'Feature', 'geometry': {'type': 'Point', 'coordinates': [r.lon, r.lat]},
                      'properties': {'id': r.id, 'tipo': r.tipo, 'estado': r.estado, 'foto': bool(r.foto),
                                     'fecha': r.creado.astimezone(LIMA).strftime('%d/%m %H:%M')}})
        for av in db.query(AlertaVecinal).filter_by(reporte_id=r.id):
            p = db.get(Parcela, av.parcela_id)
            if p:
                feats.append({'type': 'Feature', 'geometry': {'type': 'LineString', 'coordinates': [[r.lon, r.lat], [p.lon, p.lat]]},
                              'properties': {'tipo': 'vecinal', 'reporte': r.id, 'parcela': p.id,
                                             'distancia_km': round(av.distancia_km, 1)}})
    return {'type': 'FeatureCollection', 'features': feats}


@router.get('/api/historial')
def historial(u: Usuario = Depends(usuario_actual), db: Session = Depends(get_db)):
    pids = [p.id for p in _parcelas_visibles(db, u).all()]
    out = []
    for c in db.query(Corrida).order_by(Corrida.id.desc()).limit(60):
        rs = db.query(RiesgoParcelaDia).filter(RiesgoParcelaDia.corrida_id == c.id,
                                               RiesgoParcelaDia.parcela_id.in_(pids)).all()
        cuenta = {n: sum(r.nivel == n for r in rs) for n in ('APLICAR', 'VIGILAR', 'NO HACE FALTA')}
        base = {n: sum(r.resultado_base['rancha']['nivel'] == n for r in rs) for n in ('APLICAR', 'VIGILAR', 'NO HACE FALTA')}
        out.append(dict(id=c.id, fuente=c.fuente, nota=c.nota, estado=c.estado,
                        referencia=utc_a_lima(c.referencia).strftime('%Y-%m-%d %H:%M'),
                        desde=utc_a_lima(c.gfs_desde).strftime('%d/%m'), hasta=utc_a_lima(c.gfs_hasta).strftime('%d/%m'),
                        creado=c.creado.astimezone(LIMA).strftime('%Y-%m-%d %H:%M'), niveles=cuenta, niveles_sin_modelo=base,
                        heladas=sum((r.resultado.get('helada') or {}).get('nivel') in ('ALERTA', 'VIGILANCIA') for r in rs)))
    return out


# ---------------------------------------------------------------------------
# Relieve: curvas de nivel reales del DEM (identidad visual y capa del mapa)
# ---------------------------------------------------------------------------
@lru_cache(maxsize=4)
def _contornos(paso: int):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    st = static()
    dem = st['dem'].astype(float)
    from scipy.ndimage import zoom, gaussian_filter
    z = gaussian_filter(zoom(dem, 4, order=3), 1.2)                      # suaviza para curvas más limpias
    lat = np.linspace(st['wrf_lats'][0], st['wrf_lats'][-1], z.shape[0])
    lon = np.linspace(st['wrf_lons'][0], st['wrf_lons'][-1], z.shape[1])
    niveles = np.arange(500, 6000, paso)
    cs = plt.contour(lon, lat, z, levels=niveles)
    feats = []
    for nivel, segs in zip(cs.levels, cs.allsegs):
        for seg in segs:
            if len(seg) < 4:
                continue
            feats.append({'type': 'Feature', 'geometry': {'type': 'LineString',
                                                          'coordinates': [[round(float(x), 4), round(float(y), 4)] for x, y in seg]},
                          'properties': {'altitud': int(nivel), 'maestra': int(nivel) % 1000 == 0}})
    plt.close('all')
    return {'type': 'FeatureCollection', 'features': feats}


@router.get('/api/relieve/contornos')
def contornos(paso: int = Query(250, ge=100, le=1000), u: Usuario = Depends(usuario_actual)):
    return _contornos(paso)
