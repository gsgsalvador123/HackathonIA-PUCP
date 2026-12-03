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
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlalchemy.orm import Session

from . import settings as S
from .bot import alerta_vecinal, enviar_alertas, manejar_mensaje, ultima_corrida
from .catalogos import NIVEL_EMOJI
from .db import Base, SessionLocal, engine, get_db
from .models import (Agricultor, AlertaVecinal, Aplicacion, Auditoria, Caserio, Corrida, Mensaje, Parcela,
                     ReporteCampo, RiesgoParcelaDia, UsuarioPanel)
from .pipeline import LIMA, cargar_corrida, ejecutar_corrida, static, utc_a_lima
from .raster import RANGOS, colorear, esquinas, png_rgba
from .security import (COOKIE, SecurityMiddleware, crear_token, firma_twilio_valida, ip_cliente, leer_token,
                       normalizar_telefono, verify_password)

logging.basicConfig(level=logging.INFO, format='%(asctime)s %(name)s %(levelname)s %(message)s')
log = logging.getLogger('ranchaalerta')

Base.metadata.create_all(engine)

app = FastAPI(title='RanchaAlerta API', version='0.1.0',
              docs_url='/api/docs' if S.DEBUG else None, redoc_url=None, openapi_url='/api/openapi.json' if S.DEBUG else None)
app.add_middleware(SecurityMiddleware)
app.add_middleware(CORSMiddleware, allow_origins=S.ALLOWED_ORIGINS, allow_credentials=True,
                   allow_methods=['GET', 'POST', 'PATCH'], allow_headers=['Content-Type', 'X-RA-CSRF'])


# ---------------------------------------------------------------------------
# Autenticación y roles
# ---------------------------------------------------------------------------
class Usuario(BaseModel):
    id: int
    rol: str
    inst: int | None


def usuario_actual(request: Request) -> Usuario:
    tok = request.cookies.get(COOKIE)
    if not tok:
        raise HTTPException(401, 'No autenticado')
    p = leer_token(tok)
    return Usuario(id=int(p['sub']), rol=p['rol'], inst=p.get('inst'))


def requiere(*roles):
    def dep(u: Usuario = Depends(usuario_actual)):
        if u.rol not in roles:
            raise HTTPException(403, 'Sin permiso')
        return u
    return dep


def auditar(db, u: Usuario | None, accion: str, request: Request, **detalle):
    db.add(Auditoria(usuario_id=u.id if u else None, accion=accion, detalle=detalle, ip=ip_cliente(request)))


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
def corrida_o_404(db, corrida_id: int | None):
    c = db.get(Corrida, corrida_id) if corrida_id else ultima_corrida(db)
    if not c:
        raise HTTPException(404, 'No hay corridas todavía')
    return c


def _parcelas_visibles(db, u: Usuario):
    q = db.query(Parcela).join(Agricultor)
    if u.rol != 'superadmin':
        q = q.filter(Agricultor.institucion_id == u.inst)
    return q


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
def _parcela_json(p: Parcela, r: RiesgoParcelaDia | None):
    return dict(id=p.id, nombre=p.nombre, lat=p.lat, lon=p.lon, altitud=round(p.altitud), variedad=p.variedad,
                clase=p.clase, caserio=p.caserio.nombre if p.caserio else None,
                distrito=p.caserio.distrito if p.caserio else None,
                agricultor=(p.agricultor.nombre or f'Productor ···{p.agricultor.telefono_ultimos4}'),
                idioma=p.agricultor.idioma, activo=p.agricultor.activo,
                nivel=r.nivel if r else None, acumulado=r.acumulado if r else None,
                nivel_base=r.resultado_base['rancha']['nivel'] if r else None,
                ventana=(r.resultado.get('ventana') or [None])[0] if r else None,
                helada=r.resultado.get('helada') if r else None)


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
    alertas = db.query(Mensaje).filter(Mensaje.direccion == 'out', Mensaje.plantilla == 'alerta').count()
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


@app.get('/api/tecnico/visitas')
def visitas(u: Usuario = Depends(requiere('superadmin', 'admin', 'tecnico')), db: Session = Depends(get_db)):
    """Lista priorizada de chacras para visitar mañana: riesgo × reportes × cercanía a la base (Huaraz)."""
    c = ultima_corrida(db)
    rs = {r.parcela_id: r for r in db.query(RiesgoParcelaDia).filter_by(corrida_id=c.id)} if c else {}
    out = []
    for p in _parcelas_visibles(db, u).all():
        r = rs.get(p.id)
        nrep = db.query(ReporteCampo).filter_by(parcela_id=p.id, estado='pendiente').count()
        dist = math.hypot((p.lat + 9.528) * 111, (p.lon + 77.528) * 110)
        niv = {'APLICAR': 3, 'VIGILAR': 2, 'NO HACE FALTA': 1}.get(r.nivel if r else '', 0)
        prioridad = niv * 10 + nrep * 15 + (r.acumulado if r else 0) / 5 - dist / 10
        out.append(dict(_parcela_json(p, r), reportes_pendientes=nrep, distancia_km=round(dist, 1),
                        prioridad=round(prioridad, 1)))
    out.sort(key=lambda x: -x['prioridad'])
    return out


@app.get('/api/reportes')
def reportes(u: Usuario = Depends(requiere('superadmin', 'admin', 'tecnico')), db: Session = Depends(get_db)):
    rs = db.query(ReporteCampo).order_by(ReporteCampo.creado.desc()).limit(100).all()
    return [dict(id=r.id, parcela_id=r.parcela_id, lat=r.lat, lon=r.lon, tipo=r.tipo, estado=r.estado,
                 foto=bool(r.foto), creado=r.creado.isoformat()) for r in rs]


class ValidarIn(BaseModel):
    estado: str = Field(pattern='^(confirmado|descartado)$')


@app.patch('/api/reportes/{rid}')
def validar_reporte(rid: int, data: ValidarIn, request: Request,
                    u: Usuario = Depends(requiere('superadmin', 'admin', 'tecnico')), db: Session = Depends(get_db)):
    r = db.get(ReporteCampo, rid)
    if not r:
        raise HTTPException(404, 'Reporte no encontrado')
    r.estado, r.validado_por = data.estado, u.id
    auditar(db, u, 'validar_reporte', request, id=rid, estado=data.estado)
    db.commit()
    vecinos = alerta_vecinal(db, r) if data.estado == 'confirmado' else []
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
    return [dict(dir=m.direccion, texto=m.texto, t=m.creado.astimezone(LIMA).strftime('%H:%M')) for m in ms]


@app.get('/api/caserios')
def caserios(u: Usuario = Depends(usuario_actual), db: Session = Depends(get_db)):
    return [dict(id=c.id, nombre=c.nombre, distrito=c.distrito, provincia=c.provincia, lat=c.lat, lon=c.lon,
                 verificado=c.verificado) for c in db.query(Caserio).order_by(Caserio.nombre)]


@app.get('/api/salud')
def salud(db: Session = Depends(get_db)):
    c = ultima_corrida(db)
    return {'ok': True, 'ultima_corrida': c.id if c else None}
