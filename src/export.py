"""Exporta el ensamble final a models/ para el producto (mismos pesos que la submission).

    python -m src.export --member S1r45:full:0-9 --member U1:full:0-4 --weights artifacts/ens/weights_F1.json

Escribe:
  models/<exp>_s<k>.pt        state_dict (fp32)
  models/stats_<exp>.npz      mu_x, sd_x, sd_y, clim_ref, lapse, mu_v, sd_v (del train 'full')
  models/config.json          miembros, config de cada uno y pesos por variable
  models/check_pred.npz       predicción de ~20 horas de train hecha con src/, para app/test_consistencia.py
"""
import argparse
import json
import os

import numpy as np
import torch

from .config import get_config
from .data import ROOT, load
from .train import ART, GPUData, build_model, predict, prepare

MODELS = os.path.join(ROOT, 'models')


def parse_member(s):
    exp, fold, seeds = s.split(':')
    a, b = seeds.split('-') if '-' in seeds else (seeds, seeds)
    return exp, fold, list(range(int(a), int(b) + 1))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--member', action='append', required=True)
    ap.add_argument('--weights', help='json de src.ensemble (pesos por variable); por defecto iguales')
    a = ap.parse_args()
    members = [parse_member(m) for m in a.member]
    W = None
    if a.weights:
        wj = json.load(open(a.weights))
        W = {e: w for e, w in zip(wj['exps'], wj['W'])}

    os.makedirs(MODELS, exist_ok=True)
    d = load()
    dev = 'cuda' if torch.cuda.is_available() else 'cpu'
    rng = np.random.default_rng(0)
    check_idx = np.sort(rng.choice(len(d['ttr']), 20, replace=False))
    conf, Pcheck = {'version': 1, 'members': []}, 0
    for exp, fold, seeds in members:
        cfg = get_config(exp)
        p = prepare(cfg, fold, d)
        st = p['stats']
        np.savez(os.path.join(MODELS, f'stats_{exp}.npz'), mu_x=st['mu_x'], sd_x=st['sd_x'], sd_y=st['sd_y'],
                 clim_ref=p['clim_ref'], lapse_a=st['lapse']['a'], lapse_gamma=st['lapse']['gamma'],
                 mu_v=st['mu_v'], sd_v=st['sd_v'])
        tr = GPUData(p['Wtr'], p['ttr'], p['Rtr'], p['Atr'], dev, p['Ytr'])
        sd = torch.as_tensor(p['sd_y'], device=dev)
        files, Pm = [], 0
        for s in seeds:
            sdict = torch.load(os.path.join(ART, 'ckpt', f'{exp}_{fold}_s{s}.pt'), map_location='cpu')
            fn = f'{exp}_s{s}.pt'
            torch.save({k: v.float().cpu() for k, v in sdict.items()}, os.path.join(MODELS, fn))
            files.append(fn)
            net = build_model(cfg, p).to(dev)
            net.load_state_dict(sdict)
            Pm = Pm + predict(net, tr, check_idx, sd)
        Pm = Pm / len(seeds)
        vw = W[exp] if W and exp in W else [1.0, 1.0, 1.0, 1.0]
        conf['members'].append(dict(name=exp, fold=fold, cfg=cfg.to_dict(), weights=files,
                                    stats=f'stats_{exp}.npz', var_weights=vw))
        Pcheck = Pcheck + Pm * np.array(vw, dtype=np.float32)
        print(f'{exp}: {len(seeds)} semillas · pesos por variable {vw}')
    wsum = np.array([m['var_weights'] for m in conf['members']], dtype=np.float32).sum(0)
    Pcheck = Pcheck / wsum
    Pcheck[..., 0] = np.clip(Pcheck[..., 0], 0, 100)
    np.savez(os.path.join(MODELS, 'check_pred.npz'), P=Pcheck, idx=check_idx, times=d['ttr'][check_idx])
    with open(os.path.join(MODELS, 'config.json'), 'w', encoding='utf-8') as f:
        json.dump(conf, f, indent=1, ensure_ascii=False)
    tot = sum(os.path.getsize(os.path.join(MODELS, x)) for x in os.listdir(MODELS))
    print(f'models/ = {tot/1e6:.1f} MB')


if __name__ == '__main__':
    main()
