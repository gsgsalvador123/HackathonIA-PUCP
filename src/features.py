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


# ---------------------------------------------------------------------------
# Base MOS: regresión ridge independiente por píxel (estadística clásica de downscaling)
# ---------------------------------------------------------------------------
def mos_features(Wi: np.ndarray, h: np.ndarray, clim_h: np.ndarray | None = None) -> np.ndarray:
    """Wi: (N, L, 70, 35, 4) GFS de la ventana interpolado a 3 km; h: (N,) hora UTC.
    Devuelve (N, 2450, K): GFS local de cada lag + armónicos de la hora (+ climatología horaria)."""
    N = len(Wi)
    ang = 2 * np.pi * h / 24
    harm = np.stack([np.sin(ang), np.cos(ang), np.sin(2 * ang), np.cos(2 * ang)], 1).astype(np.float32)
    f = [Wi.transpose(0, 2, 3, 1, 4).reshape(N, 2450, -1), np.broadcast_to(harm[:, None], (N, 2450, 4))]
    if clim_h is not None:
        f.append(clim_h.reshape(N, 2450, 4))
    return np.concatenate(f, -1).astype(np.float32)


def ridge_fit(F: np.ndarray, Y: np.ndarray, lam: float = 1.0, chunk: int = 350):
    """F: (N, P, K), Y: (N, P, V). Devuelve dict(W (P, K+1, V), mu (P, K), sd (P, K)) en float32."""
    dev = 'cuda' if torch.cuda.is_available() else 'cpu'
    P, K, V = F.shape[1], F.shape[2], Y.shape[2]
    W = np.zeros((P, K + 1, V), np.float32); MU = np.zeros((P, K), np.float32); SD = np.zeros((P, K), np.float32)
    T = lambda a: torch.as_tensor(np.ascontiguousarray(a), dtype=torch.float64, device=dev)
    for p0 in range(0, P, chunk):
        sl = slice(p0, p0 + chunk)
        f, y = T(F[:, sl]), T(Y[:, sl])
        mu, sd = f.mean(0), f.std(0) + 1e-6
        fn = torch.cat([(f - mu) / sd, torch.ones_like(f[..., :1])], -1)
        A = torch.einsum('npk,npj->pkj', fn, fn) + lam * torch.eye(K + 1, device=dev, dtype=torch.float64)
        A[:, -1, -1] -= lam                                     # sin penalizar el intercepto
        W[sl] = torch.linalg.solve(A, torch.einsum('npk,npv->pkv', fn, y)).float().cpu().numpy()
        MU[sl], SD[sl] = mu.float().cpu().numpy(), sd.float().cpu().numpy()
    return dict(W=W, mu=MU, sd=SD)


def ridge_predict(F: np.ndarray, R: dict, bs: int = 256) -> np.ndarray:
    """F: (N, P, K) → (N, P, V)."""
    out = []
    for s in range(0, len(F), bs):
        f = (F[s:s + bs] - R['mu']) / R['sd']
        out.append(np.einsum('npk,pkv->npv', f, R['W'][:, :-1]) + R['W'][:, -1])
    return np.concatenate(out).astype(np.float32)


def add_derived(X: np.ndarray) -> np.ndarray:
    """Variables derivadas del GFS oficial: punto de rocío (°C, Magnus) y velocidad del viento (m/s).
    El punto de rocío describe el contenido de agua y se conserva mejor con el relieve que la RH."""
    rh = np.clip(X[..., 0], 1, 100); tc = X[..., 1] - 273.15
    g = np.log(rh / 100) + 17.62 * tc / (243.12 + tc)
    td = 243.12 * g / (17.62 - g)
    ws = np.hypot(X[..., 2], X[..., 3])
    return np.concatenate([X, td[..., None], ws[..., None]], -1).astype(np.float32)


# ---------------------------------------------------------------------------
# Geometría solar (física, a partir de la fecha y el relieve oficiales)
# ---------------------------------------------------------------------------
def orografia(It0, It1, static):
    """Viento del GFS interpolado contra el relieve (n, 5, 70, 35): componente que sube la ladera
    U·∂z/∂x + V·∂z/∂y en t y t−1, con el relieve fino y con el suavizado 9×9, y |viento|·TPI9 en km (exposición:
    crestas vs. valles). It0, It1: GFS interpolado (n, 70, 35, 4) en t y t−1; fila 0 = sur."""
    dem = static['dem'].astype(np.float32)
    gy, gx = np.gradient(dem, 3000.0)                     # gy hacia el norte, gx hacia el este
    gys, gxs = np.gradient(smooth(dem, 9), 3000.0)
    tpi = (dem - smooth(dem, 9)) / 1000.0
    U0, V0, U1, V1 = It0[..., 2], It0[..., 3], It1[..., 2], It1[..., 3]
    f = [U0 * gx + V0 * gy, U1 * gx + V1 * gy, U0 * gxs + V0 * gys, U1 * gxs + V1 * gys, np.hypot(U0, V0) * tpi]
    return np.stack(f, 1).astype(np.float32)


def solar(t: np.ndarray, static: dict) -> np.ndarray:
    """(N, 3, 70, 35): cos(cenit) horizontal, iluminación sobre la ladera (pendiente y orientación del DEM)
    e insolación diaria relativa en el techo de la atmósfera. Fórmulas de NOAA (precisión ~0.1°)."""
    import pandas as pd
    ts = pd.to_datetime(np.asarray(t).astype(str), format='%Y%m%d%H')
    doy = ts.dayofyear.values.astype(np.float64)
    hora = ts.hour.values.astype(np.float64)
    g = 2 * np.pi / 365 * (doy - 1 + (hora - 12) / 24)
    decl = (0.006918 - 0.399912 * np.cos(g) + 0.070257 * np.sin(g) - 0.006758 * np.cos(2 * g)
            + 0.000907 * np.sin(2 * g) - 0.002697 * np.cos(3 * g) + 0.00148 * np.sin(3 * g))
    eqt = 229.18 * (0.000075 + 0.001868 * np.cos(g) - 0.032077 * np.sin(g) - 0.014615 * np.cos(2 * g)
                    - 0.040849 * np.sin(2 * g))                                        # minutos
    LAT, LON = np.meshgrid(np.radians(static['wrf_lats']), static['wrf_lons'], indexing='ij')
    tsol = hora[:, None, None] * 60 + eqt[:, None, None] + 4 * LON[None]               # minutos solares
    ha = np.radians(tsol / 4 - 180)
    d = decl[:, None, None]
    cosz = np.sin(LAT) * np.sin(d) + np.cos(LAT) * np.cos(d) * np.cos(ha)
    sinz = np.sqrt(np.clip(1 - cosz ** 2, 0, 1))
    az = np.arctan2(np.sin(ha), np.cos(ha) * np.sin(LAT) - np.tan(d) * np.cos(LAT)) + np.pi   # desde el norte
    f = static_features(static)
    pend = np.radians(f['slope'])
    asp = np.arctan2(f['asp_sin'], f['asp_cos'])                                      # hacia donde baja la ladera
    inc = np.cos(pend) * cosz + np.sin(pend) * sinz * np.cos(az - asp)
    dia = cosz > 0
    hs = np.arccos(np.clip(-np.tan(LAT) * np.tan(d), -1, 1))                           # ángulo horario del ocaso
    q = (hs * np.sin(LAT) * np.sin(d) + np.cos(LAT) * np.cos(d) * np.sin(hs)) / np.pi  # insolación diaria / S0
    out = np.stack([np.clip(cosz, 0, None), np.where(dia, np.clip(inc, 0, None), 0),
                    np.broadcast_to(q, cosz.shape) * 3 - 0.9], 1)
    return out.astype(np.float32)
