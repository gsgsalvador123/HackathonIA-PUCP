"""API de RanchaAlerta (FastAPI).

    uvicorn api.main:app --app-dir app --port 8000
"""
from __future__ import annotations

import logging
import math
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from . import settings as S
from .bot import (FALLA_SIMULADA, alerta_vecinal, avisar_de_vuelta, enviar_alertas, enviar_heladas, manejar_mensaje,
                  notificar_validacion, ultima_corrida, vecinos_a_sotavento)
from .catalogos import NIVEL_EMOJI
from .db import Base, SessionLocal, engine, get_db, migrar, sincronizar_plantillas
from .models import (Agricultor, AlertaVecinal, Aplicacion, Auditoria, Caserio, Corrida, Mensaje, Parcela,
                     ReporteCampo, RiesgoParcelaDia, UsuarioPanel)
from .pipeline import LIMA, cargar_corrida, ejecutar_corrida, static, utc_a_lima
from .raster import RANGOS, colorear, esquinas, png_rgba
from .security import (COOKIE, SecurityMiddleware, crear_token, firma_twilio_valida, ip_cliente, leer_token,
                       normalizar_telefono, verify_password)
from .deps import Usuario, _parcela_json, _parcelas_visibles, auditar, corrida_o_404, requiere, usuario_actual

logging.basicConfig(level=logging.INFO, format='%(asctime)s %(name)s %(levelname)s %(message)s')
log = logging.getLogger('ranchaalerta')

Base.metadata.create_all(engine)
migrar()
sincronizar_plantillas()

app = FastAPI(title='RanchaAlerta API', version='0.1.0',
              docs_url='/api/docs' if S.DEBUG else None, redoc_url=None, openapi_url='/api/openapi.json' if S.DEBUG else None)
app.add_middleware(SecurityMiddleware)
app.add_middleware(CORSMiddleware, allow_origins=S.ALLOWED_ORIGINS, allow_credentials=True,
                   allow_methods=['GET', 'POST', 'PATCH'], allow_headers=['Content-Type', 'X-RA-CSRF'])


# ---------------------------------------------------------------------------
# Autenticación y roles
# ---------------------------------------------------------------------------
class LoginIn(BaseModel):
    email: str = Field(max_length=160)
    password: str = Field(min_length=1, max_length=200)


@app.post('/api/auth/login')
def login(data: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    u = db.query(UsuarioPanel).filter(func.lower(UsuarioPanel.email) == data.email.lower().strip()).first()
    now = datetime.now(timezone.utc)
    if u and u.bloqueado_hasta and u.bloqueado_hasta.replace(tzinfo=timezone.utc) > now:
        raise HTTPException(423, 'Cuenta bloqueada temporalmente por intentos fallidos')
    if not u or not u.activo or not verify_password(data.password, u.password_hash):
        if u:
            u.fallos_login += 1
            if u.fallos_login >= S.LOGIN_MAX_FALLOS:
                u.bloqueado_hasta = now + timedelta(minutes=S.LOGIN_BLOQUEO_MIN)
                u.fallos_login = 0
        auditar(db, None, 'login_fallido', request, email=data.email[:60])
        db.commit()
        raise HTTPException(401, 'Correo o contraseña incorrectos')
    u.fallos_login, u.bloqueado_hasta = 0, None
    auditar(db, Usuario(id=u.id, rol=u.rol, inst=u.institucion_id), 'login', request)
    db.commit()
    response.set_cookie(COOKIE, crear_token(u.id, u.rol, u.institucion_id), httponly=True, secure=S.COOKIE_SECURE,
                        samesite='lax', max_age=S.JWT_TTL_MIN * 60, path='/')
    return {'id': u.id, 'nombre': u.nombre, 'rol': u.rol}


@app.post('/api/auth/logout')
def logout(response: Response):
    response.delete_cookie(COOKIE, path='/')
    return {'ok': True}


@app.get('/api/auth/me')
def me(u: Usuario = Depends(usuario_actual), db: Session = Depends(get_db)):
    x = db.get(UsuarioPanel, u.id)
    return {'id': x.id, 'nombre': x.nombre, 'email': x.email, 'rol': x.rol, 'institucion_id': x.institucion_id}


# ---------------------------------------------------------------------------
# Corridas y mapas
# ---------------------------------------------------------------------------
@app.get('/api/corridas')
def corridas(u: Usuario = Depends(usuario_actual), db: Session = Depends(get_db)):
    cs = db.query(Corrida).order_by(Corrida.id.desc()).limit(20).all()
    return [dict(id=c.id, fuente=c.fuente, desde=c.gfs_desde, hasta=c.gfs_hasta, referencia=c.referencia,
                 estado=c.estado, nota=c.nota, creado=c.creado.isoformat()) for c in cs]


class CorridaIn(BaseModel):
    modo: str = Field(pattern='^(actual|historico|demo)$')
    desde: str | None = Field(default=None, pattern=r'^\d{4}-\d{2}-\d{2}$')
    hasta: str | None = Field(default=None, pattern=r'^\d{4}-\d{2}-\d{2}$')


_CORRIENDO = {'activo': False}


def _corrida_en_fondo(modo, desde, hasta):
    db = SessionLocal()
    try:
        ejecutar_corrida(db, modo, desde, hasta)
    except Exception:
        log.exception('falló la corrida %s', modo)
    finally:
        _CORRIENDO['activo'] = False
        db.close()


@app.post('/api/corridas')
def nueva_corrida(data: CorridaIn, request: Request, tareas: BackgroundTasks,
                  u: Usuario = Depends(requiere('superadmin', 'admin')), db: Session = Depends(get_db)):
    if data.modo == 'historico':
        if not data.desde:
            raise HTTPException(422, 'Falta la fecha de inicio')
        d0 = datetime.strptime(data.desde, '%Y-%m-%d')
        d1 = datetime.strptime(data.hasta or data.desde, '%Y-%m-%d')
        if not (0 <= (d1 - d0).days <= 7):
            raise HTTPException(422, 'El rango debe ser de 0 a 7 días')
    if data.modo == 'demo':                    # episodio guardado: segundos
        c = ejecutar_corrida(db, data.modo)
        auditar(db, u, 'corrida', request, modo=data.modo, id=c.id)
        db.commit()
        return {'id': c.id, 'nota': c.nota, 'en_proceso': False}
    if _CORRIENDO['activo']:                   # evita corridas simultáneas (y abuso de la cuota de Open-Meteo)
        raise HTTPException(409, 'Ya hay una corrida en proceso')
    _CORRIENDO['activo'] = True
    tareas.add_task(_corrida_en_fondo, data.modo, data.desde, data.hasta)
    auditar(db, u, 'corrida', request, modo=data.modo, en_fondo=True)
    db.commit()
    return {'id': None, 'nota': 'Corrida en proceso: descarga del GFS y modelo (≈3 min).', 'en_proceso': True}


def _dia_hora(d):
    from .risk import DIAS
    return f"{DIAS[d.weekday()][:3]} {d:%d/%m %H}:00"


@app.get('/api/corridas/{cid}/meta')
def corrida_meta(cid: int, u: Usuario = Depends(usuario_actual), db: Session = Depends(get_db)):
    c = corrida_o_404(db, cid if cid > 0 else None)
    d = cargar_corrida(c)
    times = d['times'].astype(str)
    st = static()
    return dict(id=c.id, fuente=c.fuente, nota=c.nota, referencia=c.referencia,
                referencia_lima=utc_a_lima(c.referencia).strftime('%Y-%m-%d %H:%M'),
                horas=[dict(utc=t, lima=_dia_hora(utc_a_lima(t))) for t in times],
                esquinas=esquinas(st), rangos=RANGOS,
                dominio=dict(lat=[float(st['wrf_lats'].min()), float(st['wrf_lats'].max())],
                             lon=[float(st['wrf_lons'].min()), float(st['wrf_lons'].max())]))


@app.get('/api/corridas/{cid}/mapa.png')
def mapa_png(cid: int, capa: str = Query('riesgo', pattern='^(riesgo|T|RH|viento)$'),
             hora: int = Query(0, ge=0, le=1000), fuente: str = Query('modelo', pattern='^(modelo|base)$'),
             u: Usuario = Depends(usuario_actual), db: Session = Depends(get_db)):
    c = corrida_o_404(db, cid if cid > 0 else None)
    d = cargar_corrida(c)
    Y = d['Y'] if fuente == 'modelo' else d['Yb']
    hora = min(hora, len(Y) - 1)
    if capa == 'riesgo':
        Z = d['bu'] if fuente == 'modelo' else d['bu_base']
    elif capa == 'T':
        Z = Y[hora, ..., 1] - 273.15
    elif capa == 'RH':
        Z = Y[hora, ..., 0]
    else:
        Z = np.hypot(Y[hora, ..., 2], Y[hora, ..., 3])
    vmin, vmax = RANGOS[capa]
    pal = 'riesgo' if capa == 'riesgo' else capa
    return Response(png_rgba(colorear(Z, pal, vmin, vmax, alpha=185)), media_type='image/png',
                    headers={'Cache-Control': 'private, max-age=600'})


@app.get('/api/corridas/{cid}/viento')
def viento_vectores(cid: int, hora: int = Query(0, ge=0, le=1000), paso: int = Query(4, ge=2, le=10),
                    u: Usuario = Depends(usuario_actual), db: Session = Depends(get_db)):
    """Flechas de viento del modelo (submuestreadas) como GeoJSON."""
    c = corrida_o_404(db, cid if cid > 0 else None)
    d = cargar_corrida(c)
    Y = d['Y'][min(hora, len(d['Y']) - 1)]
    st = static()
    feats = []
    for i in range(paso // 2, 70, paso):
        for j in range(paso // 2, 35, paso):
            uu, vv = float(Y[i, j, 2]), float(Y[i, j, 3])
            feats.append({'type': 'Feature', 'geometry': {'type': 'Point', 'coordinates': [float(st['wrf_lons'][j]), float(st['wrf_lats'][i])]},
                          'properties': {'vel': round(math.hypot(uu, vv), 2),
                                         'rumbo': round((math.degrees(math.atan2(uu, vv)) + 360) % 360, 1)}})
    return {'type': 'FeatureCollection', 'features': feats}


# ---------------------------------------------------------------------------
# Parcelas, riesgo y comparador
# ---------------------------------------------------------------------------
@app.get('/api/parcelas')
def parcelas(corrida: int | None = None, u: Usuario = Depends(usuario_actual), db: Session = Depends(get_db)):
    c = corrida_o_404(db, corrida)
    rs = {r.parcela_id: r for r in db.query(RiesgoParcelaDia).filter_by(corrida_id=c.id)}
    orden = {'APLICAR': 0, 'VIGILAR': 1, 'NO HACE FALTA': 2, None: 3}
    out = [_parcela_json(p, rs.get(p.id)) for p in _parcelas_visibles(db, u).all()]
    out.sort(key=lambda x: (orden.get(x['nivel'], 3), -(x['acumulado'] or 0)))
    return out


def _serie(Y, times, i, j, lluvia=None):
    return [dict(t=utc_a_lima(t).strftime('%Y-%m-%dT%H:%M'), rh=round(float(Y[k, i, j, 0]), 1),
                 t_c=round(float(Y[k, i, j, 1]) - 273.15, 2),
                 viento=round(math.hypot(float(Y[k, i, j, 2]), float(Y[k, i, j, 3])) * 3.6, 1),
                 lluvia=round(float(lluvia[k]), 2) if lluvia is not None else None)
            for k, t in enumerate(times)]


@app.get('/api/parcelas/{pid}')
def parcela_detalle(pid: int, corrida: int | None = None, u: Usuario = Depends(usuario_actual),
                    db: Session = Depends(get_db)):
    p = _parcelas_visibles(db, u).filter(Parcela.id == pid).first()
    if not p:
        raise HTTPException(404, 'Parcela no encontrada')
    c = corrida_o_404(db, corrida)
    r = db.query(RiesgoParcelaDia).filter_by(corrida_id=c.id, parcela_id=p.id).first()
    d = cargar_corrida(c)
    times = d['times'].astype(str)
    lp = {tuple(k): n for n, k in enumerate(d['lluvia_pix'].tolist())} if len(d['lluvia_pix']) else {}
    ll = d['lluvia'][lp[(p.pixel_i, p.pixel_j)]] if (p.pixel_i, p.pixel_j) in lp else None
    aps = db.query(Aplicacion).filter_by(parcela_id=p.id).order_by(Aplicacion.fecha.desc()).limit(10).all()
    return dict(parcela=_parcela_json(p, r), referencia=utc_a_lima(c.referencia).strftime('%Y-%m-%dT%H:%M'),
                resultado=r.resultado if r else None, resultado_base=r.resultado_base if r else None,
                serie=_serie(d['Y'], times, p.pixel_i, p.pixel_j, ll),
                serie_base=_serie(d['Yb'], times, p.pixel_i, p.pixel_j),
                aplicaciones=[dict(fecha=a.fecha.isoformat(), fuente=a.fuente) for a in aps])


@app.get('/api/comparador')
def comparador(corrida: int | None = None, u: Usuario = Depends(usuario_actual), db: Session = Depends(get_db)):
    """Dos parcelas cercanas a distinta altitud: lo que diría el GFS sin modelo vs. nuestro modelo a 3 km."""
    c = corrida_o_404(db, corrida)
    rs = {r.parcela_id: r for r in db.query(RiesgoParcelaDia).filter_by(corrida_id=c.id)}
    ps = [p for p in _parcelas_visibles(db, u).all() if p.id in rs]
    mejor, best = None, -1
    for a in ps:
        for b in ps:
            if a.id >= b.id:
                continue
            dist = math.hypot((a.lat - b.lat) * 111, (a.lon - b.lon) * 110)
            if dist > 25:
                continue
            ra, rb = rs[a.id], rs[b.id]
            distinto = ra.nivel != rb.nivel
            igual_base = ra.resultado_base['rancha']['nivel'] == rb.resultado_base['rancha']['nivel']
            score = abs(a.altitud - b.altitud) / 100 + (20 if distinto else 0) + (10 if igual_base else 0)
            if score > best:
                mejor, best = (a, b), score
    if not mejor:
        return {'pares': []}
    a, b = sorted(mejor, key=lambda p: p.altitud)
    return {'pares': [dict(parcela=_parcela_json(p, rs[p.id]), modelo=rs[p.id].resultado,
                           base=rs[p.id].resultado_base) for p in (a, b)]}


# ---------------------------------------------------------------------------
# Indicadores, técnico y reportes
# ---------------------------------------------------------------------------
@app.get('/api/kpis')
def kpis(u: Usuario = Depends(usuario_actual), db: Session = Depends(get_db)):
    c = ultima_corrida(db)
    pids = [p.id for p in _parcelas_visibles(db, u).all()]
    rs = db.query(RiesgoParcelaDia).filter(RiesgoParcelaDia.corrida_id == (c.id if c else -1),
                                           RiesgoParcelaDia.parcela_id.in_(pids)).all()
    activos = (db.query(Agricultor).filter(Agricultor.activo.is_(True))
               .filter(True if u.rol == 'superadmin' else Agricultor.institucion_id == u.inst).count())
    alto = sum(r.nivel == 'APLICAR' for r in rs)
    alertas = db.query(Mensaje).filter(Mensaje.direccion == 'out', Mensaje.plantilla.like('alerta%')).count()
    fumig = db.query(Aplicacion).filter(Aplicacion.parcela_id.in_(pids)).count()
    # Fumigaciones evitadas (estimado): calendario fijo semanal vs. recomendaciones "APLICAR" del sistema
    semanas = 1
    evitadas = max(0, len(pids) * semanas - alto)
    return dict(productores_activos=activos, parcelas=len(pids), riesgo_alto=alto,
                pct_riesgo_alto=round(100 * alto / max(1, len(rs)), 1),
                vigilar=sum(r.nivel == 'VIGILAR' for r in rs), alertas_enviadas=alertas,
                fumigaciones_reportadas=fumig, fumigaciones_evitadas_estimadas=evitadas,
                reportes_pendientes=db.query(ReporteCampo).filter_by(estado='pendiente').count(),
                corrida=dict(id=c.id, fuente=c.fuente, nota=c.nota,
                             referencia_lima=utc_a_lima(c.referencia).strftime('%d/%m %H:%M')) if c else None)


def _niveles_previos(db, c) -> dict[int, str]:
    prev = (db.query(Corrida).filter(Corrida.id < c.id, Corrida.estado == 'ok').order_by(Corrida.id.desc()).first()
            if c else None)
    return {r.parcela_id: r.nivel for r in db.query(RiesgoParcelaDia).filter_by(corrida_id=prev.id)} if prev else {}


ORDEN_NIVEL = {'APLICAR': 3, 'VIGILAR': 2, 'NO HACE FALTA': 1}


@app.get('/api/tecnico/visitas')
def visitas(u: Usuario = Depends(requiere('superadmin', 'admin', 'tecnico')), db: Session = Depends(get_db)):
    """Chacras por prioridad: riesgo de rancha + foto sin revisar + pedido de hablar con la técnica + helada
    − distancia a la base (Huaraz). `motivos` explica por qué cada chacra está en su lugar."""
    c = ultima_corrida(db)
    rs = {r.parcela_id: r for r in db.query(RiesgoParcelaDia).filter_by(corrida_id=c.id)} if c else {}
    previos = _niveles_previos(db, c)
    desde = datetime.now(timezone.utc) - timedelta(hours=24)
    pidieron = {m.agricultor_id for m in db.query(Mensaje).filter(Mensaje.plantilla == 'derivar_tecnico',
                                                                  Mensaje.creado >= desde)}
    out = []
    for p in _parcelas_visibles(db, u).all():
        r = rs.get(p.id)
        nrep = db.query(ReporteCampo).filter_by(parcela_id=p.id, estado='pendiente').count()
        dist = math.hypot((p.lat + 9.528) * 111, (p.lon + 77.528) * 110)
        niv = ORDEN_NIVEL.get(r.nivel if r else '', 0)
        hel = ((r.resultado.get('helada') or {}).get('nivel') if r else None)
        hablar = p.agricultor_id in pidieron
        motivos = []
        if hablar:
            motivos.append('Pidió hablar con la técnica')
        if nrep:
            motivos.append('Foto sin revisar' if nrep == 1 else f'{nrep} fotos sin revisar')
        if r and r.nivel == 'APLICAR':
            motivos.append('Rancha ALTO')
        elif r and r.nivel == 'VIGILAR':
            motivos.append('Rancha MEDIO')
        if hel in ('ALERTA', 'VIGILANCIA'):
            motivos.append('Posible helada')
        ant = previos.get(p.id)
        tendencia = (0 if not (r and ant) else (ORDEN_NIVEL[r.nivel] > ORDEN_NIVEL[ant]) - (ORDEN_NIVEL[r.nivel] < ORDEN_NIVEL[ant]))
        if tendencia > 0:
            motivos.append('El riesgo subió')
        prioridad = (niv * 10 + nrep * 15 + (r.acumulado if r else 0) / 5 - dist / 10 + 20 * hablar
                     + {'ALERTA': 8, 'VIGILANCIA': 4}.get(hel, 0))
        out.append(dict(_parcela_json(p, r), reportes_pendientes=nrep, distancia_km=round(dist, 1),
                        prioridad=round(prioridad, 1), motivos=motivos, tendencia=tendencia, pidio_hablar=hablar))
    out.sort(key=lambda x: -x['prioridad'])
    return out


@app.get('/api/resumen')
def resumen(u: Usuario = Depends(requiere('superadmin', 'admin', 'tecnico')), db: Session = Depends(get_db)):
    """Página de inicio: qué hacer hoy (fotos, helada, visitas), riesgo de 3 días y lo que hizo el bot."""
    from .bot import DIAS_CORTO
    c = ultima_corrida(db)
    pids = {p.id for p in _parcelas_visibles(db, u).all()}
    rs = [r for r in db.query(RiesgoParcelaDia).filter_by(corrida_id=c.id if c else -1) if r.parcela_id in pids]
    hoy = utc_a_lima(c.referencia).replace(tzinfo=None) if c else datetime.now(LIMA).replace(tzinfo=None)
    # Riesgo de los próximos 3 días: acumulado de hoy + unidades de riesgo pronosticadas día a día
    dias = []
    for k in range(3):
        f = (hoy + timedelta(days=k)).strftime('%Y-%m-%d')
        n = {'ALTO': 0, 'MEDIO': 0, 'BAJO': 0}
        for r in rs:
            ra = r.resultado['rancha']
            fut = sum(d['bu'] for d in r.resultado['dias'] if hoy.strftime('%Y-%m-%d') < d['fecha'] <= f)
            a = ra['acumulado'] + fut
            if k == 0:
                nv = {'APLICAR': 'ALTO', 'VIGILAR': 'MEDIO'}.get(r.nivel, 'BAJO')
            else:
                nv = 'ALTO' if a > ra['umbral'] else 'MEDIO' if a > ra['umbral'] * 0.7 else 'BAJO'
            n[nv] += 1
        d = hoy + timedelta(days=k)
        dias.append(dict(etiqueta='Hoy' if k == 0 else f'{DIAS_CORTO[d.weekday()]} {d.day}', **n))
    cambio = dias[-1]['ALTO'] - dias[0]['ALTO']
    frase = (f'Mañana y pasado suben a {dias[-1]["ALTO"]} chacras en ALTO por la humedad pronosticada.' if cambio > 0
             else f'Bajan a {dias[-1]["ALTO"]} chacras en ALTO en los próximos días.' if cambio < 0
             else 'El riesgo se mantiene parecido en los próximos 3 días.')
    # Pendientes de hoy
    fotos = db.query(ReporteCampo).filter_by(estado='pendiente').order_by(ReporteCampo.creado).all()
    nombres = []
    for f in fotos[:3]:
        ag = db.get(Agricultor, f.agricultor_id) if f.agricultor_id else None
        nombres.append((ag.nombre or f'···{ag.telefono_ultimos4}').replace(' (ficticio)', '') if ag else 'Sin nombre')
    heladas = [(r, r.resultado['helada']) for r in rs
               if (r.resultado.get('helada') or {}).get('nivel') in ('ALERTA', 'VIGILANCIA')]
    fria = min(heladas, key=lambda x: x[1]['t_min'], default=None)
    vis = [v for v in visitas(u, db) if v['motivos']][:4]
    pend = []
    if fotos:
        mas_antigua = fotos[0].creado if fotos[0].creado.tzinfo else fotos[0].creado.replace(tzinfo=timezone.utc)
        pend.append(dict(tipo='fotos', n=len(fotos), titulo=f'Revisar {len(fotos)} foto{"s" if len(fotos) > 1 else ""} de campo',
                         texto=f'{", ".join(nombres)}{"…" if len(fotos) > 3 else ""} · la más antigua de las '
                               f'{mas_antigua.astimezone(LIMA):%H:%M}', accion='Revisar', href='/reportes'))
    if heladas:
        p = db.get(Parcela, fria[0].parcela_id)
        pend.append(dict(tipo='helada', n=len(heladas), titulo=f'Helada esta noche en {len(heladas)} chacra{"s" if len(heladas) > 1 else ""}',
                         texto=f'El bot avisa a las 4:30 p. m. · la más fría: {p.nombre if p else ""} ({fria[1]["t_min"]:.0f} °C)',
                         accion='Ver lista', href='/heladas'))
    if vis:
        pend.append(dict(tipo='visitas', n=len(vis), titulo=f'Confirmar {len(vis)} visita{"s" if len(vis) > 1 else ""} de mañana',
                         texto='Ordenadas por prioridad', accion='Planificar', href='/chacras'))
    # Lo que hizo el bot hoy
    inicio = datetime.now(LIMA).replace(hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc)
    hoy_ms = db.query(Mensaje).filter(Mensaje.creado >= inicio).order_by(Mensaje.id.desc()).all()
    alertas = [m for m in hoy_ms if m.direccion == 'out' and (m.plantilla or '').startswith('alerta')]
    eventos = []
    for m in hoy_ms:
        if m.plantilla not in ('derivar_tecnico', 'alerta_rancha_sube', 'alerta_rancha_sin_ventana', 'alerta_helada',
                               'alerta_vecinal', 'foto_recibida', 'pausar'):
            continue
        ag = db.get(Agricultor, m.agricultor_id) if m.agricultor_id else None
        quien = (ag.nombre or f'···{ag.telefono_ultimos4}').replace(' (ficticio)', '') if ag else 'Productor'
        txt = {'derivar_tecnico': 'pidió hablar con la técnica', 'foto_recibida': 'envió una foto',
               'pausar': 'pausó sus alertas', 'alerta_vecinal': 'recibió aviso de rancha cercana',
               'alerta_helada': 'recibió aviso de helada'}.get(m.plantilla, 'recibió alerta de rancha')
        eventos.append(dict(texto=f'{quien} {txt}', t=_hora_local(m.creado), urgente=m.plantilla == 'derivar_tecnico'))
    eventos.sort(key=lambda e: not e['urgente'])
    return dict(corrida_lima=utc_a_lima(c.referencia).strftime('%H:%M') if c else None,
                fecha=datetime.now(LIMA).strftime('%d/%m/%Y'),
                pendientes=pend, dias=dias, frase=frase, visitas=vis,
                bot=dict(alertas=len(alertas), pidieron_hablar=sum(e['urgente'] for e in eventos),
                         eventos=eventos[:6]))


@app.get('/api/reportes')
def reportes(u: Usuario = Depends(requiere('superadmin', 'admin', 'tecnico')), db: Session = Depends(get_db)):
    c = ultima_corrida(db)
    rs = db.query(ReporteCampo).order_by(ReporteCampo.creado.desc()).limit(100).all()
    out = []
    for r in rs:
        p = db.get(Parcela, r.parcela_id) if r.parcela_id else None
        ag = db.get(Agricultor, r.agricultor_id) if r.agricultor_id else None
        rg = db.query(RiesgoParcelaDia).filter_by(corrida_id=c.id, parcela_id=p.id).first() if (c and p) else None
        # Lo que escribió el agricultor justo antes de enviar la foto
        msg = None
        if ag:
            from .bot import COMANDOS, _sin_tildes
            for m in (db.query(Mensaje).filter(Mensaje.agricultor_id == ag.id, Mensaje.direccion == 'in',
                                               Mensaje.creado <= r.creado).order_by(Mensaje.id.desc()).limit(4)):
                if m.texto in ('[foto]', '[ubicación]', '') or _sin_tildes(m.texto) in COMANDOS:
                    continue
                if ag.consentimiento and m.creado.replace(tzinfo=None) <= ag.consentimiento.replace(tzinfo=None):
                    break                                # mensajes del registro (nombre, caserío, «acepto»)
                msg = m.texto
                break
        out.append(dict(id=r.id, parcela_id=r.parcela_id, lat=r.lat, lon=r.lon, tipo=r.tipo, estado=r.estado,
                        foto=bool(r.foto), creado=r.creado.isoformat(), diagnostico=r.diagnostico,
                        agricultor=(ag.nombre or f'···{ag.telefono_ultimos4}').replace(' (ficticio)', '') if ag else None,
                        telefono=f'··· {ag.telefono_ultimos4}' if ag else None,
                        caserio=p.caserio.nombre if p and p.caserio else None,
                        distrito=p.caserio.distrito if p and p.caserio else None,
                        altitud=round(p.altitud) if p else None, celda=[p.pixel_i, p.pixel_j] if p else None,
                        variedad=p.variedad if p else None, nivel=rg.nivel if rg else None,
                        porque=rg.resultado.get('porque') if rg else None, mensaje=msg))
    return out


@app.get('/api/reportes/{rid}/foto')
def foto_reporte(rid: int, u: Usuario = Depends(requiere('superadmin', 'admin', 'tecnico')),
                 db: Session = Depends(get_db)):
    r = db.get(ReporteCampo, rid)
    if not r or not r.foto:
        raise HTTPException(404, 'Sin foto')
    ruta = S.PHOTOS_DIR / r.foto
    if r.foto.replace('.', '').isalnum() and ruta.is_file():
        return FileResponse(ruta)
    from .imagenes import hoja_de_prueba          # fotos del simulador: ilustración marcada como prueba
    return FileResponse(hoja_de_prueba(), media_type='image/png')


class ValidarIn(BaseModel):
    estado: str = Field(pattern='^(confirmado|descartado|otra_foto)$')
    nota: str | None = Field(default=None, max_length=200)
    avisar_vecinos: bool = True
    visita: str | None = Field(default=None, max_length=60)


@app.get('/api/reportes/{rid}/vecinos')
def vecinos_reporte(rid: int, u: Usuario = Depends(requiere('superadmin', 'admin', 'tecnico')),
                    db: Session = Depends(get_db)):
    """Vista previa: cuántas chacras recibirían el aviso vecinal si se confirma el reporte."""
    r = db.get(ReporteCampo, rid)
    if not r:
        raise HTTPException(404, 'Reporte no encontrado')
    vecinos, hacia = vecinos_a_sotavento(db, r)
    return {'n': len(vecinos), 'rumbo_viento': round(hacia),
            'distancias_km': sorted(round(d, 1) for _, d, _ in vecinos)}


@app.patch('/api/reportes/{rid}')
def validar_reporte(rid: int, data: ValidarIn, request: Request,
                    u: Usuario = Depends(requiere('superadmin', 'admin', 'tecnico')), db: Session = Depends(get_db)):
    r = db.get(ReporteCampo, rid)
    if not r:
        raise HTTPException(404, 'Reporte no encontrado')
    if r.estado != 'pendiente':
        raise HTTPException(409, 'Este reporte ya fue revisado')
    r.estado, r.validado_por = data.estado, u.id
    if data.nota:
        r.diagnostico = data.nota
    auditar(db, u, 'validar_reporte', request, id=rid, estado=data.estado)
    db.commit()
    notificar_validacion(db, r, db.get(UsuarioPanel, u.id), data.nota, data.visita)
    vecinos = alerta_vecinal(db, r) if data.estado == 'confirmado' and data.avisar_vecinos else []
    return {'ok': True, 'alertas_vecinales': vecinos}


@app.get('/api/alertas-vecinales')
def alertas_vecinales(u: Usuario = Depends(usuario_actual), db: Session = Depends(get_db)):
    av = db.query(AlertaVecinal).order_by(AlertaVecinal.id.desc()).limit(50).all()
    return [dict(id=a.id, reporte_id=a.reporte_id, parcela_id=a.parcela_id, distancia_km=round(a.distancia_km, 2),
                 rumbo_viento=round(a.rumbo_viento)) for a in av]


@app.post('/api/alertas/enviar')
def enviar_alertas_ep(request: Request, todas: bool = False, u: Usuario = Depends(requiere('superadmin', 'admin')),
                      db: Session = Depends(get_db)):
    n = enviar_alertas(db, solo_cambios=not todas)
    auditar(db, u, 'enviar_alertas', request, n=n)
    db.commit()
    return {'enviadas': n}


# ---------------------------------------------------------------------------
# WhatsApp: webhook (Twilio) y simulador del panel
# ---------------------------------------------------------------------------
@app.post('/api/webhook/whatsapp')
async def webhook_whatsapp(request: Request, db: Session = Depends(get_db)):
    form = dict(await request.form())
    if S.MESSAGING_PROVIDER == 'twilio':
        url = S.PUBLIC_BASE_URL.rstrip('/') + '/api/webhook/whatsapp'
        if not firma_twilio_valida(url, {k: str(v) for k, v in form.items()}, request.headers.get('X-Twilio-Signature', '')):
            raise HTTPException(403, 'Firma inválida')
    elif not S.DEBUG:
        raise HTTPException(403, 'Webhook deshabilitado')
    tel = str(form.get('From', '')).replace('whatsapp:', '')
    if not tel:
        raise HTTPException(422, 'Falta remitente')
    lat, lon = form.get('Latitude'), form.get('Longitude')
    foto = None
    if int(form.get('NumMedia', 0) or 0) > 0:
        foto = 'twilio:' + str(form.get('MediaUrl0', ''))[:250]
    manejar_mensaje(db, tel, str(form.get('Body', ''))[:500], float(lat) if lat else None,
                    float(lon) if lon else None, foto)
    return Response('<Response></Response>', media_type='application/xml')


@app.get('/api/webhook/meta')
def webhook_meta_verificar(request: Request):
    """Verificación del webhook al configurarlo en Meta (hub.mode, hub.verify_token, hub.challenge)."""
    q = request.query_params
    if (q.get('hub.mode') == 'subscribe' and S.META_WA_VERIFY_TOKEN
            and hmac_eq(q.get('hub.verify_token', ''), S.META_WA_VERIFY_TOKEN)):
        return Response(q.get('hub.challenge', ''), media_type='text/plain')
    raise HTTPException(403, 'Token de verificación inválido')


def hmac_eq(a: str, b: str) -> bool:
    import hmac as _h
    return _h.compare_digest(a.encode(), b.encode())


@app.post('/api/webhook/meta')
async def webhook_meta(request: Request, db: Session = Depends(get_db)):
    from .whatsapp_meta import descargar_media, firma_valida, leer_mensajes, vistos
    cuerpo = await request.body()
    if not firma_valida(cuerpo, request.headers.get('X-Hub-Signature-256')):
        raise HTTPException(403, 'Firma inválida')
    import json as _json
    try:
        payload = _json.loads(cuerpo)
    except ValueError:
        raise HTTPException(400, 'JSON inválido')
    for m in leer_mensajes(payload):
        if not vistos.nuevo(m['id']):
            continue
        foto = None
        if m['media_id']:
            try:
                datos, mime = descargar_media(m['media_id'])
                nombre = f"{secrets.token_hex(12)}.{'png' if 'png' in mime else 'jpg'}"
                (S.PHOTOS_DIR / nombre).write_bytes(datos)
                foto = nombre
            except Exception as e:
                log.warning('no se pudo descargar la foto: %s', type(e).__name__)
                foto = 'meta:no-descargada'
        manejar_mensaje(db, m['telefono'], m['texto'][:500], m['lat'], m['lon'], foto)
    return {'ok': True}                                  # Meta exige 200 rápido; reintenta si no


class SimIn(BaseModel):
    telefono: str = Field(min_length=6, max_length=20)
    texto: str = Field(default='', max_length=500)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lon: float | None = Field(default=None, ge=-180, le=180)
    foto: bool = False


@app.post('/api/simulador/mensaje')
def simulador(data: SimIn, u: Usuario = Depends(requiere('superadmin', 'admin', 'tecnico')),
              db: Session = Depends(get_db)):
    """Simula un mensaje de WhatsApp de un agricultor (demo sin Twilio)."""
    foto = f'simulada:{secrets.token_hex(4)}' if data.foto else None
    return {'respuestas': manejar_mensaje(db, data.telefono, data.texto, data.lat, data.lon, foto)}


@app.get('/api/simulador/conversacion')
def conversacion(telefono: str = Query(min_length=6, max_length=20),
                 u: Usuario = Depends(requiere('superadmin', 'admin', 'tecnico')), db: Session = Depends(get_db)):
    from .security import hash_telefono
    ag = db.query(Agricultor).filter_by(telefono_hash=hash_telefono(telefono)).first()
    if not ag:
        return []
    ms = db.query(Mensaje).filter_by(agricultor_id=ag.id).order_by(Mensaje.id).all()
    return [dict(dir=m.direccion, texto=m.texto, clave=m.plantilla, extra=m.extra or {},
                 t=_hora_local(m.creado)) for m in ms]


def _hora_local(t: datetime) -> str:
    t = t if t.tzinfo else t.replace(tzinfo=timezone.utc)
    return t.astimezone(LIMA).strftime('%H:%M')


class EscenarioIn(BaseModel):
    telefono: str = Field(min_length=6, max_length=20)
    tipo: str = Field(pattern='^(rancha|rancha_sin_ventana|helada|vecinal|fuera_servicio|de_vuelta)$')


@app.post('/api/simulador/escenario')
def simulador_escenario(data: EscenarioIn, u: Usuario = Depends(requiere('superadmin', 'admin', 'tecnico')),
                        db: Session = Depends(get_db)):
    """Muestra en el simulador un aviso que el sistema envía por su cuenta (sin esperar la hora programada)."""
    from . import bot as B
    from .security import hash_telefono, normalizar_telefono
    ag = db.query(Agricultor).filter_by(telefono_hash=hash_telefono(normalizar_telefono(data.telefono))).first()
    if not ag or not ag.parcelas or ag.estado_bot not in ('activo', 'pausado'):
        raise HTTPException(409, 'Primero completa el registro en el simulador')
    p = ag.parcelas[0]
    tel = normalizar_telefono(data.telefono)
    if data.tipo == 'fuera_servicio':
        FALLA_SIMULADA['activa'] = True
        return {'respuestas': manejar_mensaje(db, tel, 'HOY')}
    if data.tipo == 'de_vuelta':
        FALLA_SIMULADA['activa'] = False
        ag.datos_bot = {**(ag.datos_bot or {}), 'fuera_servicio': True}
        db.commit()
        return {'enviadas': B.avisar_de_vuelta(db)}
    r = B.riesgo_actual(db, p.id)
    if r is None:
        raise HTTPException(409, 'Aún no hay pronóstico')
    if data.tipo in ('rancha', 'rancha_sin_ventana'):
        res = dict(r.resultado)
        if B.nivel_rancha(r) == 'BAJO':          # para la demo se muestra el aviso de subida a ALTO
            res['rancha'] = {**res['rancha'], 'nivel': 'APLICAR'}
        if data.tipo == 'rancha_sin_ventana':
            res['ventana'] = []
        elif not res.get('ventana'):             # ejemplo de ventana si el pronóstico no trae ninguna
            ref = utc_a_lima(B.ultima_corrida(db).referencia).replace(tzinfo=None)   # mañana según la corrida
            ini = ref.replace(hour=7, minute=0, second=0, microsecond=0) + timedelta(days=1)
            res['ventana'] = [dict(inicio=ini.isoformat(), fin=(ini + timedelta(hours=3)).isoformat(), horas=3,
                                   viento_kmh=7.0, t_media=12.0, texto='')]
        falso = RiesgoParcelaDia(nivel=res['rancha']['nivel'], resultado=res)
        clave, texto, extra = B.mensaje_rancha(db, ag, p, falso, None)
        B.enviar(db, ag, tel, texto, clave, extra=extra)
    elif data.tipo == 'helada':
        res = dict(r.resultado)
        h = res.get('helada') or {}
        if h.get('nivel') not in ('ALERTA', 'VIGILANCIA'):
            res['helada'] = {**h, 'nivel': 'ALERTA', 't_min': min(h.get('t_min', -1.0), -1.0),
                             'hora': h.get('hora') or (utc_a_lima(B.ultima_corrida(db).referencia).replace(
                                 tzinfo=None, hour=5, minute=0, second=0, microsecond=0) + timedelta(days=1)).isoformat()}
        falso = RiesgoParcelaDia(nivel=r.nivel, resultado=res)
        nh = B.nivel_helada(falso)
        t = datetime.fromisoformat(res['helada']['hora'])
        texto = B.plantilla(db, 'alerta_helada', ag.idioma, emoji=B.EMOJI[nh], nivel=nh,
                            tmin=f"{res['helada']['t_min']:.0f}", hora=B._hora_txt(t))
        B.enviar(db, ag, tel, texto, 'alerta_helada',
                 extra={'imagen': B.imagen_helada(db, p, falso), 'pie': B.PIE_SENAMHI,
                        'botones': ['Hablar con técnico']})
    elif data.tipo == 'vecinal':
        import math as _m
        dist, hacia = 2.4, 200.0
        img = B.imagenes.vecinal(B._lugar(db, p), B._fecha_corta(db), dist, hacia, 20.0)
        B.enviar(db, ag, tel, B.plantilla(db, 'alerta_vecinal', ag.idioma, dist=f'{dist:.0f}'), 'alerta_vecinal',
                 extra={'imagen': img, 'pie': B.PIE_VECINAL, 'botones': ['Enviar foto', 'Hablar con técnico']})
    db.commit()
    return {'ok': True}


@app.get('/api/media/{nombre}')
def media(nombre: str):
    """Imágenes de encabezado de los mensajes (nombre aleatorio; WhatsApp las descarga sin sesión)."""
    import re as _re
    from .imagenes import DIR
    if not _re.fullmatch(r'[0-9a-f]{20}\.png', nombre) or not (DIR / nombre).is_file():
        raise HTTPException(404, 'No encontrado')
    return FileResponse(DIR / nombre, media_type='image/png', headers={'Cache-Control': 'public, max-age=86400'})


@app.get('/api/caserios')
def caserios(u: Usuario = Depends(usuario_actual), db: Session = Depends(get_db)):
    return [dict(id=c.id, nombre=c.nombre, distrito=c.distrito, provincia=c.provincia, lat=c.lat, lon=c.lon,
                 verificado=c.verificado) for c in db.query(Caserio).order_by(Caserio.nombre)]


def _escena(c: Corrida, hora: int | None) -> dict:
    """Relieve y campos del modelo a 3 km para la vista 3D (grilla 70×35, fila 0 = sur)."""
    d = cargar_corrida(c)
    st = static()
    times = d['times'].astype(str)
    if hora is None:
        idx = np.where(times == c.referencia)[0]
        hora = int(idx[0]) if len(idx) else 0
    hora = min(max(hora, 0), len(times) - 1)
    Y, Yb = d['Y'][hora], d['Yb'][hora]
    r = lambda a, n=2: np.round(np.asarray(a, np.float64), n).ravel().tolist()  # noqa: E731
    return dict(corrida=c.id, fuente=c.fuente, hora=hora, utc=times[hora],
                lima=_dia_hora(utc_a_lima(times[hora])), filas=int(Y.shape[0]), cols=int(Y.shape[1]),
                lat=[float(st['wrf_lats'].min()), float(st['wrf_lats'].max())],
                lon=[float(st['wrf_lons'].min()), float(st['wrf_lons'].max())],
                dem=r(st['dem'], 0), t=r(Y[..., 1] - 273.15), rh=r(Y[..., 0], 1), u=r(Y[..., 2]), v=r(Y[..., 3]),
                t_base=r(Yb[..., 1] - 273.15), riesgo=r(d['bu'], 1))


@app.get('/api/corridas/{cid}/escena')
def escena(cid: int, hora: int | None = Query(None, ge=0, le=1000),
           u: Usuario = Depends(usuario_actual), db: Session = Depends(get_db)):
    return _escena(corrida_o_404(db, cid if cid > 0 else None), hora)


@app.get('/api/publico/escena')
def escena_publica(db: Session = Depends(get_db)):
    """Escena 3D de la última corrida para la portada: solo campos del modelo y relieve, sin datos de productores."""
    c = ultima_corrida(db)
    if not c:
        raise HTTPException(404, 'No hay corridas todavía')
    return _escena(c, None)


@app.get('/api/salud')
def salud(db: Session = Depends(get_db)):
    c = ultima_corrida(db)
    return {'ok': True, 'ultima_corrida': c.id if c else None}


from .gestion import router as _gestion  # noqa: E402  (endpoints de gestión, heladas, reportes e historial)
app.include_router(_gestion)
