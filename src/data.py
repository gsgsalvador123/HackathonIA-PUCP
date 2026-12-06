"""Carga de la data, ventanas temporales y folds de validación temporal."""
import glob
import os

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def find(name):
    """Busca un archivo de la data: $HACK_DATA, data/ del repo, /kaggle/input."""
    roots = [os.environ.get('HACK_DATA', ''), os.path.join(ROOT, 'data'), '/kaggle/input']
    for r in roots:
        if r and os.path.isdir(r):
            hits = glob.glob(os.path.join(r, '**', name), recursive=True)
            if hits:
                return hits[0]
    raise FileNotFoundError(f'No encuentro {name} (busqué en {roots})')


def load():
    tr = np.load(find('train.npz'))
    te = np.load(find('test.npz'))
    st = np.load(find('static.npz'))
    return dict(
        Xtr=tr['X'].astype(np.float32), Ytr=tr['Y'].astype(np.float32), ttr=tr['times'].astype(str),
        Xte=te['X'].astype(np.float32), tte=te['times'].astype(str),
        static={k: st[k] for k in st.files},
    )


def windows(X, t, lags=(2, 1, 0), init=False):
    """Ventanas (n, L, 17, 13, 4) con X en t-lag para cada lag (lag<0 = futuro).
    Si falta una hora, usa la disponible más cercana a t entre esa y t (como el starter,
    que cae a la hora t)."""
    ts = pd.to_datetime(t, format='%Y%m%d%H')
    pos = {k: i for i, k in enumerate(ts)}
    if init:   # + GFS de las 00 UTC del mismo día (arranque diario de las simulaciones WRF)
        lags = tuple(lags) + ('init',)
    if lags == 'dia':   # secuencia diaria: GFS de las 00…23 UTC del mismo día (orden fijo)
        out = np.empty((len(X), 24) + X.shape[1:], np.float32)
        for i, k in enumerate(ts):
            base = k.normalize()
            for j in range(24):
                idx = pos.get(base + pd.Timedelta(hours=j))
                if idx is None:                   # hueco: la hora disponible más cercana del mismo día
                    for dd in range(1, 24):
                        idx = pos.get(base + pd.Timedelta(hours=min(23, j + dd))) or pos.get(base + pd.Timedelta(hours=max(0, j - dd)))
                        if idx is not None:
                            break
                out[i, j] = X[idx] if idx is not None else X[i]
        return out
    out = np.empty((len(X), len(lags)) + X.shape[1:], np.float32)
    for i, k in enumerate(ts):
        for j, lag in enumerate(lags):
            if lag == 'init':
                lag = k.hour                     # horas desde las 00 UTC del día
            # candidatos de lag hacia t: (2, 1) para lag=2; (-1,) para lag=-1; ninguno para lag=0
            cands = range(lag, 0, -1) if lag > 0 else range(lag, 0, 1)
            idx = None
            for l in cands:
                idx = pos.get(k - pd.Timedelta(hours=l))
                if idx is not None:
                    break
            out[i, j] = X[idx] if idx is not None else X[i]
    return out


# ---------------------------------------------------------------------------
# Folds: validación fuera de tiempo con 1 día de separación
# ---------------------------------------------------------------------------
FOLDS = {
    #       inicio val,   fin val (incl.), días excluidos del train (gap)
    'F1': ('20240616', '20240630', ['20240615']),
    'F2': ('20240601', '20240614', ['20240531', '20240615']),
    'F3': ('20240516', '20240531', ['20240515', '20240601']),
    'G1': ('20240616', '20240630', []),       # train ≤ 31 may (15 días de separación, como el test)
    'G2': ('20240601', '20240614', []),       # train ≤ 16 may: otro periodo, misma separación (pesos del ensamble)
    'G3': ('20240516', '20240531', []),       # train ≤ 30 abr: tercer periodo para validar cómo se ajustan los pesos
}


def fold_masks(t, fold):
    """Devuelve (trn, val) booleanos. fold='full' = todo el train, sin validación.
    F1 es estrictamente pasado→futuro (train < 15 jun)."""
    day = np.array([k[:8] for k in t])
    if fold == 'full':
        return np.ones(len(t), bool), np.zeros(len(t), bool)
    a, b, gap = FOLDS[fold]
    val = (day >= a) & (day <= b)
    trn = ~val & ~np.isin(day, gap)
    if fold == 'F1':
        trn &= day < '20240615'
    if fold == 'G1':                          # imita al test: validación 16-30 días después del fin del train
        trn &= day <= '20240531'
    if fold == 'G2':
        trn &= day <= '20240516'
    if fold == 'G3':
        trn &= day <= '20240430'
    return trn, val
