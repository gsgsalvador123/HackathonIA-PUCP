"""Imágenes de encabezado de los mensajes de WhatsApp (PNG de 1080 px de ancho).

WhatsApp no dibuja franjas, gráficos ni mapas dentro del texto: el servidor genera un PNG por alerta y lo
envía como encabezado del mensaje. El texto del mensaje repite siempre lo esencial (la imagen nunca es la
única fuente del dato).
"""
from __future__ import annotations

import math
import secrets
from pathlib import Path

import matplotlib
from PIL import Image, ImageDraw, ImageFont

from . import settings as S

DIR = Path(S.DATA_DIR) / "media"
MARCA, LIMA_C = (10, 16, 32), (124, 200, 255)   # azul noche y azul hielo de la marca
TXT, TXT2, FONDO = (17, 27, 33), (84, 101, 111), (255, 255, 255)
NIVEL = {'ALTO': ((211, 47, 47), (253, 227, 225), '▲'), 'MEDIO': ((201, 138, 0), (255, 241, 204), '●'),
         'BAJO': ((46, 125, 50), (226, 243, 228), '✓')}
BLOQUE = {'ok': ((46, 125, 50), (255, 255, 255), 'Aplicar'), 'lluvia': ((216, 228, 242), (27, 76, 128), 'Lluvia'),
          'viento': ((236, 230, 218), (59, 74, 84), 'Viento'), 'frio': ((227, 238, 249), (21, 101, 192), 'Frío'),
          'noche': ((236, 230, 218), (84, 101, 111), 'Noche')}
W = 1080
_FD = Path(matplotlib.get_data_path()) / 'fonts' / 'ttf'


def _f(tam: int, negrita: bool = False):
    try:
        return ImageFont.truetype(str(_FD / ('DejaVuSans-Bold.ttf' if negrita else 'DejaVuSans.ttf')), tam)
    except OSError:                                  # sin matplotlib: fuente por defecto
        return ImageFont.load_default()


def _lienzo(alto: int, lugar: str, fecha: str, titulo: str, nivel: str | None):
    im = Image.new('RGB', (W, alto), FONDO)
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, W, 110], fill=MARCA)
    d.ellipse([40, 30, 90, 80], fill=LIMA_C)
    d.text((110, 32), 'RanchaAlerta', font=_f(38, True), fill=LIMA_C)
    d.text((W - 40, 40), f'{lugar} · {fecha}', font=_f(30), fill=(230, 236, 230), anchor='ra')
    d.text((40, 150), titulo, font=_f(46, True), fill=TXT)
    if nivel in NIVEL:
        c, cf, forma = NIVEL[nivel]
        x0, y0 = 40, 222
        ancho = 70 + int(d.textlength(nivel, font=_f(34, True)))
        d.rounded_rectangle([x0, y0, x0 + ancho + 30, y0 + 62], radius=31, fill=cf)
        d.text((x0 + 26, y0 + 31), forma, font=_f(34, True), fill=c, anchor='lm')
        d.text((x0 + 70, y0 + 31), nivel, font=_f(34, True), fill=c, anchor='lm')
    return im, d


def _guardar(im: Image.Image) -> str:
    DIR.mkdir(parents=True, exist_ok=True)
    nombre = secrets.token_hex(10) + '.png'
    im.save(DIR / nombre, optimize=True)
    return f'/api/media/{nombre}'


def franja(lugar: str, fecha: str, titulo: str, nivel: str, dias: list[tuple[str, list[str]]]) -> str:
    """Franjas de 4 bloques de 6 h por día (00–06, 06–12, 12–18, 18–24): ok | lluvia | viento | frio | noche."""
    alto = 330 + 150 * len(dias) + 40
    im, d = _lienzo(alto, lugar, fecha, titulo, nivel)
    y = 330
    horas = ['0–6 h', '6–12 h', '12–18 h', '18–24 h']
    for etiqueta, bloques in dias:
        d.text((40, y + 45), etiqueta, font=_f(30, True), fill=TXT, anchor='lm')
        x, ancho = 200, (W - 240) // 4
        for k, b in enumerate(bloques[:4]):
            fondo, color, txt = BLOQUE.get(b, BLOQUE['noche'])
            d.rounded_rectangle([x + k * ancho + 6, y, x + (k + 1) * ancho - 6, y + 90], radius=14, fill=fondo)
            d.text((x + k * ancho + ancho / 2, y + 45), txt, font=_f(30, True), fill=color, anchor='mm')
            d.text((x + k * ancho + ancho / 2, y + 115), horas[k], font=_f(22), fill=TXT2, anchor='mm')
        y += 150
    return _guardar(im)


def helada(lugar: str, fecha: str, nivel: str, serie: list[tuple[str, float]]) -> str:
    """Barras de temperatura de 18 h a 7 h; en azul oscuro las horas bajo 0 °C."""
    alto = 760
    im, d = _lienzo(alto, lugar, fecha, 'Helada esta noche', nivel)
    if not serie:
        return _guardar(im)
    x0, x1, y0, y1 = 80, W - 40, 340, 660
    tmin, tmax = min(min(t for _, t in serie), -1.0), max(max(t for _, t in serie), 4.0)
    cero = y1 - (0 - tmin) / (tmax - tmin) * (y1 - y0)
    d.line([x0, cero, x1, cero], fill=(170, 180, 186), width=2)
    d.text((x0 - 12, cero), '0 °C', font=_f(22), fill=TXT2, anchor='rm')
    ancho = (x1 - x0) / len(serie)
    for k, (h, t) in enumerate(serie):
        y = y1 - (t - tmin) / (tmax - tmin) * (y1 - y0)
        c = (21, 101, 192) if t <= 0 else (169, 199, 232)
        d.rounded_rectangle([x0 + k * ancho + 4, min(y, cero), x0 + (k + 1) * ancho - 4, max(y, cero)], radius=6, fill=c)
        if k % 2 == 0:
            d.text((x0 + (k + 0.5) * ancho, y1 + 30), h, font=_f(22), fill=TXT2, anchor='mm')
    k_min = min(range(len(serie)), key=lambda k: serie[k][1])
    h, t = serie[k_min]
    xm = min(max(x0 + (k_min + 0.5) * ancho, x0 + 110), x1 - 110)
    d.text((xm, y0 - 20), f'{t:.0f} °C a las {h}', font=_f(28, True), fill=(21, 101, 192), anchor='mm')
    return _guardar(im)


def vecinal(lugar: str, fecha: str, distancia_km: float, hacia_grados: float, rumbo_foco_grados: float) -> str:
    """Mapa esquemático sin calles ni nombres: tu chacra, el foco confirmado, la distancia y el viento."""
    alto = 820
    im, d = _lienzo(alto, lugar, fecha, 'Rancha confirmada cerca', 'ALTO')
    cx, cy, r = W // 2, 560, 200
    d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=(236, 230, 218), width=4)
    d.ellipse([cx - 22, cy - 22, cx + 22, cy + 22], fill=(46, 125, 50))
    d.text((cx, cy + 50), 'Tu chacra', font=_f(28, True), fill=TXT, anchor='mm')
    a = math.radians(rumbo_foco_grados)
    fx, fy = cx + r * math.sin(a), cy - r * math.cos(a)
    d.polygon([(fx, fy - 28), (fx - 26, fy + 18), (fx + 26, fy + 18)], fill=(211, 47, 47))
    d.text((fx, fy + 48), f'Foco · {distancia_km:.0f} km', font=_f(26, True), fill=(211, 47, 47), anchor='mm')
    b = math.radians(hacia_grados)                   # flecha del viento (hacia donde sopla)
    ax0, ay0 = 120 - 60 * math.sin(b), 400 + 60 * math.cos(b)
    ax1, ay1 = 120 + 60 * math.sin(b), 400 - 60 * math.cos(b)
    d.line([ax0, ay0, ax1, ay1], fill=(21, 101, 192), width=8)
    p = math.atan2(ay1 - ay0, ax1 - ax0)
    d.polygon([(ax1, ay1), (ax1 - 26 * math.cos(p - 0.5), ay1 - 26 * math.sin(p - 0.5)),
               (ax1 - 26 * math.cos(p + 0.5), ay1 - 26 * math.sin(p + 0.5))], fill=(21, 101, 192))
    d.text((120, 500), 'Viento', font=_f(24, True), fill=(21, 101, 192), anchor='mm')
    return _guardar(im)


def hoja_de_prueba() -> Path:
    """Ilustración de una hoja con manchas para los reportes del simulador (no es una foto real)."""
    ruta = DIR / 'hoja_de_prueba.png'
    if ruta.is_file():
        return ruta
    DIR.mkdir(parents=True, exist_ok=True)
    im = Image.new('RGB', (720, 540), (54, 74, 44))
    d = ImageDraw.Draw(im)
    for k in range(0, 720, 36):                       # fondo de follaje
        d.ellipse([k - 30, 380 + (k * 7) % 90, k + 60, 560], fill=(44, 64, 36))
    d.polygon([(360, 60), (560, 220), (520, 420), (360, 500), (200, 420), (160, 220)], fill=(96, 142, 62))
    d.line([(360, 80), (360, 490)], fill=(140, 180, 100), width=6)
    for a, b in [((360, 200), (240, 150)), ((360, 260), (480, 200)), ((360, 330), (230, 300)), ((360, 380), (470, 350))]:
        d.line([a, b], fill=(140, 180, 100), width=4)
    for x, y, r in [(300, 240, 46), (430, 300, 38), (330, 380, 30), (455, 225, 22)]:   # lesiones
        d.ellipse([x - r - 10, y - r - 10, x + r + 10, y + r + 10], fill=(150, 160, 70))
        d.ellipse([x - r, y - r, x + r, y + r], fill=(58, 46, 30))
    d.rounded_rectangle([20, 20, 330, 66], radius=12, fill=(14, 42, 31))
    d.text((36, 43), 'Foto de prueba (simulador)', font=_f(22, True), fill=LIMA_C, anchor='lm')
    tmp = DIR / f'.{secrets.token_hex(6)}.png'          # escritura atómica: dos pedidos a la vez no ven un archivo a medias
    im.save(tmp, optimize=True)
    tmp.replace(ruta)
    return ruta
