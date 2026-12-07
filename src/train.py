"""Entrena un experimento en un fold y guarda checkpoint, OOF, predicción de test y log.

    python -m src.train --exp B2 --fold F1 --seed 0
    python -m src.train --exp B2 --fold F1 --set epochs=5 lr=1e-3
    python -m src.train --exp B2 --fold F1 --overfit        # sanity check: sobreajustar un batch
    python -m src.train --exp B2 --fold full --set epochs=28  # reentrenar con el 100 %

Todo el dataset vive en la GPU; los batches se arman por índice (sin DataLoader).
"""
import argparse
import json
import os
import random
import time

import numpy as np
import pandas as pd
import torch

from .config import get_config
from .data import ROOT, fold_masks, load, windows
from .features import (add_derived, climatology, solar, orografia, fit_lapse, interp_to_wrf, make_grid, mos_features, physical_base,
                       ridge_fit, ridge_predict, stack_static, static_features, x_stats)
from .losses import make_loss
from .metric import D as D_, eval_mask, hour, official_score, relative_score
from .models.starter import StarterNet
from .models.unet import UNet
from .models.dilnet import DilNet

ART = os.path.join(ROOT, 'artifacts')


def seed_all(s):
    random.seed(s); np.random.seed(s); torch.manual_seed(s); torch.cuda.manual_seed_all(s)
    torch.backends.cudnn.benchmark = False
    torch.backends.cudnn.deterministic = True


MOS_LAGS = (2, 1, 0, -1)


def mos_base(variante, fold, Xtr, ttr, Xte, tte, Ytr, trn, grid, clim):
    """Base MOS: ridge por píxel ajustado SOLO con el train del fold (caché en artifacts/mos/).
    'mos' = GFS local (t-2…t+1) + armónicos de la hora; 'mosc' = además la climatología horaria."""
    ruta = os.path.join(ART, 'mos', f'{fold}_{variante}_cf.npz')
    if os.path.exists(ruta):
        z = np.load(ruta)
        return z['Rtr'], z['Rte'], dict(W=z['W'], mu=z['mu'], sd=z['sd'])
    def feats(X, t):
        Wn = windows(X, t, MOS_LAGS)
        N, L = Wn.shape[:2]
        Wi = interp_to_wrf(Wn.reshape(N * L, 17, 13, 4), grid).reshape(N, L, 70, 35, 4)
        return mos_features(Wi, hour(t), clim[hour(t)] if variante == 'mosc' else None)
    Ftr, Fte = feats(Xtr, ttr), feats(Xte, tte)
    R = ridge_fit(Ftr[trn], Ytr[trn].reshape(-1, 2450, 4))
    Rtr = ridge_predict(Ftr, R).reshape(-1, 70, 35, 4)              # val/test: ajuste con todo el train
    # Filas de train: predicción "fuera de bloque" (5 bloques temporales) para que la red no vea
    # residuos optimistas de una regresión que ya conoce esas filas (stacking honesto)
    itr = np.where(trn)[0]
    for blq in np.array_split(itr, 5):
        resto = np.setdiff1d(itr, blq)
        Rb = ridge_fit(Ftr[resto], Ytr[resto].reshape(-1, 2450, 4))
        Rtr[blq] = ridge_predict(Ftr[blq], Rb).reshape(-1, 70, 35, 4)
    Rte = ridge_predict(Fte, R).reshape(-1, 70, 35, 4)
    Rtr[..., 0] = np.clip(Rtr[..., 0], 0, 100); Rte[..., 0] = np.clip(Rte[..., 0], 0, 100)
    os.makedirs(os.path.dirname(ruta), exist_ok=True)
    np.savez(ruta, Rtr=Rtr, Rte=Rte, **R)
    return Rtr, Rte, R


def similarity_weights(Xsrc, tsrc, Xtgt, ttgt, C=0.1):
    """Peso de cada hora de Xsrc según cuánto se parece su día al periodo objetivo (solo GFS, sin Y).
    Clasificador logístico día-fuente vs. día-objetivo con el perfil diario del GFS (media del dominio y
    dos cuadrantes, a las 00/06/12/18 UTC). Devuelve odds p/(1-p) por hora, normalizadas a media 1."""
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import StandardScaler

    def day_feats(X, t):
        h = hour(t); dd = np.array([k[:8] for k in t]); keys = sorted(set(dd)); out = []
        for k in keys:
            s = dd == k; f = []
            for hh in (0, 6, 12, 18):
                q = s & (h == hh)
                x = X[q if q.any() else s].mean(0)
                f += list(x.mean((0, 1))) + list(x[:8, :6].mean((0, 1))) + list(x[9:, 7:].mean((0, 1)))
            out.append(f)
        return np.array(out), keys, dd
    Fs, ks, dds = day_feats(Xsrc, tsrc); Ft, _, _ = day_feats(Xtgt, ttgt)
    sc = StandardScaler().fit(np.vstack([Fs, Ft]))
    clf = LogisticRegression(C=C, max_iter=2000).fit(sc.transform(np.vstack([Fs, Ft])), np.r_[np.zeros(len(Fs)), np.ones(len(Ft))])
    pr = clf.predict_proba(sc.transform(Fs))[:, 1]
    odds = dict(zip(ks, pr / (1 - pr)))
    w = np.array([odds[k] for k in dds])
    return w / w.mean()


def days_to_end(t, trn):
    """Días desde cada hora hasta la última hora del train del fold (≥0 en el train)."""
    ts = pd.to_datetime(t, format='%Y%m%d%H')
    return ((ts[trn].max() - ts) / pd.Timedelta(days=1)).values.astype(np.float64)


# ---------------------------------------------------------------------------
# Preparación (todas las stats salen SOLO del train del fold)
# ---------------------------------------------------------------------------
def prepare(cfg, fold, d=None):
    d = d or load()
    Xtr, Ytr, ttr, Xte, tte, st = d['Xtr'], d['Ytr'], d['ttr'], d['Xte'], d['tte'], d['static']
    trn, val = fold_masks(ttr, fold)
    grid = make_grid(st)
    dz = static_features(st)['dz']

    mu_x, sd_x = x_stats(Xtr[trn])
    clim = climatology(Ytr[trn], ttr[trn])               # para el score relativo (siempre el mismo)
    clim_ref = clim
    if cfg.clim_days > 0:
        days = days_to_end(ttr, trn)
        rec = trn & (days < cfg.clim_days)
        clim_ref = climatology(Ytr[rec], ttr[rec])
    It_tr, It_te = interp_to_wrf(Xtr, grid), interp_to_wrf(Xte, grid)
    lapse = fit_lapse(It_tr[trn], Ytr[trn], dz)
    if cfg.base_lapse_h:                     # un (a, γ) por hora UTC, ajustado solo con el train del fold
        htr_, hte_ = hour(ttr), hour(tte)
        lapse_h = [fit_lapse(It_tr[trn & (htr_ == k)], Ytr[trn & (htr_ == k)], dz) for k in range(24)]
        def base_h(It, hh):
            B = np.empty_like(It)
            for k in range(24):
                m = hh == k
                if m.any():
                    B[m] = physical_base(It[m], dz, lapse_h[k], rh_cc=cfg.base_cc)
            return B
        Btr, Bte = base_h(It_tr, htr_), base_h(It_te, hte_)
        lapse = dict(lapse, a_h=[l['a'] for l in lapse_h], gamma_h=[l['gamma'] for l in lapse_h])
    else:
        Btr, Bte = physical_base(It_tr, dz, lapse, rh_cc=cfg.base_cc), physical_base(It_te, dz, lapse, rh_cc=cfg.base_cc)

    mos = None
    if cfg.target == 'clim':
        Rtr, Rte = clim_ref[hour(ttr)], clim_ref[hour(tte)]
    elif cfg.target == 'base':
        Rtr, Rte = Btr, Bte
    elif cfg.target in ('mos', 'mosc'):
        Rtr, Rte, mos = mos_base(cfg.target, fold, Xtr, ttr, Xte, tte, Ytr, trn, grid, clim)
    else:
        raise ValueError(cfg.target)
    sd_y = (Ytr[trn] - Rtr[trn]).std((0, 1, 2)).astype(np.float32)

    mu_v, sd_v = Ytr[trn].mean((0, 1, 2)), Ytr[trn].std((0, 1, 2))   # para normalizar inputs aux
    O_tr = O_te = oro_stats = None
    if 'oro' in cfg.aux:                     # viento del GFS contra el relieve (t y t−1), normalizado con el train del fold
        O_tr = orografia(It_tr, windows(It_tr, ttr, (1,))[:, 0], st)
        O_te = orografia(It_te, windows(It_te, tte, (1,))[:, 0], st)
        mu_o, sd_o = O_tr[trn].mean((0, 2, 3), keepdims=True), O_tr[trn].std((0, 2, 3), keepdims=True)
        O_tr, O_te = (O_tr - mu_o) / sd_o, (O_te - mu_o) / sd_o
        oro_stats = dict(mu=mu_o.ravel(), sd=sd_o.ravel())
    def aux_of(t, B, O=None):
        parts = []
        for a in cfg.aux:
            if a == 'sol':                       # geometría solar: ya está en escala ~0-1
                parts.append(solar(t, st))
                continue
            if a == 'oro':
                parts.append(O)
                continue
            src = {'clim': clim_ref[hour(t)], 'base': B}[a]
            parts.append(((src - mu_v) / sd_v).transpose(0, 3, 1, 2))
        return np.concatenate(parts, 1).astype(np.float32) if parts else None

    if cfg.derived:                          # normalización de las 6 variables con el train del fold
        Xtr_in, Xte_in = add_derived(Xtr), add_derived(Xte)
        mu_x, sd_x = x_stats(Xtr_in[trn])
    else:
        Xtr_in, Xte_in = Xtr, Xte
    Wtr = (windows(Xtr_in, ttr, cfg.lags, cfg.init_frame) - mu_x) / sd_x
    Wte = (windows(Xte_in, tte, cfg.lags, cfg.init_frame) - mu_x) / sd_x
    if cfg.ctx_dia:                          # contexto diario: 24 cuadros extra al final de la ventana
        Wtr = np.concatenate([Wtr, (windows(Xtr_in, ttr, 'dia') - mu_x) / sd_x], 1)
        Wte = np.concatenate([Wte, (windows(Xte_in, tte, 'dia') - mu_x) / sd_x], 1)
    return dict(
        trn=trn, val=val, ttr=ttr, tte=tte, Ytr=Ytr, grid=grid,
        static=stack_static(st, cfg.static_feats), Wtr=Wtr, Wte=Wte, Rtr=Rtr, Rte=Rte,
        Atr=aux_of(ttr, Btr, O_tr), Ate=aux_of(tte, Bte, O_te), sd_y=sd_y, clim=clim, clim_ref=clim_ref,
        days=days_to_end(ttr, trn),
        stats=dict(mu_x=mu_x, sd_x=sd_x, sd_y=sd_y, lapse=lapse, mu_v=mu_v, sd_v=sd_v, oro=oro_stats), mos=mos,
    )


class _InvGrad(torch.autograd.Function):
    """Inversión de gradiente (DANN): identidad hacia adelante, −λ·grad hacia atrás."""
    @staticmethod
    def forward(ctx, x, lam):
        ctx.lam = lam
        return x.view_as(x)

    @staticmethod
    def backward(ctx, g):
        return -ctx.lam * g, None


class Dominio(torch.nn.Module):
    """Clasificador train-vs-periodo a predecir sobre los rasgos que entran a la última capa (promedio espacial)."""
    def __init__(self, c, h=64):
        super().__init__()
        self.mlp = torch.nn.Sequential(torch.nn.Linear(c, h), torch.nn.ReLU(), torch.nn.Dropout(0.1), torch.nn.Linear(h, 2))

    def forward(self, f, lam):
        return self.mlp(_InvGrad.apply(f.float().mean((2, 3)), lam))


def capa_final(model):
    return model.dec[-1] if isinstance(model, StarterNet) else model.head


def build_model(cfg, p):
    n_aux = 0 if p['Atr'] is None else p['Atr'].shape[1]          # 4 por clim/base, 3 por sol
    if cfg.model == 'starter':
        return StarterNet(p['grid'], p['static'], n_lags=(24 if cfg.lags == 'dia' else len(cfg.lags)) + int(cfg.init_frame), n_aux=n_aux,
                          n_vars=6 if cfg.derived else 4, gfs_interp=cfg.gfs_interp, w=cfg.width, n_static_learn=cfg.n_static_learn)
    if cfg.model == 'unet':
        return UNet(p['grid'], p['static'], n_lags=(24 if cfg.lags == 'dia' else len(cfg.lags)) + int(cfg.init_frame), n_aux=n_aux,
                    n_vars=6 if cfg.derived else 4, w=cfg.width,
                    n_static_learn=cfg.n_static_learn, dropout=cfg.dropout)
    if cfg.model == 'dilnet':
        return DilNet(p['grid'], p['static'], n_lags=(24 if cfg.lags == 'dia' else len(cfg.lags)) + int(cfg.init_frame), n_aux=n_aux,
                      n_vars=6 if cfg.derived else 4, w=cfg.width, n_bloques=cfg.bloques, se=cfg.se, mapas_hora=cfg.mapas_hora,
                      n_static_learn=cfg.n_static_learn, dropout=cfg.dropout, ctx_dia=cfg.ctx_dia)
    raise ValueError(cfg.model)


class GPUData:
    """Tensores en el dispositivo; batch(idx) arma (x, h, aux, ref)."""
    def __init__(self, W, t, R, A, dev, Y=None):
        T = lambda a: None if a is None else torch.as_tensor(a, dtype=torch.float32, device=dev)
        self.W, self.R, self.A, self.Y = T(W), T(R), T(A), T(Y)
        self.h = torch.as_tensor(hour(t), device=dev)

    def batch(self, idx):
        idx = torch.as_tensor(idx, device=self.W.device)
        return (self.W[idx], self.h[idx], None if self.A is None else self.A[idx], self.R[idx],
                None if self.Y is None else self.Y[idx])


@torch.no_grad()
def predict(model, data, idx, sd, amp=False, bs=128):
    model.eval(); out = []
    for s in range(0, len(idx), bs):
        x, h, a, r, _ = data.batch(idx[s:s + bs])
        with torch.autocast('cuda', dtype=torch.float16, enabled=amp):
            o = model(x, h, a)
        out.append((r + o.float() * sd).cpu().numpy())
    P = np.concatenate(out)
    P[..., 0] = np.clip(P[..., 0], 0, 100)
    return P


def run(cfg, fold, seed, d=None, save=True, verbose=True):
    seed_all(seed)
    dev = 'cuda' if torch.cuda.is_available() else 'cpu'
    amp = cfg.amp and dev == 'cuda'
    d = d or load()
    p = prepare(cfg, fold, d)
    itr, ival = np.where(p['trn'])[0], np.where(p['val'])[0]
    tval = p['ttr'][ival]; Yval = p['Ytr'][ival]
    sw, days = None, p['days']
    if cfg.pseudo:
        # E9: filas pseudo-etiquetadas (val del fold en la simulación; test en 'full') al final del train
        z = np.load(os.path.join(ART, 'pseudo', cfg.pseudo + '.npz'))
        Pp, tp = z['P'].astype(np.float32), z['times'].astype(str)
        src_t, W_, R_, A_ = ((p['tte'], p['Wte'], p['Rte'], p['Ate']) if fold == 'full'
                             else (p['ttr'], p['Wtr'], p['Rtr'], p['Atr']))
        pos = {k: i for i, k in enumerate(src_t)}
        ip = np.array([pos[k] for k in tp])
        n0 = len(p['ttr'])
        cat = lambda a, b: None if a is None else np.concatenate([a, b[ip]])
        Wtr, Rtr, Atr = np.concatenate([p['Wtr'], W_[ip]]), np.concatenate([p['Rtr'], R_[ip]]), cat(p['Atr'], A_)
        ttr_all, Ytr_all = np.concatenate([p['ttr'], tp]), np.concatenate([p['Ytr'], Pp])
        itr = np.concatenate([itr, n0 + np.arange(len(ip))])
        sw = np.ones(len(ttr_all), np.float32); sw[n0:] = cfg.pseudo_w
        days = np.concatenate([p['days'], np.zeros(len(ip))])          # lo más reciente
        tr = GPUData(Wtr, ttr_all, Rtr, Atr, dev, Ytr_all)
    else:
        tr = GPUData(p['Wtr'], p['ttr'], p['Rtr'], p['Atr'], dev, p['Ytr'])
    te = GPUData(p['Wte'], p['tte'], p['Rte'], p['Ate'], dev)
    if cfg.da_w > 0:
        tgt, itg = (te, np.arange(len(p['tte']))) if fold == 'full' else (tr, ival)
    tr_t = np.concatenate([p['ttr'], tp]) if cfg.pseudo else p['ttr']
    sd = torch.as_tensor(p['sd_y'], device=dev)
    sw_t = None if sw is None else torch.as_tensor(sw, device=dev)
    vw = torch.as_tensor(cfg.loss_w, dtype=torch.float32, device=dev); vw = vw / vw.mean()

    model = build_model(cfg, p).to(dev)
    dom = None
    if cfg.da_w > 0:                          # entradas sin etiqueta del periodo a predecir: val del fold, o el test en 'full'
        rasgos = {}
        capa_final(model).register_forward_hook(lambda m, inp, out: rasgos.__setitem__('f', inp[0]) if rasgos.get('on') else None)
        dom = Dominio(capa_final(model).in_channels).to(dev)
        opt_dom = torch.optim.AdamW(dom.parameters(), lr=cfg.lr, weight_decay=1e-4)
    ema = None
    if cfg.ema > 0:
        ema = torch.optim.swa_utils.AveragedModel(
            model, multi_avg_fn=torch.optim.swa_utils.get_ema_multi_avg_fn(cfg.ema))
    opt = torch.optim.AdamW(model.parameters(), lr=cfg.lr, weight_decay=cfg.wd)
    steps = cfg.epochs * int(np.ceil(len(itr) / cfg.bs))
    if cfg.sched == 'onecycle':
        sched = torch.optim.lr_scheduler.OneCycleLR(opt, max_lr=cfg.lr, total_steps=steps)
    else:
        wu = max(1, int(cfg.warmup * steps))
        f = lambda s: (s + 1) / wu if s < wu else 0.5 * (1 + np.cos(np.pi * (s - wu) / max(1, steps - wu)))
        sched = torch.optim.lr_scheduler.LambdaLR(opt, f)
    scaler = torch.amp.GradScaler('cuda', enabled=amp)
    loss_fn = make_loss(cfg.loss, sd, cfg.loss_w)
    n_par = sum(q.numel() for q in model.parameters())
    if verbose:
        print(f'[{cfg.exp}|{fold}|s{seed}] params {n_par/1e6:.2f}M · train {len(itr)} · val {len(ival)} · '
              f'lapse γ={p["stats"]["lapse"]["gamma"]*1000:.2f} K/km · dev {dev}', flush=True)

    wsim = None
    if cfg.sim_w > 0:                         # parecido al periodo a predecir: val del fold, o el test en 'full'
        assert not cfg.pseudo
        Xt, tt = (d['Xte'], d['tte']) if fold == 'full' else (d['Xtr'][ival], d['ttr'][ival])
        wsim = np.ones(len(p['ttr']))
        wsim[itr] = similarity_weights(d['Xtr'][itr], d['ttr'][itr], Xt, tt)
    hist, best, best_state, best_ep, bad = [], -9e9, None, -1, 0
    for ep in range(cfg.epochs):
        model.train(); t0 = time.time(); tot = 0.0
        if cfg.recency_tau > 0 or cfg.peso_eval != 1.0:
            w = np.exp(-days[itr] / cfg.recency_tau) if cfg.recency_tau > 0 else np.ones(len(itr))
            if wsim is not None:
                w = (1 - cfg.sim_w) * w / w.mean() + cfg.sim_w * wsim[itr]
            if cfg.peso_eval != 1.0:            # las horas que evalúa Kaggle se muestrean más
                w = w * np.where(eval_mask(tr_t[itr]), cfg.peso_eval, 1.0)
            perm = np.random.choice(itr, len(itr), replace=True, p=w / w.sum())
        else:
            perm = np.random.permutation(itr)
        for s in range(0, len(perm), cfg.bs):
            bidx = perm[s:s + cfg.bs]
            x, h, a, r, y = tr.batch(bidx)
            if cfg.noise > 0:
                x = x + cfg.noise * torch.randn_like(x)
            yt = (y - r) / sd
            if dom is not None:
                rasgos['on'] = True
            with torch.autocast('cuda', dtype=torch.float16, enabled=amp):
                out = model(x, h, a)
            if dom is not None:
                f_src = rasgos['f']
                xt_, ht_, at_, _, _ = tgt.batch(np.random.choice(itg, len(bidx)))
                with torch.autocast('cuda', dtype=torch.float16, enabled=amp):
                    model(xt_, ht_, at_)
                f_tgt = rasgos['f']; rasgos['on'] = False
                prog = (ep * len(perm) + s) / (cfg.epochs * len(perm))
                lam = 2.0 / (1.0 + np.exp(-10 * prog)) - 1.0
                lg = dom(torch.cat([f_src, f_tgt]), lam)
                lab = torch.cat([torch.zeros(len(f_src)), torch.ones(len(f_tgt))]).long().to(dev)
                loss_dom = torch.nn.functional.cross_entropy(lg, lab)
            if sw_t is None:
                loss = loss_fn(out.float(), yt)
            else:                                    # MSE normalizada con peso por muestra (pseudo-etiquetas)
                wb = sw_t[torch.as_tensor(bidx, device=dev)]
                per = (((out.float() - yt) ** 2).mean((1, 2)) * vw).mean(1)
                loss = (per * wb).sum() / wb.sum()
            opt.zero_grad(set_to_none=True)
            if dom is not None:
                opt_dom.zero_grad(set_to_none=True)
                loss_tot = loss + cfg.da_w * loss_dom
                scaler.scale(loss_tot).backward(); scaler.step(opt); scaler.step(opt_dom); scaler.update(); sched.step()
            else:
                scaler.scale(loss).backward(); scaler.step(opt); scaler.update(); sched.step()
            if ema is not None:
                ema.update_parameters(model)
            tot += loss.item() * len(x)
        if dev == 'cuda':
            torch.cuda.synchronize()
        rec = dict(ep=ep + 1, loss=tot / len(perm), sec=time.time() - t0)
        evm = ema.module if ema is not None else model
        if len(ival):
            P = predict(evm, tr, ival, sd, amp)
            sc, rm = official_score(P, Yval, tval)
            rec.update(score=sc, rel=relative_score(P, Yval, tval, p['clim']), rmse=rm)
            # selección de época con las variables que se entrenan (especialistas: solo esas)
            usar = [k for k, wv in enumerate(cfg.loss_w) if wv > 0]
            sc_sel = 1 - np.mean([list(rm.values())[k] / D_[k] for k in usar])
            if sc_sel > best:
                best, best_ep, bad = sc_sel, ep + 1, 0
                best_state = {k: v.detach().clone() for k, v in evm.state_dict().items()}
            else:
                bad += 1
        hist.append(rec)
        if verbose:
            s = f'  ep {ep+1:02d} · loss {rec["loss"]:.4f} · {rec["sec"]:.1f}s'
            if 'score' in rec:
                s += f' · oficial {rec["score"]:.4f} · rel {rec["rel"]:.4f} · {rec["rmse"]}'
            print(s, flush=True)
        if cfg.patience and bad >= cfg.patience:
            break
        if fold == 'full' and cfg.stop_ep and ep + 1 >= cfg.stop_ep:   # época validada en F1 y G1
            break

    if best_state is None:                      # fold 'full': última época
        best_state = {k: v.detach().clone() for k, v in evm.state_dict().items()}
        best_ep = len(hist)
    evm.load_state_dict(best_state)

    tag = f'{cfg.exp}_{fold}_s{seed}'
    res = dict(tag=tag, exp=cfg.exp, fold=fold, seed=seed, best_ep=best_ep, params=n_par,
               sec_per_epoch=float(np.mean([h['sec'] for h in hist])), cfg=cfg.to_dict())
    m_val = eval_mask(tval)
    m_te = eval_mask(p['tte'])
    if len(ival):
        P = predict(evm, tr, ival, sd, amp)
        sc, rm = official_score(P, Yval, tval)
        res.update(score=sc, rel=relative_score(P, Yval, tval, p['clim']), rmse=rm)
    Pte = predict(evm, te, np.arange(len(p['tte'])), sd, amp)

    if save:
        for sub in ('ckpt', 'oof', 'test', 'logs'):
            os.makedirs(os.path.join(ART, sub), exist_ok=True)
        torch.save(best_state, os.path.join(ART, 'ckpt', f'{tag}.pt'))
        if len(ival):
            np.savez(os.path.join(ART, 'oof', f'{tag}.npz'), P=P[m_val], times=tval[m_val])
        np.savez(os.path.join(ART, 'test', f'{tag}.npz'), P=Pte[m_te], times=p['tte'][m_te])
        lista = lambda v: v.tolist() if isinstance(v, np.ndarray) else v
        st = {k: ({kk: lista(vv) for kk, vv in v.items()} if isinstance(v, dict) else lista(v)) for k, v in p['stats'].items()}
        with open(os.path.join(ART, 'logs', f'{tag}.json'), 'w') as f:
            json.dump(dict(res, hist=hist, stats=st), f, indent=1, default=float)
    if verbose and 'score' in res:
        print(f'==> {tag}: oficial {res["score"]:.4f} · rel {res["rel"]:.4f} · {res["rmse"]} · '
              f'mejor ép {best_ep} · {res["sec_per_epoch"]:.1f}s/ép', flush=True)
    return res


def overfit_one_batch(cfg, fold, steps=600, d=None):
    """Sanity check: la pérdida sobre un único batch fijo debe ir a ~0."""
    seed_all(0)
    dev = 'cuda' if torch.cuda.is_available() else 'cpu'
    p = prepare(cfg, fold, d)
    tr = GPUData(p['Wtr'], p['ttr'], p['Rtr'], p['Atr'], dev, p['Ytr'])
    sd = torch.as_tensor(p['sd_y'], device=dev)
    model = build_model(cfg, p).to(dev)
    opt = torch.optim.Adam(model.parameters(), lr=1e-3)
    idx = np.where(p['trn'])[0][:cfg.bs]
    x, h, a, r, y = tr.batch(idx)
    yt = (y - r) / sd
    for s in range(steps + 1):
        loss = torch.nn.functional.mse_loss(model(x, h, a), yt)
        opt.zero_grad(); loss.backward(); opt.step()
        if s % 100 == 0:
            print(f'  paso {s:4d} · mse normalizado {loss.item():.5f}', flush=True)
    return loss.item()


def keep_awake():
    """En Windows, pide al sistema no suspenderse por inactividad mientras corre el proceso."""
    if os.name == 'nt':
        import ctypes
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | 0x00000001)   # CONTINUOUS | SYSTEM_REQUIRED


def main():
    keep_awake()
    ap = argparse.ArgumentParser()
    ap.add_argument('--exp', default='B2')
    ap.add_argument('--fold', default='F1')
    ap.add_argument('--seed', type=int, nargs='+', default=[0])
    ap.add_argument('--set', nargs='*', default=[], help='overrides key=value')
    ap.add_argument('--overfit', action='store_true')
    a = ap.parse_args()
    cfg = get_config(a.exp, **dict(kv.split('=', 1) for kv in a.set))
    d = load()
    if a.overfit:
        overfit_one_batch(cfg, a.fold, d=d)
        return
    for s in a.seed:
        run(cfg, a.fold, s, d=d)


if __name__ == '__main__':
    main()
