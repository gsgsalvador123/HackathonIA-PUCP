"""WhatsApp Cloud API (Meta): envío de mensajes, plantillas y lectura del webhook.

Reglas de WhatsApp que el adaptador respeta:
- Dentro de las 24 h desde el último mensaje del agricultor se puede responder con texto libre.
- Fuera de esa ventana solo se pueden enviar PLANTILLAS aprobadas por Meta (alertas diarias y vecinales).
- Las variables de una plantilla no pueden tener saltos de línea ni más de 4 espacios seguidos.
Guía de configuración: docs/WHATSAPP_META.md
"""
from __future__ import annotations

import hashlib
import hmac
import logging
import re
from collections import OrderedDict

import httpx

from . import settings as S

log = logging.getLogger('ranchaalerta.meta')
GRAPH = 'https://graph.facebook.com'


def _url(path: str) -> str:
    return f'{GRAPH}/{S.META_API_VERSION}/{path}'


def _headers() -> dict:
    return {'Authorization': f'Bearer {S.META_WA_TOKEN}'}


# ---------------------------------------------------------------------------
# Webhook
# ---------------------------------------------------------------------------
def firma_valida(cuerpo: bytes, cabecera: str | None) -> bool:
    """X-Hub-Signature-256: 'sha256=' + HMAC-SHA256(app_secret, cuerpo crudo)."""
    if not S.META_APP_SECRET or not cabecera or not cabecera.startswith('sha256='):
        return False
    calc = hmac.new(S.META_APP_SECRET.encode(), cuerpo, hashlib.sha256).hexdigest()
    return hmac.compare_digest(calc, cabecera[7:])


def leer_mensajes(payload: dict) -> list[dict]:
    """Extrae los mensajes entrantes del webhook. Ignora estados (entregado, leído) y otros eventos."""
    out = []
    for entrada in payload.get('entry', []):
        for cambio in entrada.get('changes', []):
            valor = cambio.get('value', {})
            for m in valor.get('messages', []) or []:
                tipo = m.get('type')
                msg = {'id': m.get('id'), 'telefono': '+' + str(m.get('from', '')), 'tipo': tipo,
                       'texto': '', 'lat': None, 'lon': None, 'media_id': None}
                if tipo == 'text':
                    msg['texto'] = (m.get('text') or {}).get('body', '')
                elif tipo == 'location':
                    loc = m.get('location') or {}
                    msg['lat'], msg['lon'] = loc.get('latitude'), loc.get('longitude')
                elif tipo == 'image':
                    msg['media_id'] = (m.get('image') or {}).get('id')
                    msg['texto'] = (m.get('image') or {}).get('caption', '') or ''
                elif tipo == 'interactive':
                    it = m.get('interactive') or {}
                    r = it.get('button_reply') or it.get('list_reply') or {}
                    msg['texto'] = r.get('id') or r.get('title', '')
                elif tipo == 'button':
                    msg['texto'] = (m.get('button') or {}).get('payload') or (m.get('button') or {}).get('text', '')
                else:
                    continue                                    # audio, sticker, etc.: no se procesan
                out.append(msg)
    return out


class _Vistos:
    """Meta puede reenviar el mismo evento: se ignoran ids ya procesados (memoria acotada)."""
    def __init__(self, n=5000):
        self.n, self.d = n, OrderedDict()

    def nuevo(self, mid: str | None) -> bool:
        if not mid:
            return True
        if mid in self.d:
            return False
        self.d[mid] = True
        if len(self.d) > self.n:
            self.d.popitem(last=False)
        return True


vistos = _Vistos()


# ---------------------------------------------------------------------------
# Envío
# ---------------------------------------------------------------------------
def _destino(telefono: str) -> str:
    return re.sub(r'\D', '', telefono)


def enviar_texto(telefono: str, texto: str) -> dict:
    r = httpx.post(_url(f'{S.META_WA_PHONE_NUMBER_ID}/messages'), headers=_headers(), timeout=20, json={
        'messaging_product': 'whatsapp', 'to': _destino(telefono), 'type': 'text',
        'text': {'body': texto[:4000], 'preview_url': False}})
    r.raise_for_status()
    return r.json()


def limpiar_parametro(v: str, maximo: int = 900) -> str:
    """Las variables de plantilla no admiten saltos de línea ni tabs ni >4 espacios seguidos."""
    v = re.sub(r'[\r\n\t]+', ' · ', str(v))
    v = re.sub(r' {4,}', '   ', v)
    v = v.replace('*', '').replace('_', '')
    return v.strip()[:maximo] or '-'


def enviar_plantilla(telefono: str, nombre: str, parametros: list[str], idioma: str | None = None) -> dict:
    r = httpx.post(_url(f'{S.META_WA_PHONE_NUMBER_ID}/messages'), headers=_headers(), timeout=20, json={
        'messaging_product': 'whatsapp', 'to': _destino(telefono), 'type': 'template',
        'template': {'name': nombre, 'language': {'code': idioma or S.META_TEMPLATE_LANG},
                     'components': [{'type': 'body', 'parameters': [
                         {'type': 'text', 'text': limpiar_parametro(p)} for p in parametros]}]}})
    r.raise_for_status()
    return r.json()


def descargar_media(media_id: str) -> tuple[bytes, str]:
    """Descarga una foto enviada por el agricultor (dos pasos: URL temporal y luego el binario)."""
    r = httpx.get(_url(media_id), headers=_headers(), timeout=20)
    r.raise_for_status()
    info = r.json()
    if int(info.get('file_size', 0)) > 5 * 1024 * 1024:
        raise ValueError('foto demasiado grande')
    b = httpx.get(info['url'], headers=_headers(), timeout=30)
    b.raise_for_status()
    return b.content, info.get('mime_type', 'image/jpeg')
