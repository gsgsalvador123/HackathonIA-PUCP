"""Mapas raster (PNG RGBA) de la grilla 70×35 para MapLibre. Codificador PNG mínimo (numpy + zlib)."""
from __future__ import annotations

import struct
import zlib

import numpy as np

# Paletas (posiciones 0..1 → RGB). Diseñadas para leerse sobre un mapa base claro u oscuro.
PALETAS = {
    'riesgo': [(0.0, (46, 160, 67)), (0.35, (234, 179, 8)), (0.7, (234, 88, 12)), (1.0, (185, 28, 28))],
    'T': [(0.0, (49, 54, 149)), (0.25, (69, 117, 180)), (0.5, (250, 248, 220)), (0.75, (244, 109, 67)),
          (1.0, (165, 0, 38))],
    'RH': [(0.0, (180, 120, 60)), (0.4, (235, 225, 190)), (0.7, (120, 190, 220)), (1.0, (8, 64, 160))],
    # Heladas (−8…16 °C): morado/azul intenso bajo 0 °C, celeste en vigilancia (0–2 °C), cálido sobre 8 °C
    'helada': [(0.0, (63, 0, 125)), (0.30, (49, 80, 190)), (0.333, (76, 140, 220)), (0.42, (150, 205, 235)),
               (0.55, (238, 236, 220)), (0.8, (235, 170, 110)), (1.0, (190, 90, 50))],
    'viento': [(0.0, (240, 249, 232)), (0.4, (123, 204, 196)), (0.7, (43, 140, 190)), (1.0, (8, 29, 88))],
}
RANGOS = {'riesgo': (0, 14), 'T': (-6, 24), 'RH': (20, 100), 'viento': (0, 8)}


def colorear(Z: np.ndarray, paleta: str, vmin: float, vmax: float, alpha: int = 200) -> np.ndarray:
    pts = PALETAS[paleta]
    x = np.clip((Z - vmin) / (vmax - vmin + 1e-9), 0, 1)
    pos = np.array([p for p, _ in pts])
    rgb = np.stack([np.interp(x, pos, [c[k] for _, c in pts]) for k in range(3)], -1)
    a = np.full(Z.shape + (1,), alpha, np.float64)
    a[np.isnan(Z)] = 0
    return np.concatenate([rgb, a], -1).astype(np.uint8)


def png_rgba(img: np.ndarray, escala: int = 4) -> bytes:
    """img: (H, W, 4) uint8 con fila 0 = SUR → PNG con el norte arriba, ampliado ×escala (vecino)."""
    img = np.flipud(img)
    img = img.repeat(escala, 0).repeat(escala, 1)
    h, w = img.shape[:2]
    raw = b''.join(b'\x00' + img[r].tobytes() for r in range(h))

    def chunk(t, d):
        c = struct.pack('>I', len(d)) + t + d
        return c + struct.pack('>I', zlib.crc32(t + d) & 0xffffffff)
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 6, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress(raw, 6)) + chunk(b'IEND', b''))


def esquinas(static) -> list[list[float]]:
    """Esquinas [lon, lat] para MapLibre (arriba-izq, arriba-der, abajo-der, abajo-izq)."""
    la, lo = static['wrf_lats'], static['wrf_lons']
    dy, dx = (la[-1] - la[0]) / (len(la) - 1) / 2, (lo[-1] - lo[0]) / (len(lo) - 1) / 2
    n, s, w, e = la.max() + dy, la.min() - dy, lo.min() - dx, lo.max() + dx
    return [[float(w), float(n)], [float(e), float(n)], [float(e), float(s)], [float(w), float(s)]]
