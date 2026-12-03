"""Bot de WhatsApp: registro (idioma → consentimiento → ubicación → variedad) y comandos.

Los mensajes salen por un MessagingProvider: 'simulado' (guarda en la BD, lo usa el simulador del
panel), 'twilio' (WhatsApp vía Twilio) o 'telegram' (respaldo, pendiente).
"""
from __future__ import annotations

import logging
import math
from datetime import datetime, timedelta, timezone

import httpx
import numpy as np

from . import settings as S
from .catalogos import NIVEL_EMOJI, PLANTILLAS_ES
from .models import (Agricultor, Aplicacion, Caserio, Corrida, Mensaje, Parcela, Plantilla, ReporteCampo,
                     RiesgoParcelaDia)
from .pipeline import LIMA, cargar_corrida, dentro_del_dominio, pixel_de, static, utc_a_lima
from .security import cifrar, hash_telefono, normalizar_telefono

log = logging.getLogger('ranchaalerta.bot')
VARIEDAD_OPC = {'1': 'yungay', '2': 'canchan', '3': 'unica', '4': 'nativa', '5': 'otra'}
COSTO_WHATSAPP_USD = 0.0085           # referencia de costo por mensaje de plantilla (estimado)


# ---------------------------------------------------------------------------
# Proveedores de mensajería
# ---------------------------------------------------------------------------
class MessagingProvider:
    canal = 'base'

    def enviar(self, telefono: str, texto: str) -> None:
        raise NotImplementedError


class SimuladoProvider(MessagingProvider):
    canal = 'simulado'

    def enviar(self, telefono, texto):
        pass                                   # el mensaje queda en la tabla `mensaje`


class TwilioProvider(MessagingProvider):
    canal = 'whatsapp'

    def enviar(self, telefono, texto):
        url = f'https://api.twilio.com/2010-04-01/Accounts/{S.TWILIO_ACCOUNT_SID}/Messages.json'
        r = httpx.post(url, auth=(S.TWILIO_ACCOUNT_SID, S.TWILIO_AUTH_TOKEN), timeout=20,
                       data={'From': S.TWILIO_WHATSAPP_FROM, 'To': f'whatsapp:{telefono}', 'Body': texto[:1500]})
        r.raise_for_status()


class MetaProvider(MessagingProvider):
    """WhatsApp Cloud API. Texto libre solo dentro de 24 h desde el último mensaje del agricultor;
    fuera de esa ventana, plantillas aprobadas (ver whatsapp_meta.py y docs/WHATSAPP_META.md)."""
    canal = 'whatsapp'

    def enviar(self, telefono, texto):
        from .whatsapp_meta import enviar_texto
        enviar_texto(telefono, texto)

    def enviar_plantilla(self, telefono, nombre, params):
        from .whatsapp_meta import enviar_plantilla
        enviar_plantilla(telefono, nombre, params)


def proveedor() -> MessagingProvider:
    if S.MESSAGING_PROVIDER == 'meta':
        return MetaProvider()
    return TwilioProvider() if S.MESSAGING_PROVIDER == 'twilio' else SimuladoProvider()


# ---------------------------------------------------------------------------
# Plantillas
# ---------------------------------------------------------------------------
def plantilla(db, clave: str, idioma: str, **kw) -> str:
    texto = None
    if idioma == 'qu':
        p = db.query(Plantilla).filter_by(clave=clave, idioma='qu', validado=True).first()
        texto = p.texto if p else None
    if texto is None:
        p = db.query(Plantilla).filter_by(clave=clave, idioma='es').first()
        texto = p.texto if p else PLANTILLAS_ES[clave]
    try:
        return texto.format(**kw)
    except (KeyError, IndexError):
        return texto


# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------
def haversine_km(lat1, lon1, lat2, lon2):
    R = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * R * math.asin(math.sqrt(a))


def caserio_mas_cercano(db, lat, lon):
    return min(db.query(Caserio).all(), key=lambda c: haversine_km(lat, lon, c.lat, c.lon), default=None)


def ultima_corrida(db):
    return db.query(Corrida).filter_by(estado='ok').order_by(Corrida.id.desc()).first()


def riesgo_actual(db, parcela_id):
    c = ultima_corrida(db)
    if not c:
        return None
    return db.query(RiesgoParcelaDia).filter_by(corrida_id=c.id, parcela_id=parcela_id).first()


def params_alerta(db, ag: Agricultor, r: RiesgoParcelaDia) -> list[str]:
    """Variables de la plantilla de Meta `alerta_rancha`: fecha, nivel, porqué, ventana."""
    res = r.resultado
    c = ultima_corrida(db)
    fecha = utc_a_lima(c.referencia).strftime('%d/%m') if c else datetime.now(LIMA).strftime('%d/%m')
    v = res.get('ventana') or []
    vent = '; '.join(b['texto'] for b in v[:2]) if v else 'sin un buen momento en las próximas 72 h'
    return [fecha, NIVEL_EMOJI.get(res['rancha']['nivel'], res['rancha']['nivel']), res['porque'], vent]


def texto_alerta(db, ag: Agricultor, r: RiesgoParcelaDia) -> str:
    res = r.resultado
    v = res.get('ventana') or []
    vent = (plantilla(db, 'ventana', ag.idioma, bloques='; '.join(b['texto'] for b in v[:2])) if v
            else plantilla(db, 'sin_ventana', ag.idioma))
    h = res.get('helada') or {}
    hel = plantilla(db, 'helada', ag.idioma, texto=h['texto']) if h.get('nivel') in ('ALERTA', 'VIGILANCIA') else ''
    c = ultima_corrida(db)
    fecha = utc_a_lima(c.referencia).strftime('%d/%m') if c else datetime.now(LIMA).strftime('%d/%m')
    return plantilla(db, 'alerta', ag.idioma, fecha=fecha,
                     nivel=NIVEL_EMOJI.get(res['rancha']['nivel'], res['rancha']['nivel']),
                     porque=res['porque'], ventana=vent, helada=hel)


def texto_pronostico(db, ag: Agricultor, p: Parcela) -> str:
    c = ultima_corrida(db)
    if not c:
        return 'Aún no hay pronóstico disponible.'
    d = cargar_corrida(c)
    times, Y = d['times'].astype(str), d['Y']
    ref = int(np.searchsorted(times, c.referencia))
    dias = {}
    for k in range(ref, min(len(times), ref + 72)):
        f = utc_a_lima(times[k])
        rh, T, u, v = Y[k, p.pixel_i, p.pixel_j]
        from .risk import DIAS
        dd = dias.setdefault(f"{DIAS[f.weekday()].capitalize()} {f:%d/%m}", dict(tmin=99, tmax=-99, rh=[], vmax=0))
        dd['tmin'] = min(dd['tmin'], T - 273.15); dd['tmax'] = max(dd['tmax'], T - 273.15)
        dd['rh'].append(rh); dd['vmax'] = max(dd['vmax'], math.hypot(u, v) * 3.6)
    lineas = [f"• {k}: {v['tmin']:.0f}–{v['tmax']:.0f} °C · humedad {np.mean(v['rh']):.0f}% · viento hasta "
              f"{v['vmax']:.0f} km/h" for k, v in list(dias.items())[:3]]
    return plantilla(db, 'pronostico', ag.idioma, altitud=f'{p.altitud:.0f}', dias='\n'.join(lineas))


def registrar_mensaje(db, ag, direccion, texto, clave=None):
    db.add(Mensaje(agricultor_id=ag.id if ag else None, direccion=direccion, canal=proveedor().canal,
                   plantilla=clave, texto=texto, costo_usd=COSTO_WHATSAPP_USD if direccion == 'out' else 0.0))


PLANTILLA_META = {'alerta': lambda: S.META_TEMPLATE_ALERTA, 'vecinal': lambda: S.META_TEMPLATE_VECINAL}


def en_ventana_24h(db, ag: Agricultor) -> bool:
    if ag is None:
        return False
    m = (db.query(Mensaje).filter_by(agricultor_id=ag.id, direccion='in').order_by(Mensaje.id.desc()).first())
    if not m:
        return False
    t = m.creado if m.creado.tzinfo else m.creado.replace(tzinfo=timezone.utc)
    return datetime.now(timezone.utc) - t < timedelta(hours=23, minutes=50)


def enviar(db, ag: Agricultor, telefono: str, texto: str, clave: str | None = None, params: list | None = None):
    prov = proveedor()
    try:
        if isinstance(prov, MetaProvider) and not en_ventana_24h(db, ag):
            if clave in PLANTILLA_META and params:
                prov.enviar_plantilla(telefono, PLANTILLA_META[clave](), params)
            else:                                # fuera de la ventana solo se permiten plantillas
                registrar_mensaje(db, ag, 'out', '[no enviado: fuera de la ventana de 24 h] ' + texto, clave)
                return
        else:
            prov.enviar(telefono, texto)
    except Exception as e:                      # no se pierde el registro si el proveedor falla
        log.warning('fallo al enviar: %s', type(e).__name__)
    registrar_mensaje(db, ag, 'out', texto, clave)


# ---------------------------------------------------------------------------
# Conversación
# ---------------------------------------------------------------------------
def manejar_mensaje(db, telefono: str, texto: str = '', lat: float | None = None, lon: float | None = None,
                    foto: str | None = None) -> list[str]:
    """Procesa un mensaje entrante y devuelve las respuestas enviadas."""
    tel = normalizar_telefono(telefono)
    th = hash_telefono(tel)
    ag = db.query(Agricultor).filter_by(telefono_hash=th).first()
    texto = (texto or '').strip()
    cmd = texto.upper()
    out: list[tuple[str, str]] = []

    def responder(clave, **kw):
        out.append((clave, plantilla(db, clave, ag.idioma if ag else 'es', **kw)))

    if ag is None:
        ag = Agricultor(telefono_cifrado=cifrar(tel), telefono_hash=th, telefono_ultimos4=tel[-4:],
                        estado_bot='idioma', datos_bot={})
        db.add(ag); db.flush()
        registrar_mensaje(db, ag, 'in', texto or '[ubicación]')
        responder('bienvenida')
    else:
        registrar_mensaje(db, ag, 'in', texto or ('[ubicación]' if lat is not None else '[foto]'))
        if not ag.activo and cmd in ('HOLA', 'INICIO'):
            ag.activo, ag.estado_bot = True, 'idioma'
            responder('bienvenida')
        elif cmd == 'BAJA':
            ag.activo, ag.estado_bot = False, 'baja'
            ag.nombre, ag.consentimiento = None, None
            for p in ag.parcelas:
                p.lat, p.lon = round(p.lat, 2), round(p.lon, 2)     # se conserva solo la zona aproximada
            responder('baja')
        elif ag.estado_bot == 'idioma':
            if cmd in ('1', '2'):
                ag.idioma = 'es' if cmd == '1' else 'qu'
                ag.estado_bot = 'consentimiento'
                responder('consentimiento')
            else:
                responder('bienvenida')
        elif ag.estado_bot == 'consentimiento':
            if cmd in ('SI', 'SÍ', 'ARI'):
                ag.consentimiento = datetime.now(timezone.utc)
                ag.estado_bot = 'ubicacion'
                responder('ubicacion', lista=_lista_caserios(db))
            elif cmd == 'NO':
                ag.estado_bot = 'baja'; ag.activo = False
                responder('baja')
            else:
                responder('consentimiento')
        elif ag.estado_bot == 'ubicacion':
            if lat is None and cmd.isdigit():
                cs = _caserios_ordenados(db)
                k = int(cmd) - 1
                if 0 <= k < len(cs):
                    lat, lon = cs[k].lat, cs[k].lon
            if lat is not None and dentro_del_dominio(lat, lon):
                ag.datos_bot = {'lat': lat, 'lon': lon}
                ag.estado_bot = 'variedad'
                responder('variedad')
            elif lat is not None:
                responder('fuera_dominio')
            else:
                responder('ubicacion', lista=_lista_caserios(db))
        elif ag.estado_bot == 'variedad':
            if cmd in VARIEDAD_OPC:
                import config_rancha as C
                var = VARIEDAD_OPC[cmd]
                lat, lon = ag.datos_bot['lat'], ag.datos_bot['lon']
                i, j = pixel_de(lat, lon)
                cas = caserio_mas_cercano(db, lat, lon)
                p = Parcela(agricultor_id=ag.id, lat=lat, lon=lon, caserio_id=cas.id if cas else None,
                            pixel_i=i, pixel_j=j, altitud=float(static()['dem'][i, j]), variedad=var,
                            clase=C.VARIEDADES[var])
                db.add(p); db.flush()
                ag.estado_bot, ag.datos_bot = 'activo', {}
                responder('registrado', caserio=cas.nombre if cas else '—', altitud=f'{p.altitud:.0f}',
                          menu=plantilla(db, 'menu', ag.idioma))
                r = riesgo_actual(db, p.id)
                if r is None:
                    from .pipeline import calcular_riesgo  # riesgo de la nueva parcela con la última corrida
                    c = ultima_corrida(db)
                    if c:
                        _riesgo_parcela_nueva(db, c, p)
                        r = riesgo_actual(db, p.id)
                if r:
                    out.append(('alerta', texto_alerta(db, ag, r)))
            else:
                responder('variedad')
        elif ag.estado_bot == 'esperando_foto' and (foto or lat is not None):
            p = ag.parcelas[0] if ag.parcelas else None
            rep = ReporteCampo(agricultor_id=ag.id, parcela_id=p.id if p else None,
                               lat=p.lat if p else lat, lon=p.lon if p else lon, tipo='rancha', foto=foto)
            db.add(rep)
            ag.estado_bot = 'activo'
            r = riesgo_actual(db, p.id) if p else None
            responder('foto_recibida', nivel=(NIVEL_EMOJI.get(r.nivel, r.nivel) if r else 'sin datos'))
        else:   # activo
            p = ag.parcelas[0] if ag.parcelas else None
            if cmd == '1' and p:
                db.add(Aplicacion(parcela_id=p.id, fecha=datetime.now(timezone.utc), fuente='whatsapp'))
                responder('fumigue')
            elif cmd == '2':
                ag.estado_bot = 'esperando_foto'
                responder('vi_rancha')
            elif cmd == '3':
                ag.quiere_audio = True
                responder('audio')
            elif cmd == '4' and p:
                out.append(('pronostico', texto_pronostico(db, ag, p)))
            elif cmd in ('AYUDA', 'MENU', 'MENÚ', 'HOLA'):
                responder('ayuda', menu=plantilla(db, 'menu', ag.idioma))
            elif foto and p:
                ag.estado_bot = 'esperando_foto'
                return manejar_mensaje(db, telefono, '', foto=foto)
            else:
                responder('no_entendi', menu=plantilla(db, 'menu', ag.idioma))
    for clave, t in out:
        enviar(db, ag, tel, t, clave)
    db.commit()
    return [t for _, t in out]


def _riesgo_parcela_nueva(db, c: Corrida, p: Parcela):
    from .pipeline import serie_parcela
    from .risk import evaluar_parcela
    d = cargar_corrida(c)
    times = d['times'].astype(str)
    hoy = utc_a_lima(c.referencia).replace(tzinfo=None)
    r = evaluar_parcela(serie_parcela(d['Y'], times, p.pixel_i, p.pixel_j), p.clase, hoy, None)
    rb = evaluar_parcela(serie_parcela(d['Yb'], times, p.pixel_i, p.pixel_j), p.clase, hoy, None)
    db.add(RiesgoParcelaDia(corrida_id=c.id, parcela_id=p.id, nivel=r['rancha']['nivel'],
                            acumulado=r['rancha']['acumulado'], resultado=r, resultado_base=rb))
    db.flush()


def _caserios_ordenados(db):
    return db.query(Caserio).order_by(Caserio.provincia, Caserio.nombre).all()


def _lista_caserios(db):
    return '\n'.join(f'{k + 1}. {c.nombre} ({c.provincia})' for k, c in enumerate(_caserios_ordenados(db)))


# ---------------------------------------------------------------------------
# Envío de alertas (06:00) y alerta vecinal
# ---------------------------------------------------------------------------
def enviar_alertas(db, solo_cambios: bool = True) -> int:
    from .security import descifrar
    c = ultima_corrida(db)
    if not c:
        return 0
    prev = (db.query(Corrida).filter(Corrida.id < c.id, Corrida.estado == 'ok')
            .order_by(Corrida.id.desc()).first())
    n = 0
    for ag in db.query(Agricultor).filter_by(activo=True, estado_bot='activo').all():
        for p in ag.parcelas:
            r = riesgo_actual(db, p.id)
            if not r:
                continue
            if solo_cambios and prev:
                rp = db.query(RiesgoParcelaDia).filter_by(corrida_id=prev.id, parcela_id=p.id).first()
                if rp and rp.nivel == r.nivel:
                    continue
            enviar(db, ag, descifrar(ag.telefono_cifrado), texto_alerta(db, ag, r), 'alerta',
                   params=params_alerta(db, ag, r))
            n += 1
    db.commit()
    return n


def alerta_vecinal(db, reporte: ReporteCampo) -> list[dict]:
    """HEURÍSTICA: parcelas a sotavento (viento medio del MODELO en las próximas horas) dentro de un radio."""
    import config_rancha as C
    from .security import descifrar
    c = ultima_corrida(db)
    if not c:
        return []
    d = cargar_corrida(c)
    times = d['times'].astype(str)
    ref = int(np.searchsorted(times, c.referencia))
    i, j = pixel_de(reporte.lat, reporte.lon)
    seg = d['Y'][ref:ref + C.VECINAL_HORAS_VIENTO, i, j]
    u, v = float(seg[:, 2].mean()), float(seg[:, 3].mean())
    hacia = (math.degrees(math.atan2(u, v)) + 360) % 360          # rumbo hacia donde va el viento (0 = norte)
    out = []
    for p in db.query(Parcela).all():
        if p.id == reporte.parcela_id:
            continue
        dist = haversine_km(reporte.lat, reporte.lon, p.lat, p.lon)
        if dist > C.VECINAL_RADIO_KM or dist < 1e-3:
            continue
        rumbo = (math.degrees(math.atan2(math.radians(p.lon - reporte.lon) * math.cos(math.radians(p.lat)),
                                         math.radians(p.lat - reporte.lat))) + 360) % 360
        dif = abs((rumbo - hacia + 180) % 360 - 180)
        if dif <= C.VECINAL_SECTOR_GRADOS:
            r = riesgo_actual(db, p.id)
            if r and r.nivel == 'NO HACE FALTA':
                r.nivel = 'VIGILAR'
            from .models import AlertaVecinal
            db.add(AlertaVecinal(reporte_id=reporte.id, parcela_id=p.id, distancia_km=dist, rumbo_viento=hacia))
            ag = p.agricultor
            if ag.activo:
                enviar(db, ag, descifrar(ag.telefono_cifrado),
                       plantilla(db, 'vecinal', ag.idioma, dist=f'{dist:.1f}'), 'vecinal',
                       params=[f'{dist:.1f}'])
            out.append(dict(parcela_id=p.id, distancia_km=round(dist, 2)))
    db.commit()
    return out
