"""Baselines sin red: B0 climatología, B1 base física, B3 ridge por píxel (MOS).

    python -m src.baselines --fold F1
    python -m src.baselines --fold F1 F2 F3 --which B1 B3
"""
import argparse
import json
import os

import numpy as np
import torch

from .data import fold_masks, load, windows
from .features import climatology, fit_lapse, interp_to_wrf, make_grid, physical_base, static_features
from .metric import eval_mask, hour, official_score, relative_score
from .train import ART


def ridge_per_pixel(Ftr, Ytr, Fpred, lam=1.0, dev=None, chunk=350):
    """Ridge independiente por píxel y variable. F: (N, P, K) features por píxel; Y: (N, P, 4).
    Procesa los píxeles por bloques para no llenar la GPU."""
    dev = dev or ('cuda' if torch.cuda.is_available() else 'cpu')
    out = [np.empty(G.shape[:2] + (Ytr.shape[-1],), np.float32) for G in Fpred]
    T = lambda a: torch.as_tensor(np.ascontiguousarray(a), dtype=torch.float64, device=dev)
    for p0 in range(0, Ftr.shape[1], chunk):
        sl = slice(p0, p0 + chunk)
        F, Y = T(Ftr[:, sl]), T(Ytr[:, sl])
        mu, sd = F.mean(0), F.std(0) + 1e-6
        Fn = (F - mu) / sd
        Fn = torch.cat([Fn, torch.ones_like(Fn[..., :1])], -1)                 # (N, p, K+1)
        A = torch.einsum('npk,npj->pkj', Fn, Fn)
        A = A + lam * torch.eye(A.shape[-1], device=dev, dtype=A.dtype)
        A[:, -1, -1] -= lam                                                   # sin penalizar el intercepto
        Wt = torch.linalg.solve(A, torch.einsum('npk,npv->pkv', Fn, Y))      # (p, K+1, 4)
        for o, G in zip(out, Fpred):
            G = (T(G[:, sl]) - mu) / sd
            G = torch.cat([G, torch.ones_like(G[..., :1])], -1)
            o[:, sl] = torch.einsum('npk,pkv->npv', G, Wt).float().cpu().numpy()
    return out


def mos_features(W_interp, t, clim):
    """W_interp: (N, L, 70, 35, 4) GFS interpolado de la ventana. → (N, 2450, K)."""
    N = len(W_interp)
    h = hour(t)
    ang = 2 * np.pi * h / 24
    harm = np.stack([np.sin(ang), np.cos(ang), np.sin(2 * ang), np.cos(2 * ang)], 1)    # (N, 4)
    f = [W_interp.transpose(0, 2, 3, 1, 4).reshape(N, 2450, -1),
         clim[h].reshape(N, 2450, 4),
         np.broadcast_to(harm[:, None], (N, 2450, 4))]
    return np.concatenate(f, -1).astype(np.float32)


def run_fold(d, fold, which, save=True):
    Xtr, Ytr, ttr, Xte, tte, st = d['Xtr'], d['Ytr'], d['ttr'], d['Xte'], d['tte'], d['static']
    trn, val = fold_masks(ttr, fold)
    grid = make_grid(st)
    dz = static_features(st)['dz']
    clim = climatology(Ytr[trn], ttr[trn])
    It_tr, It_te = interp_to_wrf(Xtr, grid), interp_to_wrf(Xte, grid)
    lapse = fit_lapse(It_tr[trn], Ytr[trn], dz)
    tv, Yv = ttr[val], Ytr[val]
    preds, res = {}, {}

    if 'B0' in which:
        preds['B0'] = (clim[hour(tv)], clim[hour(tte)])
    if 'B1' in which:
        preds['B1'] = (physical_base(It_tr[val], dz, lapse), physical_base(It_te, dz, lapse))
        preds['B1_noCC'] = (physical_base(It_tr[val], dz, lapse, rh_cc=False),
                            physical_base(It_te, dz, lapse, rh_cc=False))
        preds['B1_interp'] = (It_tr[val], It_te)
    if 'B3' in which:
        def interp_w(X, t):
            W = windows(X, t)
            N, L = W.shape[:2]
            return interp_to_wrf(W.reshape(N * L, 17, 13, 4), grid).reshape(N, L, 70, 35, 4)
        Wtr_i, Wte_i = interp_w(Xtr, ttr), interp_w(Xte, tte)
        Ftr = mos_features(Wtr_i, ttr, clim)
        pv, pt = ridge_per_pixel(Ftr[trn], Ytr[trn].reshape(-1, 2450, 4),
                                 [Ftr[val], mos_features(Wte_i, tte, clim)])
        preds['B3'] = (pv.reshape(-1, 70, 35, 4), pt.reshape(-1, 70, 35, 4))

    mv, mt = eval_mask(tv), eval_mask(tte)
    for k, (Pv, Pt) in preds.items():
        Pv, Pt = Pv.copy(), Pt.copy()
        Pv[..., 0] = np.clip(Pv[..., 0], 0, 100); Pt[..., 0] = np.clip(Pt[..., 0], 0, 100)
        r = dict(lapse_gamma_K_per_km=lapse['gamma'] * 1000)
        if len(tv):
            sc, rm = official_score(Pv, Yv, tv)
            r.update(score=sc, rel=relative_score(Pv, Yv, tv, clim), rmse=rm)
            print(f'{k:10s} {fold}: oficial {sc:.4f} · rel {r["rel"]:.4f} · {rm}')
        res[k] = r
        if save:
            tag = f'{k}_{fold}_s0'
            for sub in ('oof', 'test', 'logs'):
                os.makedirs(os.path.join(ART, sub), exist_ok=True)
            if len(tv):
                np.savez(os.path.join(ART, 'oof', f'{tag}.npz'), P=Pv[mv], times=tv[mv])
            np.savez(os.path.join(ART, 'test', f'{tag}.npz'), P=Pt[mt], times=tte[mt])
            with open(os.path.join(ART, 'logs', f'{tag}.json'), 'w') as f:
                json.dump(dict(tag=tag, exp=k, fold=fold, **r), f, indent=1, default=float)
    print(f'γ ajustado ({fold}): {lapse["gamma"]*1000:.2f} K/km · intercepto {lapse["a"]:.2f} K')
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--fold', nargs='+', default=['F1'])
    ap.add_argument('--which', nargs='+', default=['B0', 'B1', 'B3'])
    a = ap.parse_args()
    d = load()
    for f in a.fold:
        run_fold(d, f, a.which)


if __name__ == '__main__':
    main()
