"""Bot de WhatsApp: registro (idioma → nombre → ubicación → confirmación → permiso), menú 1–5 y avisos.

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
from . import imagenes
from .catalogos import (EMOJI, NIVEL_HELADA, NIVEL_RANCHA, PIE_AYUDA, PIE_SENAMHI, PIE_VECINAL, PLANTILLAS_ES,
                        TECNICO_DEMO)
from .models import (Agricultor, AlertaVecinal, Aplicacion, Caserio, Corrida, Mensaje, Parcela, Plantilla,
                     ReporteCampo, RiesgoParcelaDia, UsuarioPanel)
from .pipeline import LIMA, cargar_corrida, dentro_del_dominio, pixel_de, static, utc_a_lima
from .security import cifrar, hash_telefono, normalizar_telefono

log = logging.getLogger('ranchaalerta.bot')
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
# Plantillas y datos de la técnica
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
        texto = texto.format(**kw)
    except (KeyError, IndexError):
        pass
    return texto.replace('m.*.', 'm.*').replace('m..', 'm.')     # «a las 3 a. m.*.» → sin punto doble


def tecnico_de(db, ag: Agricultor | None) -> dict:
    """Técnica a cargo del agricultor: el usuario técnico de su institución (o la de la demo)."""
    t = dict(TECNICO_DEMO)
    q = db.query(UsuarioPanel).filter_by(rol='tecnico', activo=True)
    if ag is not None and ag.institucion_id:
        q = q.filter_by(institucion_id=ag.institucion_id)
    u = q.order_by(UsuarioPanel.id).first()
    if u:
        t['nombre'] = u.nombre
        t['corto'] = u.nombre.replace('Ing. ', '').split()[0]
    return t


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


def _sin_tildes(s: str) -> str:
    import unicodedata
    return ''.join(c for c in unicodedata.normalize('NFD', s.upper()) if unicodedata.category(c) != 'Mn').strip()


def buscar_caserio(db, texto: str):
    t = _sin_tildes(texto)
    if len(t) < 3:
        return None
    cs = db.query(Caserio).all()
    exacto = [c for c in cs if _sin_tildes(c.nombre) == t]
    if exacto:
        return exacto[0]
    parcial = [c for c in cs if t in _sin_tildes(c.nombre) or _sin_tildes(c.nombre) in t]
    return parcial[0] if parcial else None


def ultima_corrida(db):
    return db.query(Corrida).filter_by(estado='ok').order_by(Corrida.id.desc()).first()


def corrida_anterior(db, c: Corrida | None):
    if c is None:
        return None
    return (db.query(Corrida).filter(Corrida.id < c.id, Corrida.estado == 'ok')
            .order_by(Corrida.id.desc()).first())


def riesgo_actual(db, parcela_id):
    c = ultima_corrida(db)
    if not c:
        return None
    return db.query(RiesgoParcelaDia).filter_by(corrida_id=c.id, parcela_id=parcela_id).first()


# Interruptor del simulador para mostrar el mensaje "fuera de servicio" sin romper el servidor.
FALLA_SIMULADA = {'activa': False}


def servicio_ok(db) -> bool:
    if FALLA_SIMULADA['activa']:
        return False
    ult = db.query(Corrida).order_by(Corrida.id.desc()).first()
    return ult is None or ult.estado == 'ok'


def en_silencio(ahora: datetime | None = None) -> bool:
    """De 21:00 a 06:00 (Lima) no se envían avisos que nadie pidió; quedan en cola hasta las 06:00."""
    h = (ahora or datetime.now(LIMA)).astimezone(LIMA).hour
    return h >= 21 or h < 6


def _lugar(db, p: Parcela) -> str:
    c = db.get(Caserio, p.caserio_id) if p.caserio_id else None
    return c.nombre if c else 'tu chacra'


def _fecha_corta(db) -> str:
    c = ultima_corrida(db)
    f = utc_a_lima(c.referencia) if c else datetime.now(LIMA)
    return f'{DIAS_CORTO[f.weekday()]} {f.day} {MESES[f.month - 1]}'


DIAS_CORTO = ['Lun', 'Mar', 'Mié', 'Jue', 'Vie', 'Sáb', 'Dom']
DIAS_LARGO = ['lunes', 'martes', 'miércoles', 'jueves', 'viernes', 'sábado', 'domingo']
MESES = ['ene', 'feb', 'mar', 'abr', 'may', 'jun', 'jul', 'ago', 'set', 'oct', 'nov', 'dic']


def _hora_txt(dt: datetime) -> str:
    h = dt.hour % 12 or 12
    return f"{h}{':%02d' % dt.minute if dt.minute else ''} {'a. m.' if dt.hour < 12 else 'p. m.'}"


def _serie(db, c: Corrida, p: Parcela):
    from .pipeline import serie_parcela
    d = cargar_corrida(c)
    times = d['times'].astype(str)
    ll = None
    if 'lluvia_pix' in d:
        for n, (i, j) in enumerate(d['lluvia_pix'].reshape(-1, 2)):
            if int(i) == p.pixel_i and int(j) == p.pixel_j:
                ll = d['lluvia'][n]
                break
    return serie_parcela(d['Y'], times, p.pixel_i, p.pixel_j, ll)


def _bloques_dias(db, p: Parcela, r: RiesgoParcelaDia, n_dias: int = 3) -> list[tuple[str, list[str]]]:
    """Por día, 4 bloques de 6 h: ok (buen momento para aplicar) | lluvia | viento | frio | noche."""
    import config_rancha as C
    c = ultima_corrida(db)
    if not c:
        return []
    horas = _serie(db, c, p)
    hoy = utc_a_lima(c.referencia).replace(tzinfo=None, minute=0, second=0)
    aptas = set()
    for b in (r.resultado.get('ventana') or []):
        t = datetime.fromisoformat(b['inicio'])
        while t < datetime.fromisoformat(b['fin']):
            aptas.add(t); t += timedelta(hours=1)
    out = []
    for k in range(n_dias):
        dia = (hoy + timedelta(days=k)).date()
        bloques = []
        for q in range(4):
            hs = [h for h in horas if h.t.date() == dia and q * 6 <= h.t.hour < (q + 1) * 6]
            if not hs:
                bloques.append('noche'); continue
            if any(h.t in aptas for h in hs):
                bloques.append('ok')
            elif sum(h.lluvia for h in hs) > C.LLUVIA_MAX_MM:
                bloques.append('lluvia')
            elif min(h.tc for h in hs) <= C.HELADA_VIGILANCIA_C:
                bloques.append('frio')
            elif q in (1, 2) and max(h.viento for h in hs) > C.VIENTO_MAX_MS:
                bloques.append('viento')
            else:
                bloques.append('noche' if q in (0, 3) else 'lluvia' if max(h.rh for h in hs) >= 90 else 'viento')
        etiqueta = 'Hoy' if k == 0 else 'Mañana' if k == 1 else DIAS_CORTO[dia.weekday()]
        out.append((etiqueta, bloques))
    return out


def nivel_rancha(r: RiesgoParcelaDia | None) -> str:
    return NIVEL_RANCHA.get(r.nivel, 'BAJO') if r else 'BAJO'


def nivel_helada(r: RiesgoParcelaDia | None) -> str | None:
    h = (r.resultado.get('helada') or {}) if r else {}
    return NIVEL_HELADA.get(h.get('nivel'))


def texto_hoy(db, ag: Agricultor, p: Parcela, r: RiesgoParcelaDia | None) -> str:
    nv = nivel_rancha(r)
    tend = ''
    prev = corrida_anterior(db, ultima_corrida(db))
    if r and prev:
        rp = db.query(RiesgoParcelaDia).filter_by(corrida_id=prev.id, parcela_id=p.id).first()
        orden = {'BAJO': 0, 'MEDIO': 1, 'ALTO': 2}
        if rp and orden[nivel_rancha(rp)] < orden[nv]:
            tend = ' ⬆️ sube'
        elif rp and orden[nivel_rancha(rp)] > orden[nv]:
            tend = ' ⬇️ baja'
    nh = nivel_helada(r)
    if nh:
        h = r.resultado['helada']
        t = datetime.fromisoformat(h['hora'])
        hel = f"{EMOJI[nh]} Helada: *{nh}* · mínima {h['t_min']:.0f} °C a las {_hora_txt(t)}"
    else:
        hel = '🟢 Helada: sin riesgo'
    v = (r.resultado.get('ventana') or []) if r else []
    if v and nv != 'BAJO':
        t0, t1 = datetime.fromisoformat(v[0]['inicio']), datetime.fromisoformat(v[0]['fin'])
        hel += f"\n🕖 Mejor momento para aplicar: {DIAS_LARGO[t0.weekday()]} de {_hora_txt(t0)} a {_hora_txt(t1)}"
    return plantilla(db, 'hoy', ag.idioma, lugar=_lugar(db, p), altitud=f'{p.altitud:,.0f}'.replace(',', ' '),
                     emoji=EMOJI[nv], nivel=nv, tendencia=tend, helada=hel)


def texto_pronostico(db, ag: Agricultor, p: Parcela) -> str:
    c = ultima_corrida(db)
    horas = _serie(db, c, p)
    hoy = utc_a_lima(c.referencia).replace(tzinfo=None)
    lineas = []
    for k in range(3):
        dia = (hoy + timedelta(days=k)).date()
        hs = [h for h in horas if h.t.date() == dia]
        if not hs:
            continue
        ll = sum(h.lluvia for h in hs)
        cielo = '🌧️ lluvia' if ll > 1 else '🌦️ lluvia ligera' if ll > 0.2 else '☁️ nublado' \
            if np.mean([h.rh for h in hs]) > 80 else '☀️ seco'
        nom = 'Hoy' if k == 0 else 'Mañana' if k == 1 else DIAS_LARGO[dia.weekday()].capitalize()
        lineas.append(f"*{nom}:* {min(h.tc for h in hs):.0f} a {max(h.tc for h in hs):.0f} °C · {cielo}")
    return plantilla(db, 'pronostico', ag.idioma, lugar=_lugar(db, p),
                     altitud=f'{p.altitud:,.0f}'.replace(',', ' '), dias='\n'.join(lineas))


def imagen_franja(db, p: Parcela, r: RiesgoParcelaDia | None, titulo: str) -> str | None:
    if r is None:
        return None
    try:
        return imagenes.franja(_lugar(db, p), _fecha_corta(db), titulo, nivel_rancha(r), _bloques_dias(db, p, r))
    except Exception as e:                       # la imagen nunca bloquea el mensaje
        log.warning('no se pudo generar la imagen: %s', type(e).__name__)
        return None


def imagen_helada(db, p: Parcela, r: RiesgoParcelaDia) -> str | None:
    c = ultima_corrida(db)
    try:
        horas = _serie(db, c, p)
        h = r.resultado['helada']
        t_min = datetime.fromisoformat(h['hora'])
        ini = t_min.replace(hour=18) - (timedelta(days=1) if t_min.hour < 18 else timedelta())
        serie = [(f'{x.t:%H}', x.tc) for x in horas if ini <= x.t <= ini + timedelta(hours=13)]
        if serie and abs(min(t for _, t in serie) - h['t_min']) > 0.5:   # ejemplo del simulador: se desplaza la curva
            d = h['t_min'] - min(t for _, t in serie)
            serie = [(k, t + d) for k, t in serie]
        return imagenes.helada(_lugar(db, p), _fecha_corta(db), nivel_helada(r) or 'MEDIO', serie)
    except Exception as e:
        log.warning('no se pudo generar la imagen: %s', type(e).__name__)
        return None


# ---------------------------------------------------------------------------
# Registro y envío
# ---------------------------------------------------------------------------
def registrar_mensaje(db, ag, direccion, texto, clave=None, extra=None):
    db.add(Mensaje(agricultor_id=ag.id if ag else None, direccion=direccion, canal=proveedor().canal,
                   plantilla=clave, texto=texto, extra=extra or None,
                   costo_usd=COSTO_WHATSAPP_USD if direccion == 'out' else 0.0))


PLANTILLA_META = {'alerta_rancha_sube': lambda: S.META_TEMPLATE_ALERTA,
                  'alerta_rancha_sin_ventana': lambda: S.META_TEMPLATE_ALERTA,
                  'alerta_vecinal': lambda: S.META_TEMPLATE_VECINAL}


def en_ventana_24h(db, ag: Agricultor) -> bool:
    if ag is None:
        return False
    m = (db.query(Mensaje).filter_by(agricultor_id=ag.id, direccion='in').order_by(Mensaje.id.desc()).first())
    if not m:
        return False
    t = m.creado if m.creado.tzinfo else m.creado.replace(tzinfo=timezone.utc)
    return datetime.now(timezone.utc) - t < timedelta(hours=23, minutes=50)


def texto_plano(texto: str, extra: dict | None) -> str:
    """Versión para proveedores que solo envían texto: pie y botones van como líneas al final."""
    e = extra or {}
    t = texto
    if e.get('botones'):
        t += '\n\n' + ' · '.join(f'*{b}*' for b in e['botones'])
    if e.get('pie'):
        t += f"\n_{e['pie']}_"
    return t


def enviar(db, ag: Agricultor, telefono: str, texto: str, clave: str | None = None, params: list | None = None,
           extra: dict | None = None, proactivo: bool = False):
    """Envía un mensaje. `extra`: imagen de encabezado, pie, botones de respuesta rápida, botón de llamada.
    Los avisos proactivos entre 21:00 y 06:00 quedan en cola (se envían a las 06:00)."""
    extra = {k: v for k, v in (extra or {}).items() if v}
    if proactivo and en_silencio():
        extra['en_cola'] = True
        registrar_mensaje(db, ag, 'out', texto, clave, extra)
        return
    prov = proveedor()
    try:
        if isinstance(prov, MetaProvider) and not en_ventana_24h(db, ag):
            if clave in PLANTILLA_META and params:
                prov.enviar_plantilla(telefono, PLANTILLA_META[clave](), params)
            else:                                # fuera de la ventana solo se permiten plantillas
                registrar_mensaje(db, ag, 'out', '[no enviado: fuera de la ventana de 24 h] ' + texto, clave, extra)
                return
        elif not isinstance(prov, SimuladoProvider):
            prov.enviar(telefono, texto_plano(texto, extra))
    except Exception as e:                      # no se pierde el registro si el proveedor falla
        log.warning('fallo al enviar: %s', type(e).__name__)
    registrar_mensaje(db, ag, 'out', texto, clave, extra)


def enviar_cola(db) -> int:
    """06:00: envía los avisos que quedaron en cola durante la noche."""
    from .security import descifrar
    n = 0
    for m in db.query(Mensaje).filter_by(direccion='out').all():
        if not (m.extra or {}).get('en_cola') or m.agricultor_id is None:
            continue
        ag = db.get(Agricultor, m.agricultor_id)
        e = dict(m.extra); e.pop('en_cola', None)
        db.delete(m); db.flush()
        if ag and ag.activo and ag.estado_bot == 'activo':
            enviar(db, ag, descifrar(ag.telefono_cifrado), m.texto, m.plantilla, extra=e)
            n += 1
    db.commit()
    return n


# ---------------------------------------------------------------------------
# Conversación
# ---------------------------------------------------------------------------
SI = {'SI', 'SÍ', 'ARI', 'ACEPTO', 'SI, ES CORRECTO', 'SÍ, ES CORRECTO', 'CORRECTO', 'OK'}
NO = {'NO', 'MANA', 'NO ACEPTO', 'NO, CORREGIR', 'CORREGIR'}
MENU_LISTA = ['1 · Riesgo de hoy', '2 · Pronóstico de 3 días', '3 · Enviar foto de mi chacra',
              '4 · Hablar con mi técnico', '5 · Pausar alertas']
PALABRAS_PRODUCTO = ('PRODUCTO', 'DOSIS', 'FUNGICIDA', 'QUE APLICO', 'QUE ECHO', 'QUE LE ECHO', 'MANCOZEB',
                     'METALAXIL', 'CIMOXANIL', 'CUANTO ECHO', 'VENENO', 'REMEDIO')
COMANDOS = {'1': 'hoy', 'HOY': 'hoy', 'RIESGO': 'hoy', 'RIESGO DE HOY': 'hoy',
            '2': 'pron', 'PRONOSTICO': 'pron', 'PRONOSTICO DE 3 DIAS': 'pron',
            '3': 'foto', 'FOTO': 'foto', 'ENVIAR FOTO': 'foto', 'ENVIAR FOTO DE MI CHACRA': 'foto',
            '4': 'tec', 'TECNICO': 'tec', 'HABLAR CON TECNICO': 'tec', 'HABLAR CON MI TECNICO': 'tec',
            '5': 'pausar', 'PAUSAR': 'pausar', 'PAUSAR ALERTAS': 'pausar',
            'ACTIVAR': 'activar', 'AYUDA': 'ayuda', 'MENU': 'ayuda', 'HOLA': 'ayuda', 'OPCIONES': 'ayuda',
            'QUECHUA': 'quechua', 'RUNASIMI': 'quechua', 'APLIQUE': 'aplique', 'FUMIGUE': 'aplique',
            'YA APLIQUE': 'aplique', 'BAJA': 'baja'}


def manejar_mensaje(db, telefono: str, texto: str = '', lat: float | None = None, lon: float | None = None,
                    foto: str | None = None) -> list[str]:
    """Procesa un mensaje entrante y devuelve los textos de las respuestas enviadas."""
    tel = normalizar_telefono(telefono)
    th = hash_telefono(tel)
    ag = db.query(Agricultor).filter_by(telefono_hash=th).first()
    texto = (texto or '').strip()
    cmd = _sin_tildes(texto).rstrip('.!?¡¿ ')
    out: list[tuple[str, str, dict]] = []

    def responder(clave, extra=None, texto_listo=None, **kw):
        t = texto_listo if texto_listo is not None else plantilla(db, clave, ag.idioma if ag else 'es', **kw)
        out.append((clave, t, {k: v for k, v in (extra or {}).items() if v}))

    entrada = texto or ('[ubicación]' if lat is not None else '[foto]' if foto else '')
    if ag is None:
        ag = Agricultor(telefono_cifrado=cifrar(tel), telefono_hash=th, telefono_ultimos4=tel[-4:],
                        estado_bot='idioma', datos_bot={})
        db.add(ag); db.flush()
        registrar_mensaje(db, ag, 'in', entrada)
        responder('reg_bienvenida', {'botones': ['Español', 'Runasimi']})
    else:
        registrar_mensaje(db, ag, 'in', entrada, extra={'foto': True} if foto else None)
        _conversar(db, ag, cmd, texto, lat, lon, foto, responder)
    for clave, t, extra in out:
        enviar(db, ag, tel, t, clave, extra=extra)
    db.commit()
    return [t for _, t, _ in out]


def _conversar(db, ag: Agricultor, cmd, texto, lat, lon, foto, responder):
    est = ag.estado_bot
    datos = dict(ag.datos_bot or {})

    def guardar(**kw):
        datos.update(kw)
        ag.datos_bot = dict(datos)

    if est in ('baja', 'no_acepta'):
        if cmd in ('HOLA', 'INICIO', 'ACTIVAR'):
            ag.activo, ag.estado_bot, ag.datos_bot = True, 'idioma', {}
            responder('reg_bienvenida', {'botones': ['Español', 'Runasimi']})
        return
    if cmd == 'BAJA' and est not in ('idioma',):
        ag.activo, ag.estado_bot = False, 'baja'
        ag.nombre, ag.consentimiento = None, None
        for p in ag.parcelas:
            p.lat, p.lon = round(p.lat, 2), round(p.lon, 2)     # se conserva solo la zona aproximada
        responder('baja')
        return

    # --- Registro ---------------------------------------------------------
    if est == 'idioma':
        if cmd in ('1', 'ESPANOL', 'CASTELLANO'):
            ag.idioma = 'es'
        elif cmd in ('2', 'RUNASIMI', 'QUECHUA'):
            ag.idioma, ag.quiere_audio = 'qu', True
        else:
            responder('reg_bienvenida', {'botones': ['Español', 'Runasimi']})
            return
        ag.estado_bot = 'nombre'
        responder('reg_nombre')
        return
    if est == 'nombre':
        nombre = ' '.join(texto.split())[:60]
        if len(nombre) < 2 or foto or lat is not None:
            responder('reg_nombre')
            return
        guardar(nombre=nombre.title())
        ag.estado_bot = 'ubicacion'
        responder('reg_ubicacion', nombre=datos['nombre'].split()[0])
        return
    if est == 'ubicacion':
        cas = None
        if lat is not None:
            if not dentro_del_dominio(lat, lon):
                responder('fuera_dominio')
                return
            cas = caserio_mas_cercano(db, lat, lon)
        elif texto:
            cas = buscar_caserio(db, texto)
            if cas is None:
                ej = ', '.join(c.nombre for c in db.query(Caserio).order_by(Caserio.id).limit(3))
                responder('reg_caserio_no_encontrado', texto=texto[:40], ejemplos=ej)
                return
            lat, lon = cas.lat, cas.lon
        else:
            responder('reg_ubicacion', nombre=datos.get('nombre', '').split()[0] if datos.get('nombre') else '')
            return
        i, j = pixel_de(lat, lon)
        alt = float(static()['dem'][i, j])
        guardar(lat=lat, lon=lon, caserio_id=cas.id if cas else None, altitud=alt)
        ag.estado_bot = 'confirma'
        responder('reg_confirma_chacra', {'botones': ['Sí, es correcto', 'No, corregir']},
                  caserio=cas.nombre if cas else 'tu zona', distrito=cas.distrito if cas else '',
                  altitud=f'{alt:,.0f}'.replace(',', ' '))
        return
    if est == 'confirma':
        if cmd in SI or cmd.startswith('SI'):
            ag.estado_bot = 'permiso'
            responder('reg_permiso', {'botones': ['Acepto', 'No acepto']})
        elif cmd in NO or cmd.startswith('NO'):
            ag.estado_bot = 'ubicacion'
            responder('reg_ubicacion', nombre=datos.get('nombre', '').split()[0])
        else:
            responder('reg_confirma_chacra', {'botones': ['Sí, es correcto', 'No, corregir']},
                      caserio='tu zona', distrito='', altitud=f"{datos.get('altitud', 0):,.0f}".replace(',', ' '))
        return
    if est == 'permiso':
        if cmd in NO or cmd.startswith('NO'):
            ag.estado_bot, ag.activo, ag.datos_bot = 'no_acepta', False, {}
            responder('reg_no_acepta')
            return
        if not (cmd in SI or cmd.startswith('ACEPT')):
            responder('reg_permiso', {'botones': ['Acepto', 'No acepto']})
            return
        import config_rancha as C
        lat, lon = datos['lat'], datos['lon']
        i, j = pixel_de(lat, lon)
        cas = db.get(Caserio, datos['caserio_id']) if datos.get('caserio_id') else None
        p = Parcela(agricultor_id=ag.id, nombre=f'Chacra en {cas.nombre}' if cas else 'Mi chacra', lat=lat, lon=lon, caserio_id=datos.get('caserio_id'),
                    pixel_i=i, pixel_j=j, altitud=float(static()['dem'][i, j]), variedad='otra',
                    clase=C.VARIEDADES['otra'])
        db.add(p); db.flush()
        ag.nombre, ag.consentimiento = datos['nombre'], datetime.now(timezone.utc)
        ag.estado_bot, ag.activo, ag.datos_bot = 'activo', True, {}
        if not ag.institucion_id:
            u = db.query(UsuarioPanel).filter(UsuarioPanel.institucion_id.isnot(None)).first()
            ag.institucion_id = u.institucion_id if u else None
        c = ultima_corrida(db)
        if c and riesgo_actual(db, p.id) is None:
            _riesgo_parcela_nueva(db, c, p)
        r = riesgo_actual(db, p.id)
        hoy = texto_hoy(db, ag, p, r) if r else plantilla(db, 'sin_corrida', ag.idioma)
        responder('reg_listo', {'imagen': imagen_franja(db, p, r, 'Tu chacra hoy'), 'pie': PIE_SENAMHI},
                  nombre=ag.nombre.split()[0], hoy=hoy)
        return

    # --- Activo / pausado -----------------------------------------------------
    p = ag.parcelas[0] if ag.parcelas else None
    tec = tecnico_de(db, ag)
    accion = COMANDOS.get(cmd)
    if foto and p:
        _recibir_foto(db, ag, p, foto, tec, responder)
        return
    if est == 'esperando_foto' and accion is None:
        responder('foto_pedir')
        return
    if est == 'pausado' and accion not in ('activar', 'baja', 'tec'):
        responder('pausar')
        return
    if accion is not None or any(w in cmd for w in PALABRAS_PRODUCTO):
        guardar(no_entiende=0)
    if accion in ('hoy', 'pron', 'activar') and not servicio_ok(db):
        responder('fuera_servicio', {'llamar': tec['telefono']},
                  tecnico_completo=tec['nombre'], agencia=tec['agencia'])
        guardar(fuera_servicio=True)
        if accion == 'activar':
            ag.estado_bot = 'activo'
        return
    if accion in ('hoy', 'activar'):
        if accion == 'activar':
            ag.estado_bot = 'activo'
        c = ultima_corrida(db)
        r = riesgo_actual(db, p.id) if p else None
        if c and p and r is None:
            _riesgo_parcela_nueva(db, c, p)
            r = riesgo_actual(db, p.id)
        if not r:
            responder('sin_corrida')
            return
        botones = ['Pronóstico', 'Enviar foto', 'Hablar con técnico']
        extra = {'imagen': imagen_franja(db, p, r, 'Tu chacra hoy'), 'pie': PIE_SENAMHI, 'botones': botones}
        if accion == 'activar':
            responder('activar', extra, hoy=texto_hoy(db, ag, p, r))
        else:
            responder('hoy', extra, texto_listo=texto_hoy(db, ag, p, r))
    elif accion == 'pron' and p:
        if not ultima_corrida(db):
            responder('sin_corrida'); return
        r = riesgo_actual(db, p.id)
        responder('pronostico', {'imagen': imagen_franja(db, p, r, 'Próximos 3 días'), 'pie': PIE_SENAMHI,
                                 'botones': ['Riesgo de hoy', 'Hablar con técnico']},
                  texto_listo=texto_pronostico(db, ag, p))
    elif accion == 'foto':
        ag.estado_bot = 'esperando_foto'
        responder('foto_pedir')
    elif accion == 'tec':
        responder('derivar_tecnico', {'llamar': tec['telefono']}, tecnico=tec['corto'],
                  tecnico_completo=tec['nombre'], hora=datetime.now(LIMA).strftime('%H:%M'))
        guardar(derivado=datetime.now(timezone.utc).isoformat())
    elif accion == 'pausar':
        ag.estado_bot = 'pausado'
        responder('pausar', {'botones': ['Activar']})
    elif accion == 'ayuda':
        responder('ayuda', {'lista': MENU_LISTA, 'pie': PIE_AYUDA})
    elif accion == 'quechua':
        ag.quiere_audio = True
        responder('quechua')
    elif accion == 'aplique' and p:
        db.add(Aplicacion(parcela_id=p.id, fecha=datetime.now(timezone.utc), fuente='whatsapp'))
        responder('fumigue')
    elif any(w in cmd for w in PALABRAS_PRODUCTO):
        responder('productos', {'botones': ['Hablar con técnico', 'Riesgo de hoy']})
    else:
        n = int(datos.get('no_entiende', 0)) + 1
        guardar(no_entiende=n)
        if n >= 2:                               # segunda vez sin entender: pasa a la técnica
            guardar(no_entiende=0, derivado=datetime.now(timezone.utc).isoformat())
            responder('derivar_tecnico', {'llamar': tec['telefono']}, tecnico=tec['corto'],
                      tecnico_completo=tec['nombre'], hora=datetime.now(LIMA).strftime('%H:%M'))
        else:
            responder('no_entiende_1', {'botones': ['Riesgo de hoy', 'Pronóstico', 'Hablar con técnico']})


def _recibir_foto(db, ag, p, foto, tec, responder):
    rep = ReporteCampo(agricultor_id=ag.id, parcela_id=p.id, lat=p.lat, lon=p.lon, tipo='rancha', foto=foto)
    db.add(rep)
    ag.estado_bot = 'activo'
    responder('foto_recibida', tecnico=tec['corto'])


def _riesgo_parcela_nueva(db, c: Corrida, p: Parcela):
    from .risk import evaluar_parcela
    d = cargar_corrida(c)
    times = d['times'].astype(str)
    hoy = utc_a_lima(c.referencia).replace(tzinfo=None)
    from .pipeline import serie_parcela
    r = evaluar_parcela(_serie(db, c, p), p.clase, hoy, None)
    rb = evaluar_parcela(serie_parcela(d['Yb'], times, p.pixel_i, p.pixel_j), p.clase, hoy, None)
    db.add(RiesgoParcelaDia(corrida_id=c.id, parcela_id=p.id, nivel=r['rancha']['nivel'],
                            acumulado=r['rancha']['acumulado'], resultado=r, resultado_base=rb))
    db.flush()


# ---------------------------------------------------------------------------
# Avisos proactivos: rancha (06:00), helada (16:30), vecinal, foto revisada y foto sin respuesta
# ---------------------------------------------------------------------------
def _activos(db):
    return db.query(Agricultor).filter_by(activo=True, estado_bot='activo').all()


def _ventana_kw(db, r: RiesgoParcelaDia) -> dict | None:
    v = r.resultado.get('ventana') or []
    if not v:
        return None
    t0, t1 = datetime.fromisoformat(v[0]['inicio']), datetime.fromisoformat(v[0]['fin'])
    c = ultima_corrida(db)
    hoy = (utc_a_lima(c.referencia) if c else datetime.now(LIMA)).date()
    dia = 'hoy' if t0.date() == hoy else 'mañana' if t0.date() == hoy + timedelta(days=1) else DIAS_LARGO[t0.weekday()]
    return dict(dia=dia.capitalize(), ini=_hora_txt(t0), fin=_hora_txt(t1))


def mensaje_rancha(db, ag, p, r, rp) -> tuple[str, str, dict] | None:
    """Elige el aviso de rancha según el cambio de nivel y la ventana (o None si no hay nada que avisar)."""
    nv, ant = nivel_rancha(r), (nivel_rancha(rp) if rp else None)
    orden = {'BAJO': 0, 'MEDIO': 1, 'ALTO': 2}
    vk = _ventana_kw(db, r)
    extra = {'imagen': imagen_franja(db, p, r, 'Riesgo de rancha'), 'pie': PIE_SENAMHI}
    datos = dict(ag.datos_bot or {})
    if ant is None or orden[nv] > orden[ant]:
        if nv == 'BAJO':
            return None
        if vk:
            t = (plantilla(db, 'alerta_rancha_sube', ag.idioma, emoji=EMOJI[nv], nivel=nv) + '\n\n'
                 + plantilla(db, 'alerta_rancha_ventana', ag.idioma, **vk))
            extra['botones'] = ['Ya apliqué', 'Hablar con técnico']
            return 'alerta_rancha_sube', t, extra
        datos['sin_ventana'] = True; ag.datos_bot = datos
        extra['botones'] = ['Enviar foto', 'Hablar con técnico']
        return 'alerta_rancha_sin_ventana', plantilla(db, 'alerta_rancha_sin_ventana', ag.idioma,
                                                     emoji=EMOJI[nv], nivel=nv), extra
    if orden[nv] < orden[ant] and nv == 'BAJO':
        datos.pop('sin_ventana', None); ag.datos_bot = datos
        return 'rancha_baja', plantilla(db, 'rancha_baja', ag.idioma), {'pie': PIE_SENAMHI}
    if datos.get('sin_ventana') and vk and nv != 'BAJO':
        datos.pop('sin_ventana', None); ag.datos_bot = datos
        extra['botones'] = ['Ya apliqué', 'Hablar con técnico']
        return 'ventana_disponible', plantilla(db, 'ventana_disponible', ag.idioma, emoji=EMOJI[nv], nivel=nv,
                                               **vk), extra
    return None


def enviar_alertas(db, solo_cambios: bool = True) -> int:
    from .security import descifrar
    c = ultima_corrida(db)
    if not c:
        return 0
    prev = corrida_anterior(db, c)
    n = 0
    for ag in _activos(db):
        for p in ag.parcelas:
            r = riesgo_actual(db, p.id)
            if not r:
                continue
            rp = db.query(RiesgoParcelaDia).filter_by(corrida_id=prev.id, parcela_id=p.id).first() if prev else None
            m = mensaje_rancha(db, ag, p, r, rp if solo_cambios else None)
            if m is None:
                continue
            clave, texto, extra = m
            enviar(db, ag, descifrar(ag.telefono_cifrado), texto, clave, params=params_alerta(db, r),
                   extra=extra, proactivo=True)
            n += 1
    db.commit()
    return n


def params_alerta(db, r: RiesgoParcelaDia) -> list[str]:
    """Variables de la plantilla de Meta `alerta_rancha`: fecha, nivel, porqué, ventana."""
    nv = nivel_rancha(r)
    vk = _ventana_kw(db, r)
    vent = f"{vk['dia']} de {vk['ini']} a {vk['fin']}" if vk else 'sin un buen momento en los próximos 2 días'
    return [_fecha_corta(db), f'{EMOJI[nv]} {nv}', r.resultado.get('porque', ''), vent]


def enviar_heladas(db) -> int:
    """16:30: aviso de helada para esta noche (nivel ALTO o MEDIO)."""
    from .security import descifrar
    n = 0
    for ag in _activos(db):
        for p in ag.parcelas:
            r = riesgo_actual(db, p.id)
            nh = nivel_helada(r)
            if not nh:
                continue
            h = r.resultado['helada']
            t = datetime.fromisoformat(h['hora'])
            texto = plantilla(db, 'alerta_helada', ag.idioma, emoji=EMOJI[nh], nivel=nh, tmin=f"{h['t_min']:.0f}",
                              hora=_hora_txt(t))
            enviar(db, ag, descifrar(ag.telefono_cifrado), texto, 'alerta_helada', proactivo=True,
                   extra={'imagen': imagen_helada(db, p, r), 'pie': PIE_SENAMHI,
                          'botones': ['Hablar con técnico']})
            n += 1
    db.commit()
    return n


def vecinos_a_sotavento(db, reporte: ReporteCampo) -> tuple[list[tuple[Parcela, float, float]], float]:
    """HEURÍSTICA: parcelas a sotavento (viento medio del MODELO en las próximas horas) dentro de un radio.
    Devuelve [(parcela, distancia_km, rumbo_desde_el_foco)] y el rumbo hacia donde sopla el viento."""
    import config_rancha as C
    c = ultima_corrida(db)
    if not c:
        return [], 0.0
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
        if abs((rumbo - hacia + 180) % 360 - 180) <= C.VECINAL_SECTOR_GRADOS:
            out.append((p, dist, rumbo))
    return out, hacia


def alerta_vecinal(db, reporte: ReporteCampo) -> list[dict]:
    from .security import descifrar
    vecinos, hacia = vecinos_a_sotavento(db, reporte)
    out = []
    for p, dist, rumbo in vecinos:
        r = riesgo_actual(db, p.id)
        if r and r.nivel == 'NO HACE FALTA':
            r.nivel = 'VIGILAR'
        db.add(AlertaVecinal(reporte_id=reporte.id, parcela_id=p.id, distancia_km=dist, rumbo_viento=hacia))
        ag = p.agricultor
        if ag.activo and ag.estado_bot == 'activo':
            try:
                img = imagenes.vecinal(_lugar(db, p), _fecha_corta(db), dist, hacia, (rumbo + 180) % 360)
            except Exception:
                img = None
            enviar(db, ag, descifrar(ag.telefono_cifrado),
                   plantilla(db, 'alerta_vecinal', ag.idioma, dist=f'{dist:.0f}' if dist >= 1 else f'{dist:.1f}'),
                   'alerta_vecinal', params=[f'{dist:.1f}'], proactivo=True,
                   extra={'imagen': img, 'pie': PIE_VECINAL, 'botones': ['Enviar foto', 'Hablar con técnico']})
        out.append(dict(parcela_id=p.id, distancia_km=round(dist, 2), rumbo_viento=round(hacia)))
    db.commit()
    return out


RESULTADO_FOTO = {
    'confirmado': '🔴 *Sí es rancha.* Aplica en el próximo buen momento y revisa las plantas vecinas.',
    'descartado': '🟢 *No es rancha.* Lo que se ve en la foto no es rancha. Sigue revisando tus plantas.',
    'otra_foto': '📸 *No se puede saber con esta foto.* Envíame otra de cerca, con luz de día, con *FOTO*.',
}


def notificar_validacion(db, rep: ReporteCampo, u: UsuarioPanel | None, nota: str | None = None,
                         visita: str | None = None):
    """Respuesta al agricultor cuando la técnica revisa su foto."""
    from .security import descifrar
    ag = db.get(Agricultor, rep.agricultor_id) if rep.agricultor_id else None
    if ag is None or not ag.activo:
        return
    tec = tecnico_de(db, ag)
    tec['nombre'] = (u.nombre if u else None) or tec['nombre']
    tec['corto'] = tec['nombre'].replace('Ing. ', '').split()[0]
    res = RESULTADO_FOTO.get(rep.estado, '')
    if nota:
        res += f'\n_{nota.strip()[:200]}_'
    vis = f'\n📅 *Visita a tu chacra:* {visita}' if visita else ''
    texto = plantilla(db, 'foto_validada', ag.idioma, tecnico=tec['corto'], resultado=res, visita=vis,
                      tecnico_completo=tec['nombre'], agencia=tec['agencia'])
    enviar(db, ag, descifrar(ag.telefono_cifrado), texto, 'foto_validada',
           extra={'botones': ['Riesgo de hoy', 'Hablar con técnico']})
    db.commit()


def avisar_fotos_sin_respuesta(db, horas: int = 24) -> int:
    from .security import descifrar
    n = 0
    lim = datetime.now(timezone.utc) - timedelta(hours=horas)
    for rep in db.query(ReporteCampo).filter_by(estado='pendiente').all():
        t = rep.creado if rep.creado.tzinfo else rep.creado.replace(tzinfo=timezone.utc)
        ag = db.get(Agricultor, rep.agricultor_id) if rep.agricultor_id else None
        if t > lim or ag is None or not ag.activo:
            continue
        datos = dict(ag.datos_bot or {})
        avisados = set(datos.get('fotos_avisadas', []))
        if rep.id in avisados:
            continue
        tec = tecnico_de(db, ag)
        enviar(db, ag, descifrar(ag.telefono_cifrado), plantilla(db, 'foto_sin_respuesta', ag.idioma,
                                                                 tecnico=tec['corto']),
               'foto_sin_respuesta', extra={'llamar': tec['telefono']}, proactivo=True)
        datos['fotos_avisadas'] = sorted(avisados | {rep.id}); ag.datos_bot = datos
        n += 1
    db.commit()
    return n


def avisar_de_vuelta(db) -> int:
    """Cuando el servicio vuelve, responde a quienes recibieron 'fuera de servicio'."""
    from .security import descifrar
    n = 0
    for ag in _activos(db):
        datos = dict(ag.datos_bot or {})
        if not datos.pop('fuera_servicio', None):
            continue
        ag.datos_bot = datos
        p = ag.parcelas[0] if ag.parcelas else None
        r = riesgo_actual(db, p.id) if p else None
        if p and r:
            enviar(db, ag, descifrar(ag.telefono_cifrado), plantilla(db, 'de_vuelta', ag.idioma,
                                                                     hoy=texto_hoy(db, ag, p, r)),
                   'de_vuelta', extra={'pie': PIE_SENAMHI}, proactivo=True)
            n += 1
    db.commit()
    return n
