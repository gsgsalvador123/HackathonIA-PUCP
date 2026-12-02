"""Features estáticas, interpolación GFS→WRF, base física, climatología y normalización.

Convención: todo lo que está en la grilla fina (70×35) tiene fila 0 = sur, como Y y el DEM.
La grilla GFS (17×13) tiene fila 0 = norte; la interpolación usa coordenadas reales (GRID).
"""
import numpy as np
import torch
import torch.nn.functional as F

from .metric import hour


# ---------------------------------------------------------------------------
# Grillas e interpolación
# ---------------------------------------------------------------------------
def make_grid(static):
    """Coordenadas normalizadas [-1, 1] de cada píxel WRF dentro de la grilla GFS
    (formato grid_sample, align_corners=True). Igual que el starter. (70, 35, 2) = (x, y)."""
    glat, glon = static['gfs_lats'], static['gfs_lons']
    wlat, wlon = static['wrf_lats'], static['wrf_lons']
    LAT, LON = np.meshgrid(wlat, wlon, indexing='ij')
    gy = (LAT - glat[0]) / (glat[-1] - glat[0]) * 2 - 1
    gx = (LON - glon[0]) / (glon[-1] - glon[0]) * 2 - 1
    return np.stack([gx, gy], -1).astype(np.float32)


def interp_to_wrf(X, grid, bs=512):
    """Bilineal GFS→WRF. X: (N, 17, 13, C) → (N, 70, 35, C), fila 0 = sur."""
    g = torch.from_numpy(grid)[None]
    out = []
    for s in range(0, len(X), bs):
        x = torch.from_numpy(np.ascontiguousarray(X[s:s + bs])).permute(0, 3, 1, 2)
        y = F.grid_sample(x, g.expand(len(x), -1, -1, -1), mode='bilinear', align_corners=True)
        out.append(y.permute(0, 2, 3, 1).numpy())
    return np.concatenate(out).astype(np.float32)


# ---------------------------------------------------------------------------
# Relieve
# ---------------------------------------------------------------------------
def smooth(a, k):
    """Media móvil k×k con padding 'edge' (como _suavizar de app/ejemplo_producto.py)."""
    p = k // 2
    ap = np.pad(a.astype(np.float64), p, mode='edge')
    c = ap.cumsum(0).cumsum(1)
    c = np.pad(c, ((1, 0), (1, 0)))
    H, W = a.shape
    s = c[k:k + H, k:k + W] - c[:H, k:k + W] - c[k:k + H, :W] + c[:H, :W]
    return (s / (k * k)).astype(np.float32)


def static_features(static):
    """Diccionario nombre → (70, 35) float32, sin normalizar."""
    dem = static['dem'].astype(np.float32)
    f = {'dem': dem, 'dz': dem - smooth(dem, 9)}
    gy, gx = np.gradient(dem, 3000.0)            # gy: hacia el norte (fila 0 = sur), gx: hacia el este
    f['slope'] = np.degrees(np.arctan(np.hypot(gx, gy))).astype(np.float32)
    asp = np.arctan2(-gx, -gy)                    # dirección hacia donde baja la ladera (0 = norte)
    f['asp_sin'], f['asp_cos'] = np.sin(asp).astype(np.float32), np.cos(asp).astype(np.float32)
    for r in (3, 5, 9, 15):
        f[f'tpi{r}'] = dem - smooth(dem, r)
    LAT, LON = np.meshgrid(static['wrf_lats'], static['wrf_lons'], indexing='ij')
    f['lat'], f['lon'] = LAT.astype(np.float32), LON.astype(np.float32)
    return f


def stack_static(static, names):
    """(C, 70, 35) normalizado por canal (z-score espacial)."""
    f = static_features(static)
    arr = np.stack([f[n] for n in names]).astype(np.float32)
    mu = arr.mean((1, 2), keepdims=True)
    sd = arr.std((1, 2), keepdims=True) + 1e-6
    return (arr - mu) / sd


# ---------------------------------------------------------------------------
# Climatología y base física
# ---------------------------------------------------------------------------
def climatology(Y, t):
    h = hour(t)
    return np.stack([Y[h == k].mean(0) for k in range(24)]).astype(np.float32)   # (24, 70, 35, 4)


def es_hpa(T):
    """Presión de vapor de saturación (Bolton), T en K."""
    Tc = T - 273.15
    return 6.112 * np.exp(17.67 * Tc / (Tc + 243.5))


def fit_lapse(Xt_interp, Y, dz):
    """Ajusta Y_T − interp_T ≈ a + s·dz por mínimos cuadrados sobre la media temporal por píxel.
    Devuelve dict(a, gamma=−s en K/m)."""
    r = (Y[..., 1] - Xt_interp[..., 1]).mean(0).ravel()
    A = np.stack([np.ones_like(dz.ravel()), dz.ravel()], 1)
    (a, s), *_ = np.linalg.lstsq(A, r, rcond=None)
    return dict(a=float(a), gamma=float(-s))


def physical_base(Xt_interp, dz, lapse, rh_cc=True):
    """Base física B1: GFS interpolado; T corregida por altura; RH ajustada por Clausius-Clapeyron
    (misma humedad específica a la nueva T) si rh_cc."""
    B = Xt_interp.copy()
    T0 = B[..., 1].copy()
    B[..., 1] = T0 + lapse['a'] - lapse['gamma'] * dz
    if rh_cc:
        B[..., 0] = np.clip(B[..., 0] * es_hpa(T0) / es_hpa(B[..., 1]), 0, 100)
    return B


# ---------------------------------------------------------------------------
# Normalización
# ---------------------------------------------------------------------------
def x_stats(X):
    """Media y desviación por variable del GFS (sobre el train del fold)."""
    return X.mean((0, 1, 2)).astype(np.float32), X.std((0, 1, 2)).astype(np.float32)
