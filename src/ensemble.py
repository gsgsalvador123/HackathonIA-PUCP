"""Ensamble por hill climbing con pesos por variable sobre las OOF de un fold.

    python -m src.ensemble --fold F1 --exps B3 S1r45 U1 E3a
    python -m src.ensemble --fold F1 --exps S1r45 U1 --test-fold full --out submissions/ens.csv

Cada experimento = promedio de sus semillas disponibles. Para cada variable, selección greedy
con reemplazo (Caruana): parte del mejor modelo y agrega el que más baje el RMSE de esa variable.
"""
import argparse
import glob
import json
import os

import numpy as np

from .data import ROOT, fold_masks, load
from .metric import D, VARS, eval_mask
from .train import ART


def load_avg(kind, exp, fold, n=None):
    files = sorted(glob.glob(os.path.join(ART, kind, f'{exp}_{fold}_s*.npz')),
                   key=lambda f: int(f.rsplit('_s', 1)[1][:-4]))
    if n:
        files = files[:n]
    assert files, f'no hay {kind} para {exp}_{fold}'
    zs = [np.load(f) for f in files]
    return np.mean([z['P'] for z in zs], 0), zs[0]['times'].astype(str), len(files)


def hill_climb(preds, y, iters=40):
    """preds: (M, n) de una variable; y: (n,). Devuelve pesos (M,) y rmse."""
    rm = lambda p: np.sqrt(((p - y) ** 2).mean())
    M = len(preds)
    counts = np.zeros(M)
    best = int(np.argmin([rm(p) for p in preds]))
    counts[best] = 1; cur = preds[best].copy(); cur_r = rm(cur)
    for _ in range(iters):
        n = counts.sum()
        cand = [rm((cur * n + preds[m]) / (n + 1)) for m in range(M)]
        m = int(np.argmin(cand))
        if cand[m] >= cur_r - 1e-6:
            break
        counts[m] += 1; cur = (cur * n + preds[m]) / (n + 1); cur_r = cand[m]
    return counts / counts.sum(), cur_r


def fit(exps, fold, d=None, seeds=None):
    d = d or load()
    _, val = fold_masks(d['ttr'], fold)
    m = val & eval_mask(d['ttr'])
    Y = d['Ytr'][m]
    P = []
    for e in exps:
        p, t, n = load_avg('oof', e, fold, (seeds or {}).get(e))
        assert (t == d['ttr'][m]).all(), f'horas OOF de {e} no coinciden'
        P.append(p)
    P = np.stack(P)                                                  # (M, n, 70, 35, 4)
    W, rm_single, rm_ens = np.zeros((len(exps), 4)), [], []
    for v in range(4):
        W[:, v], r = hill_climb(P[..., v].reshape(len(exps), -1), Y[..., v].ravel())
        rm_ens.append(r)
    rm_single = np.sqrt(((P - Y[None]) ** 2).mean((1, 2, 3)))       # (M, 4)
    return W, np.array(rm_ens), rm_single


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--fold', default='F1')
    ap.add_argument('--exps', nargs='+', required=True)
    ap.add_argument('--test-fold', help="fold de las predicciones de test a combinar (p. ej. 'full')")
    ap.add_argument('--out')
    a = ap.parse_args()
    W, rm_ens, rm_single = fit(a.exps, a.fold)
    for e, r in zip(a.exps, rm_single):
        print(f'{e:8s} score {1 - (r / D).mean():.4f} · rmse {np.round(r, 3)}')
    print('Pesos por variable (filas = exps, cols = RH T U V):')
    for e, w in zip(a.exps, W):
        print(f'  {e:8s} {np.round(w, 2)}')
    print(f'ENSAMBLE {a.fold}: score {1 - (rm_ens / D).mean():.4f} · rmse {np.round(rm_ens, 3)}')
    os.makedirs(os.path.join(ART, 'ens'), exist_ok=True)
    with open(os.path.join(ART, 'ens', f'weights_{a.fold}.json'), 'w') as f:
        json.dump(dict(exps=a.exps, W=W.tolist(), rmse=rm_ens.tolist()), f, indent=1)
    if a.test_fold and a.out:
        from .make_submission import to_submission
        P = 0
        for e, w in zip(a.exps, W):
            p, t, n = load_avg('test', e, a.test_fold)
            print(f'  test {e}_{a.test_fold}: {n} semillas')
            P = P + p * w[None, None, None, :]
        sub = to_submission(P, t)
        out = os.path.join(ROOT, a.out)
        os.makedirs(os.path.dirname(out), exist_ok=True)
        sub.to_csv(out, index=False)
        print('Guardado', out)


if __name__ == '__main__':
    main()


def fit_multi(exps, folds, d=None, seeds=None):
    """Hill climbing con las OOF de varios folds concatenadas (pesos robustos a la distancia temporal)."""
    from .data import load as _load
    d = d or _load()
    Ps, Ys = [], []
    for fold in folds:
        _, val = fold_masks(d['ttr'], fold)
        m = val & eval_mask(d['ttr'])
        Ys.append(d['Ytr'][m])
        Ps.append(np.stack([load_avg('oof', e, fold, (seeds or {}).get(e))[0] for e in exps]))
    P, Y = np.concatenate(Ps, 1), np.concatenate(Ys, 0)
    W, rm = np.zeros((len(exps), 4)), []
    for v in range(4):
        W[:, v], r = hill_climb(P[..., v].reshape(len(exps), -1), Y[..., v].ravel())
        rm.append(r)
    return W


def score_con_pesos(exps, W, fold, d=None, seeds=None):
    d = d or load()
    _, val = fold_masks(d['ttr'], fold)
    m = val & eval_mask(d['ttr'])
    Y = d['Ytr'][m]
    P = np.stack([load_avg('oof', e, fold, (seeds or {}).get(e))[0] for e in exps])
    Wn = W / W.sum(0, keepdims=True)
    Pe = (P * Wn[:, None, None, None, :]).sum(0)
    rm = np.sqrt(((Pe - Y) ** 2).mean((0, 1, 2)))
    return 1 - (rm / D).mean(), rm


def fit_T_hora(exps, folds, d=None, seeds=None, iters=40):
    """Pesos de T por hora UTC (hill climbing por hora sobre las OOF de varios folds).
    Validado con CV por días en F1 + G1: +0.002 (solo T; en RH y viento no ayuda)."""
    from .data import load as _load
    from .metric import hour as _hour
    d = d or _load()
    Ps, Ys, Hs = [], [], []
    for fold in folds:
        _, val = fold_masks(d['ttr'], fold)
        m = val & eval_mask(d['ttr'])
        Ys.append(d['Ytr'][m][..., 1]); Hs.append(_hour(d['ttr'][m]))
        Ps.append(np.stack([load_avg('oof', e, fold, (seeds or {}).get(e))[0][..., 1] for e in exps]))
    P, Y, H = np.concatenate(Ps, 1), np.concatenate(Ys, 0), np.concatenate(Hs)
    out = {e: {} for e in exps}
    for hh in sorted(set(H)):
        s = H == hh
        w, _ = hill_climb(P[:, s].reshape(len(exps), -1), Y[s].ravel(), iters)
        for e, x in zip(exps, w):
            out[e][int(hh)] = float(x)
    return out
