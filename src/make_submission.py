"""Arma submission.csv desde predicciones de test guardadas en artifacts/test/*.npz.

    python -m src.make_submission --pred B2_F1_s0 --out submissions/B2.csv
    python -m src.make_submission --pred E2_full_s0 E2_full_s1 --out submissions/E2x2.csv --zip

Con varias predicciones promedia (pesos iguales, o --weights por modelo).
Verifica: 646 800 filas, ids en el orden exacto del sample, sin NaN, RH ∈ [0, 100].
"""
import argparse
import os
import zipfile

import numpy as np
import pandas as pd

from .data import ROOT, find
from .metric import VARS
from .train import ART

N_ROWS = 646_800


def load_pred(name):
    path = name if name.endswith('.npz') else os.path.join(ART, 'test', f'{name}.npz')
    z = np.load(path)
    return z['P'].astype(np.float32), z['times'].astype(str)


def to_submission(P, times, sample=None):
    """P: (n, 70, 35, 4) unidades físicas, fila 0 = sur; times: (n,) 'YYYYMMDDHH'."""
    sample = sample if sample is not None else pd.read_csv(find('sample_submission.csv'))
    pos = {k: i for i, k in enumerate(times)}
    parts = sample['id'].str.split('_', expand=True)
    ti = parts[0].map(pos)
    assert ti.notna().all(), f'Faltan horas en la predicción: {sorted(set(parts[0][ti.isna()]))[:5]}'
    ti = ti.values.astype(int); r = parts[1].astype(int).values; c = parts[2].astype(int).values
    sub = pd.DataFrame({'id': sample['id']})
    for k, v in enumerate(VARS):
        sub[v] = P[ti, r, c, k].astype(np.float64).round(3)
    sub['RH'] = sub['RH'].clip(0, 100)
    check(sub, sample)
    return sub


def check(sub, sample):
    assert len(sub) == N_ROWS, f'{len(sub)} filas, se esperaban {N_ROWS}'
    assert (sub['id'].values == sample['id'].values).all(), 'ids fuera de orden'
    assert list(sub.columns) == ['id'] + VARS
    assert not sub[VARS].isna().any().any(), 'hay NaN'
    assert sub['RH'].between(0, 100).all(), 'RH fuera de [0, 100]'
    rng = {v: (sub[v].min(), sub[v].max()) for v in VARS}
    print('Verificación OK ·', ' · '.join(f'{v} [{a:.1f}, {b:.1f}]' for v, (a, b) in rng.items()))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--pred', nargs='+', required=True)
    ap.add_argument('--weights', nargs='*', type=float)
    ap.add_argument('--out', required=True)
    ap.add_argument('--zip', action='store_true')
    a = ap.parse_args()
    preds = [load_pred(n) for n in a.pred]
    t0 = preds[0][1]
    assert all((t == t0).all() for _, t in preds), 'las predicciones no tienen las mismas horas'
    w = np.array(a.weights if a.weights else [1.0] * len(preds), dtype=np.float64)
    w = w / w.sum()
    P = sum(wi * p for wi, (p, _) in zip(w, preds))
    sub = to_submission(P, t0)
    out = a.out if os.path.isabs(a.out) else os.path.join(ROOT, a.out)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    sub.to_csv(out, index=False)
    print('Guardado', out, f'({os.path.getsize(out)/1e6:.1f} MB)')
    if a.zip:
        zp = out[:-4] + '.zip'
        with zipfile.ZipFile(zp, 'w', zipfile.ZIP_DEFLATED) as z:
            z.write(out, os.path.basename(out))
        print('Guardado', zp, f'({os.path.getsize(zp)/1e6:.1f} MB)')


if __name__ == '__main__':
    main()
