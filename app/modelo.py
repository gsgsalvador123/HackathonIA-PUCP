"""Modelo de downscaling GFS (27 km) → WRF (3 km) para el producto.

Carga EXACTAMENTE los pesos de la submission final de Kaggle (carpeta models/) y aplica el mismo
preprocesamiento que el entrenamiento. Autocontenido: solo numpy, pandas y torch.

    from modelo import cargar_modelo, predecir
    m = cargar_modelo()                       # lee models/config.json
    Y = predecir(X, times, static, m)          # X: (H, 17, 13, 4) serie horaria del GFS, fila 0 = norte
                                              # Y: (H, 70, 35, 4) fila 0 = sur, unidades físicas

`X` es la serie horaria (no ventanas): cada miembro del ensamble arma su propia ventana temporal.
"""
import json
import os
from pathlib import Path

import numpy as np
import pandas as pd
import torch
import torch.nn as nn
import torch.nn.functional as F

# FP32 exacto también en GPU (TF32 cambia los resultados ~1e-2 frente a la submission y a la CPU)
torch.backends.cudnn.allow_tf32 = False
torch.backends.cuda.matmul.allow_tf32 = False

RAIZ = Path(__file__).resolve().parent.parent
MODELS = RAIZ / 'models'
VARS = ['RH', 'T', 'U', 'V']


# ---------------------------------------------------------------------------
# Preprocesamiento (idéntico a src/features.py y src/data.py)
# ---------------------------------------------------------------------------
def make_grid(static):
    glat, glon = static['gfs_lats'], static['gfs_lons']
    LAT, LON = np.meshgrid(static['wrf_lats'], static['wrf_lons'], indexing='ij')
    gy = (LAT - glat[0]) / (glat[-1] - glat[0]) * 2 - 1
    gx = (LON - glon[0]) / (glon[-1] - glon[0]) * 2 - 1
    return np.stack([gx, gy], -1).astype(np.float32)


def interp_to_wrf(X, grid, bs=512):
    g = torch.from_numpy(grid)[None]
    out = []
    for s in range(0, len(X), bs):
        x = torch.from_numpy(np.ascontiguousarray(X[s:s + bs])).permute(0, 3, 1, 2)
        y = F.grid_sample(x, g.expand(len(x), -1, -1, -1), mode='bilinear', align_corners=True)
        out.append(y.permute(0, 2, 3, 1).numpy())
    return np.concatenate(out).astype(np.float32)


def smooth(a, k):
    p = k // 2
    ap = np.pad(a.astype(np.float64), p, mode='edge')
    c = np.pad(ap.cumsum(0).cumsum(1), ((1, 0), (1, 0)))
    H, W = a.shape
    s = c[k:k + H, k:k + W] - c[:H, k:k + W] - c[k:k + H, :W] + c[:H, :W]
    return (s / (k * k)).astype(np.float32)


def static_features(static):
    dem = static['dem'].astype(np.float32)
    f = {'dem': dem, 'dz': dem - smooth(dem, 9)}
    gy, gx = np.gradient(dem, 3000.0)
    f['slope'] = np.degrees(np.arctan(np.hypot(gx, gy))).astype(np.float32)
    asp = np.arctan2(-gx, -gy)
    f['asp_sin'], f['asp_cos'] = np.sin(asp).astype(np.float32), np.cos(asp).astype(np.float32)
    for r in (3, 5, 9, 15):
        f[f'tpi{r}'] = dem - smooth(dem, r)
    LAT, LON = np.meshgrid(static['wrf_lats'], static['wrf_lons'], indexing='ij')
    f['lat'], f['lon'] = LAT.astype(np.float32), LON.astype(np.float32)
    return f


def stack_static(static, names):
    f = static_features(static)
    arr = np.stack([f[n] for n in names]).astype(np.float32)
    return (arr - arr.mean((1, 2), keepdims=True)) / (arr.std((1, 2), keepdims=True) + 1e-6)


def es_hpa(T):
    Tc = T - 273.15
    return 6.112 * np.exp(17.67 * Tc / (Tc + 243.5))


def physical_base(Xt_interp, dz, a, gamma):
    B = Xt_interp.copy()
    T0 = B[..., 1].copy()
    B[..., 1] = T0 + a - gamma * dz
    B[..., 0] = np.clip(B[..., 0] * es_hpa(T0) / es_hpa(B[..., 1]), 0, 100)
    return B


def windows(X, t, lags=(2, 1, 0)):
    """Ventanas (n, L, 17, 13, 4); si falta una hora usa la disponible más cercana a t.
    lags='dia': las 24 horas (00…23 UTC) del mismo día, igual que src/data.py."""
    ts = pd.to_datetime(np.asarray(t).astype(str), format='%Y%m%d%H')
    pos = {k: i for i, k in enumerate(ts)}
    if isinstance(lags, str) and lags == 'dia':
        out = np.empty((len(X), 24) + X.shape[1:], np.float32)
        for i, k in enumerate(ts):
            base = k.normalize()
            for j in range(24):
                idx = pos.get(base + pd.Timedelta(hours=j))
                if idx is None:
                    for dd in range(1, 24):
                        idx = pos.get(base + pd.Timedelta(hours=min(23, j + dd))) or pos.get(base + pd.Timedelta(hours=max(0, j - dd)))
                        if idx is not None:
                            break
                out[i, j] = X[idx] if idx is not None else X[i]
        return out
    out = np.empty((len(X), len(lags)) + X.shape[1:], np.float32)
    for i, k in enumerate(ts):
        for j, lag in enumerate(lags):
            cands = range(lag, 0, -1) if lag > 0 else range(lag, 0, 1)
            idx = None
            for l in cands:
                idx = pos.get(k - pd.Timedelta(hours=l))
                if idx is not None:
                    break
            out[i, j] = X[idx] if idx is not None else X[i]
    return out


def hours(t):
    return np.array([int(str(k)[-2:]) for k in t])


# ---------------------------------------------------------------------------
# Redes (idénticas a src/models/)
# ---------------------------------------------------------------------------
class StarterNet(nn.Module):
    def __init__(self, grid, static, n_lags=3, n_aux=0, gfs_interp=False, w=64, n_static_learn=8):
        super().__init__()
        self.register_buffer('grid', torch.as_tensor(grid)[None])
        self.register_buffer('static', torch.as_tensor(static)[None])
        self.gfs_interp = gfs_interp
        cin = 4 * n_lags
        self.enc = nn.Sequential(nn.Conv2d(cin + 2, w, 3, padding=1), nn.GELU(),
                                 nn.Conv2d(w, w, 3, padding=1), nn.GELU())
        self.static_learn = nn.Parameter(torch.zeros(1, n_static_learn, 70, 35))
        cfine = w + static.shape[0] + n_static_learn + n_aux + (cin if gfs_interp else 0)
        self.dec = nn.Sequential(nn.Conv2d(cfine, w, 3, padding=1), nn.GELU(),
                                 nn.Conv2d(w, w, 3, padding=1), nn.GELU(), nn.Conv2d(w, 4, 1))

    def forward(self, x, h, aux=None):
        B, L = x.shape[:2]
        x = x.permute(0, 1, 4, 2, 3).reshape(B, L * 4, 17, 13)
        ang = 2 * np.pi * h.float() / 24
        hh = torch.stack([torch.sin(ang), torch.cos(ang)], 1)[..., None, None].expand(B, 2, 17, 13)
        g = self.grid.expand(B, -1, -1, -1)
        f = F.grid_sample(self.enc(torch.cat([x, hh], 1)), g, align_corners=True)
        parts = [f, self.static.expand(B, -1, -1, -1), self.static_learn.expand(B, -1, -1, -1)]
        if self.gfs_interp:
            parts.append(F.grid_sample(x, g, align_corners=True))
        if aux is not None:
            parts.append(aux)
        return self.dec(torch.cat(parts, 1)).permute(0, 2, 3, 1)


def _gn(c):
    return nn.GroupNorm(next(k for k in (8, 4, 2, 1) if c % k == 0), c)


class ResBlock(nn.Module):
    def __init__(self, cin, cout, dropout=0.0):
        super().__init__()
        self.body = nn.Sequential(
            nn.Conv2d(cin, cout, 3, padding=1), _gn(cout), nn.GELU(),
            nn.Dropout2d(dropout) if dropout > 0 else nn.Identity(),
            nn.Conv2d(cout, cout, 3, padding=1), _gn(cout), nn.GELU())
        self.skip = nn.Conv2d(cin, cout, 1) if cin != cout else nn.Identity()

    def forward(self, x):
        return self.body(x) + self.skip(x)


class Up(nn.Module):
    def __init__(self, cin, cskip, cout, dropout=0.0):
        super().__init__()
        self.conv = nn.Conv2d(cin, cout, 3, padding=1)
        self.block = ResBlock(cout + cskip, cout, dropout)

    def forward(self, x, skip):
        x = F.interpolate(x, size=skip.shape[-2:], mode='bilinear', align_corners=False)
        return self.block(torch.cat([self.conv(x), skip], 1))


class UNet(nn.Module):
    PAD = (2, 3, 1, 1)

    def __init__(self, grid, static, n_lags=3, n_aux=0, w=48, n_static_learn=16, dropout=0.0, w_coarse=64):
        super().__init__()
        self.register_buffer('grid', torch.as_tensor(grid)[None])
        self.register_buffer('static', torch.as_tensor(static)[None])
        cin = 4 * n_lags
        self.coarse = nn.Sequential(nn.Conv2d(cin + 2, w_coarse, 3, padding=1), nn.GELU(),
                                    ResBlock(w_coarse, w_coarse), ResBlock(w_coarse, w_coarse))
        self.static_learn = nn.Parameter(torch.zeros(1, n_static_learn, 70, 35))
        cfine = w_coarse + cin + static.shape[0] + n_static_learn + n_aux + 2
        ws = [w, 2 * w, 4 * w, int(16 * w / 3)]
        self.stem = ResBlock(cfine, ws[0], dropout)
        self.down = nn.ModuleList([nn.Conv2d(ws[i], ws[i], 3, stride=2, padding=1) for i in range(3)])
        self.enc = nn.ModuleList([ResBlock(ws[i], ws[i + 1], dropout) for i in range(3)])
        self.mid = ResBlock(ws[3], ws[3], dropout)
        self.up = nn.ModuleList([Up(ws[i + 1], ws[i], ws[i], dropout) for i in reversed(range(3))])
        self.head = nn.Conv2d(ws[0], 4, 1)

    def forward(self, x, h, aux=None):
        B, L = x.shape[:2]
        x = x.permute(0, 1, 4, 2, 3).reshape(B, L * 4, 17, 13)
        ang = 2 * np.pi * h.float() / 24
        hv = torch.stack([torch.sin(ang), torch.cos(ang)], 1)[..., None, None]
        g = self.grid.expand(B, -1, -1, -1)
        c = self.coarse(torch.cat([x, hv.expand(B, 2, 17, 13)], 1))
        parts = [F.grid_sample(c, g, align_corners=True), F.grid_sample(x, g, align_corners=True),
                 self.static.expand(B, -1, -1, -1), self.static_learn.expand(B, -1, -1, -1),
                 hv.expand(B, 2, 70, 35)]
        if aux is not None:
            parts.append(aux)
        f = F.pad(torch.cat(parts, 1), self.PAD, mode='replicate')
        skips = [self.stem(f)]
        for dn, enc in zip(self.down, self.enc):
            skips.append(enc(dn(skips[-1])))
        y = self.mid(skips[-1])
        for up, s in zip(self.up, reversed(skips[:-1])):
            y = up(y, s)
        return self.head(y)[:, :, 1:71, 2:37].permute(0, 2, 3, 1)


# DilNet (idéntica a src/models/dilnet.py)
class BloqueDil(nn.Module):
    def __init__(self, c, d, dropout=0.0):
        super().__init__()
        self.f = nn.Sequential(nn.Conv2d(c, c, 3, padding=d, dilation=d, padding_mode='replicate'), _gn(c), nn.GELU(),
                               nn.Dropout2d(dropout) if dropout > 0 else nn.Identity(),
                               nn.Conv2d(c, c, 3, padding=1, padding_mode='replicate'), _gn(c))

    def forward(self, x):
        return F.gelu(x + self.f(x))


class ContextoDiario(nn.Module):
    """Igual que src/models/dilnet.py: 24 cuadros del día con pesos compartidos + atención por hora."""
    def __init__(self, n_vars, c=32, cabezas=4):
        super().__init__()
        self.pos = nn.Parameter(torch.zeros(24, c, 1, 1))
        self.enc = nn.Sequential(nn.Conv2d(n_vars, c, 3, padding=1), nn.GELU(), nn.Conv2d(c, c, 3, padding=1))
        self.q = nn.Embedding(24, cabezas * 24)
        self.cabezas = cabezas

    def forward(self, xd, h):
        B, T, V = xd.shape[0], xd.shape[1], xd.shape[-1]
        f = self.enc(xd.permute(0, 1, 4, 2, 3).reshape(B * T, V, 17, 13)).reshape(B, T, -1, 17, 13) + self.pos
        a = self.q(h.long()).reshape(B, self.cabezas, T).softmax(-1)
        f = f.reshape(B, T, self.cabezas, -1, 17, 13)
        return torch.einsum('bkt,btkchw->bkchw', a, f).reshape(B, -1, 17, 13)


class DilNet(nn.Module):
    def __init__(self, grid, static, n_lags=3, n_aux=0, n_vars=4, w=64, n_bloques=12, n_static_learn=16,
                 dropout=0.0, w_coarse=64, ctx_dia=0):
        super().__init__()
        self.register_buffer('grid', torch.as_tensor(grid)[None])
        self.register_buffer('static', torch.as_tensor(static)[None])
        cin = n_vars * n_lags
        self.n_lags = n_lags
        self.ctx = ContextoDiario(n_vars, ctx_dia) if ctx_dia else None
        self.coarse = nn.Sequential(nn.Conv2d(cin + 2 + ctx_dia, w_coarse, 3, padding=1), nn.GELU(),
                                    nn.Conv2d(w_coarse, w_coarse, 3, padding=1), nn.GELU())
        self.static_learn = nn.Parameter(torch.zeros(1, n_static_learn, 70, 35))
        cfine = w_coarse + cin + static.shape[0] + n_static_learn + n_aux + 2
        self.stem = nn.Sequential(nn.Conv2d(cfine, w, 3, padding=1), _gn(w), nn.GELU())
        dil = [1, 2, 4, 8]
        self.cuerpo = nn.Sequential(*[BloqueDil(w, dil[k % 4], dropout) for k in range(n_bloques)])
        self.head = nn.Conv2d(w, 4, 1)
        nn.init.zeros_(self.head.weight); nn.init.zeros_(self.head.bias)

    def forward(self, x, h, aux=None):
        B = x.shape[0]
        xd = x[:, self.n_lags:] if self.ctx is not None else None
        x = x[:, :self.n_lags]
        x = x.permute(0, 1, 4, 2, 3).reshape(B, self.n_lags * x.shape[-1], 17, 13)
        ang = 2 * np.pi * h.float() / 24
        hv = torch.stack([torch.sin(ang), torch.cos(ang)], 1)[..., None, None]
        g = self.grid.expand(B, -1, -1, -1)
        cin = [x, hv.expand(B, 2, 17, 13)] + ([self.ctx(xd, h)] if xd is not None else [])
        c = self.coarse(torch.cat(cin, 1))
        parts = [F.grid_sample(c, g, align_corners=True), F.grid_sample(x, g, align_corners=True),
                 self.static.expand(B, -1, -1, -1), self.static_learn.expand(B, -1, -1, -1), hv.expand(B, 2, 70, 35)]
        if aux is not None:
            parts.append(aux)
        y = self.head(self.cuerpo(self.stem(torch.cat(parts, 1))))
        return y.permute(0, 2, 3, 1)


# ---------------------------------------------------------------------------
# Carga y predicción
# ---------------------------------------------------------------------------
class Miembro:
    """Un experimento del ensamble: varias semillas con la misma config y las mismas stats."""
    def __init__(self, spec, static, models_dir, dev):
        self.spec = spec
        cfg = spec['cfg']
        self.cfg = cfg
        st = np.load(models_dir / spec['stats'])
        self.st = {k: st[k] for k in st.files}
        self.grid = make_grid(static)
        self.dz = static_features(static)['dz']
        sfe = stack_static(static, cfg['static_feats'])
        n_aux = 4 * len(cfg['aux'])
        self.n_lags = 24 if cfg['lags'] == 'dia' else len(cfg['lags'])
        self.nets = []
        for w in spec['weights']:
            if cfg['model'] == 'starter':
                # copias: los buffers de la red comparten memoria con el array y load_state_dict (fp16) los pisa
                net = StarterNet(self.grid.copy(), sfe.copy(), n_lags=self.n_lags, n_aux=n_aux,
                                 gfs_interp=cfg['gfs_interp'], w=cfg['width'], n_static_learn=cfg['n_static_learn'])
            elif cfg['model'] == 'dilnet':
                net = DilNet(self.grid.copy(), sfe.copy(), n_lags=self.n_lags, n_aux=n_aux, w=cfg['width'],
                             n_bloques=cfg.get('bloques', 12), n_static_learn=cfg['n_static_learn'], dropout=cfg['dropout'],
                             ctx_dia=cfg.get('ctx_dia', 0))
            else:
                net = UNet(self.grid.copy(), sfe.copy(), n_lags=self.n_lags, n_aux=n_aux, w=cfg['width'],
                           n_static_learn=cfg['n_static_learn'], dropout=cfg['dropout'])
            sd = torch.load(models_dir / w, map_location='cpu', weights_only=True)
            # convoluciones en int8 con escala fp16 por canal ('::escala'); el resto en fp16 (igual que src/final.py)
            net.load_state_dict({k: (v.float() * sd[k + '::escala'].float() if k + '::escala' in sd else v.float())
                                 for k, v in sd.items() if not k.endswith('::escala')})
            self.nets.append(net.to(dev).eval())
        self.dev = dev

    @torch.no_grad()
    def predecir(self, X, times, bs=64):
        cfg, st = self.cfg, self.st
        h = hours(times)
        clim = st['clim_ref']
        B = physical_base(interp_to_wrf(X, self.grid), self.dz, float(st['lapse_a']), float(st['lapse_gamma']))
        R = clim[h] if cfg['target'] == 'clim' else B
        lags = cfg['lags'] if cfg['lags'] == 'dia' else tuple(cfg['lags'])
        W = (windows(X, times, lags) - st['mu_x']) / st['sd_x']
        if cfg.get('ctx_dia', 0):                 # contexto diario: 24 cuadros extra al final
            W = np.concatenate([W, (windows(X, times, 'dia') - st['mu_x']) / st['sd_x']], 1)
        aux = None
        if cfg['aux']:
            parts = [((clim[h] if a == 'clim' else B) - st['mu_v']) / st['sd_v'] for a in cfg['aux']]
            aux = np.concatenate([p.transpose(0, 3, 1, 2) for p in parts], 1).astype(np.float32)
        T = lambda a: torch.as_tensor(np.ascontiguousarray(a), dtype=torch.float32, device=self.dev)
        sd = T(st['sd_y'])
        out = np.zeros((len(X), 70, 35, 4), np.float32)
        for s in range(0, len(X), bs):
            x, hh, r = T(W[s:s + bs]), torch.as_tensor(h[s:s + bs], device=self.dev), T(R[s:s + bs])
            a = None if aux is None else T(aux[s:s + bs])
            acc = 0
            for net in self.nets:                       # igual que src: cada semilla recorta RH y luego se promedia
                y = r + net(x, hh, a) * sd
                y[..., 0] = y[..., 0].clamp(0, 100)
                acc = acc + y
            out[s:s + bs] = (acc / len(self.nets)).cpu().numpy()
        out[..., 0] = np.clip(out[..., 0], 0, 100)
        return out


class Modelo:
    def __init__(self, models_dir=MODELS, static=None, dev=None):
        models_dir = Path(models_dir)
        self.config = json.loads((models_dir / 'config.json').read_text(encoding='utf-8'))
        if static is None:
            static = dict(np.load(RAIZ / 'data' / 'static.npz'))
        self.static = static
        dev = dev or ('cuda' if torch.cuda.is_available() else 'cpu')
        self.miembros = [Miembro(m, static, models_dir, dev) for m in self.config['members']]
        self.W = np.array([m['var_weights'] for m in self.config['members']], dtype=np.float64)   # (M, 4)
        # pesos de T por hora UTC (opcional): {hora: wT}
        self.T_hora = [{int(k): float(v) for k, v in m.get('t_hour_weights', {}).items()} for m in self.config['members']]
        # calibración opcional: P' = P + α (C[h] − P), C = climatología horaria del train (como en src/final.py)
        cal = self.config.get('calibracion')
        self.alpha = np.asarray(cal['alpha'], np.float32) if cal else None
        self.clim = np.load(models_dir / cal['clim'])['clim_ref'].astype(np.float32) if cal else None
        # corrección lineal opcional después de α (src/final.py:aplicar_ajuste): P' = P + Σ c_k ψ_k por variable
        self.ajuste = (cal or {}).get('ajuste')
        f_eof = (cal or {}).get('ajuste_eof')
        z = np.load(models_dir / f_eof) if f_eof else None
        self.eof = z['eof'] if z is not None and 'eof' in z.files else None      # patrones 'e1'…'e5' (4, K, 70, 35)
        self.dh = z['dh'] if z is not None and 'dh' in z.files else None         # ciclo diario 'dh' (4, 24, 70, 35)
        self.ajuste_lapse = (cal or {}).get('ajuste_lapse')      # (a, γ) de la base física para la base 'b'

    def pesos(self, times):
        """(M, n, 4) normalizados por hora y variable: igual que src/final.py:pesos_por_hora."""
        h = np.array([int(str(k)[-2:]) for k in times])
        M = np.repeat(self.W[:, None, :], len(h), 1).copy()
        for i, th in enumerate(self.T_hora):
            for j, hh in enumerate(h):
                if hh in th:
                    M[i, j, 1] = th[hh]
        tot = M.sum(0, keepdims=True)
        return M / np.where(tot > 0, tot, 1.0)

    def predecir(self, X, times):
        P = 0
        Wt = self.pesos(times)
        for m, w in zip(self.miembros, Wt):
            if w.sum() > 0:
                P = P + m.predecir(X, times) * w[:, None, None, :]
        P = np.asarray(P, dtype=np.float32)
        if self.alpha is not None:
            h = np.array([int(str(k)[-2:]) for k in times])
            P = (P + self.alpha * (self.clim[h] - P)).astype(np.float32)
            if self.ajuste:
                P[..., 0] = np.clip(P[..., 0], 0, 100)
                Bb = None
                if any('b' in cs for cs in self.ajuste.values()):
                    Bb = physical_base(interp_to_wrf(X, make_grid(self.static)), static_features(self.static)['dz'],
                                       float(self.ajuste_lapse['a']), float(self.ajuste_lapse['gamma']))
                P = aplicar_ajuste(P, h, self.clim, np.asarray(self.static['dem'], np.float64), self.ajuste, self.eof, Bb,
                                   self.dh)
        P[..., 0] = np.clip(P[..., 0], 0, 100)
        return P


def aplicar_ajuste(P, h, clim, dem, ajuste, eof=None, base=None, dh=None):
    """Igual que src/final.py:aplicar_ajuste. ψ: '1' constante · 'a' clim[h] − P · 'z' altura normalizada · 'lon' columna normalizada
    · 'eK' patrón EOF K · 'b' base física − P · 'dh' ciclo diario del error, dh[v][hora UTC]."""
    V = ['RH', 'T', 'U', 'V']
    z = (dem - dem.mean()) / dem.std()
    j = np.arange(dem.shape[1], dtype=np.float64)
    lon = np.broadcast_to(((j - j.mean()) / j.std())[None, :], dem.shape)
    i = np.arange(dem.shape[0], dtype=np.float64)
    lat = np.broadcast_to(((i - i.mean()) / i.std())[:, None], dem.shape)
    Q = P.astype(np.float64)
    for var, coefs in ajuste.items():
        v = V.index(var)
        for k, c in coefs.items():
            if k == 'a':
                psi = clim[h][..., v] - P[..., v]
            elif k == 'b':
                psi = np.asarray(base, np.float64)[..., v] - P[..., v]
            elif k == 'dh':
                psi = np.asarray(dh[v], np.float64)[np.asarray(h, int)]
            elif k[0] == 'e':
                psi = np.asarray(eof[v, int(k[1:]) - 1], np.float64)
            else:
                psi = {'1': 1.0, 'z': z, 'lon': lon, 'lat': lat, 'lon·z': lon * z}[k]
            Q[..., v] = Q[..., v] + c * psi
    Q[..., 0] = np.clip(Q[..., 0], 0, 100)
    return Q.astype(np.float32)


_CACHE = {}


def cargar_modelo(models_dir=MODELS, static=None):
    key = str(models_dir)
    if key not in _CACHE:
        _CACHE[key] = Modelo(models_dir, static)
    return _CACHE[key]


def predecir(X, times, static=None, modelo=None):
    """X: (H, 17, 13, 4) serie horaria GFS (fila 0 = norte) · times: 'YYYYMMDDHH' UTC.
    Devuelve (H, 70, 35, 4): RH %, T K, U, V m/s; fila 0 = sur."""
    modelo = modelo or cargar_modelo(static=static)
    return modelo.predecir(np.asarray(X, dtype=np.float32), np.asarray(times).astype(str))


def predecir_base(X, static):
    """GFS interpolado a 3 km SIN modelo (para el comparador 27 km vs. 3 km)."""
    return interp_to_wrf(np.asarray(X, dtype=np.float32), make_grid(static))
