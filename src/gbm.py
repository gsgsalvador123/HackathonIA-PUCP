"""E7 · LightGBM por píxel sobre la corrección de la base física (otra familia para el ensamble).

    python -m src.gbm --fold F1      # guarda artifacts/oof/GBM_F1_s0.npz y artifacts/logs/GBM_F1_s0.json
    python -m src.gbm --fold full    # guarda artifacts/test/GBM_full_s0.npz y artifacts/ckpt/GBM_full_v*.txt

Cada fila es un píxel en una hora evaluada (00, 03, …, 21 UTC). El objetivo es Y − base (la misma base física
de las redes). Features: base, climatología horaria del train, GFS interpolado en t−2, t−1 y t, contexto del día
(media diaria del GFS interpolado y rango diario de T), medias del dominio del GFS, relieve y hora (sin/cos).
Pesos de muestra por recencia (τ = 45 días), igual que las redes.
"""
import argparse
import json
import os
import time

import numpy as np

from .config import get_config
from .data import load, windows
from .features import interp_to_wrf, static_features
from .metric import eval_mask, hour, official_score
from .train import ART, prepare

STATIC = ('dem', 'dz', 'slope', 'asp_sin', 'asp_cos', 'tpi3', 'tpi5', 'tpi9', 'tpi15', 'lat', 'lon')
PARAMS = dict(objective='regression', learning_rate=0.08, num_leaves=255, min_data_in_leaf=500,
              feature_fraction=0.8, bagging_fraction=0.7, bagging_freq=1, lambda_l2=1.0, max_bin=255,
              num_threads=12, verbose=-1, seed=0)


def features(X, t, idx, grid, base, clim, st):
    """Matriz (len(idx)·2450, F) para las horas idx."""
    It = interp_to_wrf(X, grid)                                      # (n, 70, 35, 4)
    Wn = windows(It, t, (2, 1, 0))[idx]                              # (m, 3, 70, 35, 4)
    day = np.array([k[:8] for k in t])
    dmean, drng = {}, {}
    for k in set(day[idx]):
        s = day == k
        dmean[k] = It[s].mean(0); drng[k] = It[s][..., 1].max(0) - It[s][..., 1].min(0)
    h = hour(t[idx]).astype(np.float32)
    m, P = len(idx), 70 * 35
    cols = [base[idx].reshape(m, P, 4), clim[hour(t[idx])].reshape(m, P, 4)]
    cols += [Wn[:, j].reshape(m, P, 4) for j in range(3)]
    cols += [np.stack([dmean[k] for k in day[idx]]).reshape(m, P, 4), np.stack([drng[k] for k in day[idx]]).reshape(m, P, 1)]
    cols += [np.repeat(X[idx].mean((1, 2))[:, None, :], P, 1)]
    cols += [np.broadcast_to(np.stack([st[n] for n in STATIC], -1).reshape(1, P, -1), (m, P, len(STATIC)))]
    ang = 2 * np.pi * h / 24
    cols += [np.repeat(np.stack([np.sin(ang), np.cos(ang)], -1)[:, None, :], P, 1)]
    return np.concatenate(cols, -1).reshape(m * P, -1).astype(np.float32)


def run(fold, rounds=None, max_rounds=1200):
    import lightgbm as lgb
    d = load()
    cfg = get_config('DB')                          # misma base física, stats y recencia que DilNet
    p = prepare(cfg, fold, d)
    st = static_features(d['static'])
    ttr, tte = d['ttr'], d['tte']
    itr = np.where(p['trn'] & eval_mask(ttr))[0]
    w = np.repeat(np.exp(-p['days'][itr] / cfg.recency_tau), 70 * 35)
    Ftr = features(d['Xtr'], ttr, itr, p['grid'], p['Rtr'], p['clim_ref'], st)
    Rtr = (d['Ytr'][itr] - p['Rtr'][itr]).reshape(-1, 4)
    if fold == 'full':
        ite = np.where(eval_mask(tte))[0]
        Fev = features(d['Xte'], tte, ite, p['grid'], p['Rte'], p['clim_ref'], st); Bev = p['Rte'][ite]; tev = tte[ite]
    else:
        ite = np.where(p['val'] & eval_mask(ttr))[0]
        Fev = features(d['Xtr'], ttr, ite, p['grid'], p['Rtr'], p['clim_ref'], st); Bev = p['Rtr'][ite]; tev = ttr[ite]
    print(f'[GBM|{fold}] train {Ftr.shape} · eval {Fev.shape}', flush=True)
    P = Bev.copy().astype(np.float64)
    best, t0 = [], time.time()
    for v in range(4):
        dtr = lgb.Dataset(Ftr, Rtr[:, v], weight=w, free_raw_data=False)
        if fold == 'full':
            bst = lgb.train(PARAMS, dtr, num_boost_round=rounds[v])
            bi = rounds[v]
            os.makedirs(os.path.join(ART, 'ckpt'), exist_ok=True)
            bst.save_model(os.path.join(ART, 'ckpt', f'GBM_full_v{v}.txt'))
        else:
            Yv = (d['Ytr'][ite][..., v] - Bev[..., v]).ravel()
            dva = lgb.Dataset(Fev, Yv, reference=dtr)
            bst = lgb.train(PARAMS, dtr, num_boost_round=max_rounds, valid_sets=[dva],
                            callbacks=[lgb.early_stopping(100, verbose=False)])
            bi = bst.best_iteration
        P[..., v] += bst.predict(Fev, num_iteration=bi).reshape(P.shape[:-1])
        best.append(int(bi))
        print(f'  var {v}: {bi} árboles · {time.time() - t0:.0f}s', flush=True)
    P = P.astype(np.float32); P[..., 0] = np.clip(P[..., 0], 0, 100)
    kind = 'test' if fold == 'full' else 'oof'
    os.makedirs(os.path.join(ART, kind), exist_ok=True)
    np.savez(os.path.join(ART, kind, f'GBM_{fold}_s0.npz'), P=P, times=tev)
    res = dict(tag=f'GBM_{fold}_s0', fold=fold, rounds=best)
    if fold != 'full':
        sc, rm = official_score(P, d['Ytr'][ite], tev)
        res.update(score=sc, rmse=rm)
        print(f'==> GBM_{fold}: oficial {sc:.4f} · {rm} · árboles {best}', flush=True)
    json.dump(res, open(os.path.join(ART, 'logs', f'GBM_{fold}_s0.json'), 'w'), indent=1)
    return res


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--fold', required=True)
    ap.add_argument('--rounds', nargs=4, type=int)
    a = ap.parse_args()
    run(a.fold, a.rounds)
