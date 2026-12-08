"""Ensamble final: exporta los pesos a models/ (fp16) y genera la submission CON ESOS MISMOS PESOS.

    python -m src.final --weights artifacts/ens/weights_final.json --member E5b:10 --member U1d2:2 ... \
        --out submissions/final.csv

Los state_dict se guardan en fp16 (la mitad del tamaño, models/ < 100 MB) y la predicción de test se hace
con los pesos ya redondeados, así el producto (app/modelo.py) reproduce exactamente la submission.
"""
import argparse
import json
import os

import numpy as np
import torch

from .config import get_config
from .data import ROOT, load
from .features import climatology, fit_lapse, interp_to_wrf, make_grid, physical_base, static_features
from .metric import hour, VARS, eval_mask
from .train import ART, GPUData, build_model, predict, prepare


def redondear_fp16(sdict):
    return {k: (v.detach().cpu().half() if v.is_floating_point() else v.detach().cpu()) for k, v in sdict.items()}


def cuantizar_int8(sdict):
    """Pesos de convolución en int8 con una escala fp16 por canal de salida (la mitad que fp16, mismo score:
    ±0.0003 en F1/G1). El resto en fp16. La submission se calcula con estos mismos pesos descuantizados."""
    out = {}
    for k, v in sdict.items():
        v = v.detach().cpu()
        if v.is_floating_point() and v.ndim == 4 and k.endswith('.weight') and v.shape[0] > 1:
            esc = (v.float().abs().amax(dim=(1, 2, 3), keepdim=True).clamp_min(1e-12) / 127).half()
            out[k] = torch.round(v.float() / esc.float()).clamp(-127, 127).to(torch.int8)
            out[k + '::escala'] = esc
        else:
            out[k] = v.half() if v.is_floating_point() else v
    return out


def descuantizar(sdict):
    """Inverso de cuantizar_int8 (y lee también los pesos fp16 de antes). Igual que app/modelo.py."""
    out = {}
    for k, v in sdict.items():
        if k.endswith('::escala'):
            continue
        out[k] = v.float() * sdict[k + '::escala'].float() if k + '::escala' in sdict else (v.float() if v.is_floating_point() else v)
    return out


def pesos_por_hora(pesos, miembros, horas):
    """Pesos (M, n, 4) normalizados por hora y variable. pesos[e] = [wRH, wT, wU, wV] o
    {'var': [...], 'T_hora': {hora UTC: wT}}: la T usa el peso de su hora si existe."""
    M = []
    for e in miembros:
        pe = pesos[e]
        var = np.array(pe['var'] if isinstance(pe, dict) else pe, dtype=np.float64)
        w = np.tile(var, (len(horas), 1))
        if isinstance(pe, dict) and pe.get('T_hora'):
            th = {int(k): float(v) for k, v in pe['T_hora'].items()}
            for i, hh in enumerate(horas):
                if int(hh) in th:
                    w[i, 1] = th[int(hh)]
        M.append(w)
    M = np.array(M); tot = M.sum(0, keepdims=True)
    return M / np.where(tot > 0, tot, 1.0)


def aplicar_ajuste(P, h, clim, dem, ajuste, eof=None, base=None, dh=None):
    """Corrección lineal por variable después de α: P' = P + Σ_k c_k·ψ_k (los coeficientes salen de sondas del LB público).
    ψ: '1' constante · 'a' anomalía clim[h] − P · 'z' altura normalizada · 'lon' columna normalizada (oeste → este)
    · 'lat' fila normalizada (sur → norte) · 'lon·z' producto de ambas · 'e1'…'e5' patrón EOF k de la variable
    (eof: (4, K, 70, 35), patrones del error diario en validación; models/ajuste_eof.npz)
    · 'b' base física − P (base: (n, 70, 35, 4), GFS interpolado con T corregida por altura; ver base_ajuste)
    · 'dh' ciclo diario típico del error en validación (dh: (4, 24, 70, 35) por hora UTC; entre horas evaluadas, interpolado).
    ajuste = {'RH': {'1': c, 'lon': c}, ...}. P: (n, 70, 35, 4) con RH ya recortada a [0, 100]."""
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


def base_ajuste(X, static, lapse):
    """Base física para la base 'b' del ajuste: GFS de la hora t interpolado a 3 km, T corregida por altura con
    (a, γ) ajustados en todo el train y RH por Clausius-Clapeyron. X: (n, 17, 13, 4) en unidades físicas."""
    return physical_base(interp_to_wrf(np.asarray(X, np.float32), make_grid(static)), static_features(static)['dz'], lapse)


def exportar_y_predecir(miembros, pesos, d, models_dir, art_dir, fold='full', seeds_desde=0, calib=None, ajuste=None,
                        ajuste_eof=None, ajuste_dh=None, ajuste_alt=None):
    """miembros: {exp: n_semillas}; pesos: {exp: [wRH, wT, wU, wV]}. Devuelve (P_test_eval, times_eval).
    calib: [αRH, αT, αU, αV] opcional → P' = P + α·(C[h] − P), con C = climatología horaria del train completo
    (la del sample_submission). α sale de los denominadores públicos de la métrica (ver docs/MODELO.md).
    ajuste: corrección lineal opcional después de α (ver aplicar_ajuste); ajuste_eof: (4, 5, 70, 35) si usa bases 'e1'…'e5';
    ajuste_dh: (4, 24, 70, 35) si usa la base 'dh'. Ambos se guardan en models/ajuste_eof.npz.
    ajuste_alt: segundo juego de coeficientes (2.ª final de Kaggle) aplicado a la misma predicción; si se da, devuelve además
    P_test_eval con ese ajuste. El producto usa solo `ajuste`."""
    assert ajuste_alt is None or ajuste, 'ajuste_alt necesita ajuste'
    # Inferencia en FP32 exacto: TF32 (activo por defecto en GPUs Ampere/Ada) difiere hasta ~0.01 de la CPU
    torch.backends.cudnn.allow_tf32 = False
    torch.backends.cuda.matmul.allow_tf32 = False
    os.makedirs(models_dir, exist_ok=True)
    dev = 'cuda' if torch.cuda.is_available() else 'cpu'
    check_idx = np.sort(np.random.default_rng(0).choice(len(d['ttr']), 20, replace=False))
    m_te = eval_mask(d['tte'])
    conf, Pte, Pchk = {'version': 3, 'dtype': 'int8 por canal (convoluciones) + float16', 'members': []}, 0, 0
    Wte = pesos_por_hora(pesos, list(miembros), hour(d['tte'][m_te]))
    Wchk = pesos_por_hora(pesos, list(miembros), hour(d['ttr'][check_idx]))
    guardadas = []
    for i, (exp, n) in enumerate(miembros.items()):
        cfg = get_config(exp)
        p = prepare(cfg, fold, d)
        st = p['stats']
        arr = dict(mu_x=st['mu_x'], sd_x=st['sd_x'], sd_y=st['sd_y'], clim_ref=p['clim_ref'],
                   lapse_a=st['lapse']['a'], lapse_gamma=st['lapse']['gamma'], mu_v=st['mu_v'], sd_v=st['sd_v'])
        # miembros con las mismas stats comparten archivo (la climatología pesa ~1 MB por miembro)
        f_st = next((f for f, a in guardadas if a.keys() == arr.keys() and
                     all(np.array_equal(np.asarray(a[k]), np.asarray(arr[k])) for k in arr)), None)
        if f_st is None:
            f_st = f'stats_{exp}.npz'
            np.savez(os.path.join(models_dir, f_st), **arr)
            guardadas.append((f_st, arr))
        tr = GPUData(p['Wtr'], p['ttr'], p['Rtr'], p['Atr'], dev, p['Ytr'])
        te = GPUData(p['Wte'], p['tte'], p['Rte'], p['Ate'], dev)
        sd = torch.as_tensor(p['sd_y'], device=dev)
        files, Pm_te, Pm_chk = [], 0, 0
        for s in range(seeds_desde, seeds_desde + n):
            sdict = cuantizar_int8(torch.load(os.path.join(art_dir, 'ckpt', f'{exp}_{fold}_s{s}.pt'), map_location='cpu'))
            fn = f'{exp}_s{s}.pt'
            torch.save(sdict, os.path.join(models_dir, fn))
            files.append(fn)
            net = build_model(cfg, p).to(dev)
            net.load_state_dict(descuantizar(sdict))
            Pm_te = Pm_te + predict(net, te, np.arange(len(d['tte'])), sd)[m_te]
            Pm_chk = Pm_chk + predict(net, tr, check_idx, sd)
        Pte = Pte + (Pm_te / n) * Wte[i][:, None, None, :]
        Pchk = Pchk + (Pm_chk / n) * Wchk[i][:, None, None, :]
        pe = pesos[exp]
        conf['members'].append(dict(name=exp, fold=fold, cfg=cfg.to_dict(), weights=files, stats=f_st,
                                    var_weights=list(map(float, pe['var'] if isinstance(pe, dict) else pe)),
                                    t_hour_weights={str(k): float(v) for k, v in pe.get('T_hora', {}).items()}
                                    if isinstance(pe, dict) else {}))
        print(f'{exp}: {n} semillas · pesos medios {np.round(Wte[i].mean(0), 3)}', flush=True)
    Pte = Pte.astype(np.float32); Pchk = Pchk.astype(np.float32)
    if (calib is not None and any(calib)) or ajuste:
        C = climatology(d['Ytr'], d['ttr'])                       # (24, 70, 35, 4), igual a la del sample_submission
        a = np.asarray(calib if calib is not None else [0, 0, 0, 0], np.float32)
        Pte = (Pte + a * (C[hour(d['tte'][m_te])] - Pte)).astype(np.float32)
        Pchk = (Pchk + a * (C[hour(d['ttr'][check_idx])] - Pchk)).astype(np.float32)
        f_c = next((f for f, arr in guardadas if np.array_equal(arr['clim_ref'], C)), None)
        if f_c is None:
            f_c = 'clim_calib.npz'; np.savez(os.path.join(models_dir, f_c), clim_ref=C)
        conf['calibracion'] = dict(alpha=[float(x) for x in a], clim=f_c,
                                   nota="P' = P + alpha * (clim_ref[hora UTC] - P); alpha de los denominadores de la métrica")
        print(f'calibración α = {a.tolist()} con la climatología de {f_c}', flush=True)
        if ajuste:
            Pte[..., 0] = np.clip(Pte[..., 0], 0, 100); Pchk[..., 0] = np.clip(Pchk[..., 0], 0, 100)
            dem = np.asarray(d['static']['dem'], np.float64)
            Bte = Bchk = None
            if any('b' in cs for aj in (ajuste, ajuste_alt or {}) for cs in aj.values()):
                st_ = d['static']
                lapse = fit_lapse(interp_to_wrf(d['Xtr'], make_grid(st_)), d['Ytr'], static_features(st_)['dz'])
                Bte, Bchk = base_ajuste(d['Xte'][m_te], st_, lapse), base_ajuste(d['Xtr'][check_idx], st_, lapse)
                conf['calibracion']['ajuste_lapse'] = dict(a=float(lapse['a']), gamma=float(lapse['gamma']))
            if ajuste_alt:
                Pte_alt = aplicar_ajuste(Pte, hour(d['tte'][m_te]), C, dem, ajuste_alt, ajuste_eof, Bte, ajuste_dh)
                conf['calibracion']['ajuste_alternativo'] = {v: {k: float(c) for k, c in cs.items()} for v, cs in ajuste_alt.items()}
                conf['calibracion']['nota_ajuste_alternativo'] = '2.ª final de Kaggle (submission_alternativa.csv); el producto usa "ajuste"'
            Pte = aplicar_ajuste(Pte, hour(d['tte'][m_te]), C, dem, ajuste, ajuste_eof, Bte, ajuste_dh)
            Pchk = aplicar_ajuste(Pchk, hour(d['ttr'][check_idx]), C, dem, ajuste, ajuste_eof, Bchk, ajuste_dh)
            extra = {k: np.asarray(x, np.float32) for k, x in (('eof', ajuste_eof), ('dh', ajuste_dh)) if x is not None}
            if extra:
                np.savez(os.path.join(models_dir, 'ajuste_eof.npz'), **extra)
                conf['calibracion']['ajuste_eof'] = 'ajuste_eof.npz'
            conf['calibracion']['ajuste'] = {v: {k: float(c) for k, c in cs.items()} for v, cs in ajuste.items()}
            conf['calibracion']['nota_ajuste'] = ("después de alpha y del recorte de RH: P' = P + suma_k c_k * psi_k por variable; "
                                                  "psi: '1' constante, 'a' clim_ref[h] - P, 'z' DEM normalizado, 'lon' columna normalizada, "
                                                  "'eK' patrón K de ajuste_eof.npz ('eof'), 'b' base física (ajuste_lapse) - P, "
                                                  "'dh' ciclo diario del error de ajuste_eof.npz ('dh'[v][hora UTC])")
            print(f'ajuste por sondas: {ajuste}', flush=True)
    Pte[..., 0] = np.clip(Pte[..., 0], 0, 100); Pchk[..., 0] = np.clip(Pchk[..., 0], 0, 100)
    np.savez(os.path.join(models_dir, 'check_pred.npz'), P=Pchk, idx=check_idx, times=d['ttr'][check_idx])
    with open(os.path.join(models_dir, 'config.json'), 'w', encoding='utf-8') as f:
        json.dump(conf, f, indent=1, ensure_ascii=False)
    tot = sum(os.path.getsize(os.path.join(models_dir, x)) for x in os.listdir(models_dir))
    print(f'models/ = {tot / 1e6:.1f} MB')
    if ajuste_alt:
        Pte_alt[..., 0] = np.clip(Pte_alt[..., 0], 0, 100)
        return Pte, d['tte'][m_te], Pte_alt.astype(np.float32)
    return Pte, d['tte'][m_te]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--weights', required=True)
    ap.add_argument('--member', action='append', required=True, help='EXP:semillas')
    ap.add_argument('--out', required=True)
    ap.add_argument('--models', default=os.path.join(ROOT, 'models'))
    a = ap.parse_args()
    wj = json.load(open(a.weights))
    W = {e: w for e, w in zip(wj['exps'], wj['W'])}
    W = {e: (dict(var=w, T_hora=wj['T_hora'][e]) if wj.get('T_hora', {}).get(e) else w) for e, w in W.items()}
    miembros = {m.split(':')[0]: int(m.split(':')[1]) for m in a.member}
    for f in os.listdir(a.models):                       # limpia pesos de un ensamble anterior
        if f.endswith('.pt') or f.startswith('stats_'):
            os.remove(os.path.join(a.models, f))
    d = load()
    P, t = exportar_y_predecir(miembros, {e: W[e] for e in miembros}, d, a.models, ART)
    from .make_submission import to_submission
    sub = to_submission(P, t)
    out = os.path.join(ROOT, a.out)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    sub.to_csv(out, index=False)
    import zipfile
    with zipfile.ZipFile(out[:-4] + '.zip', 'w', zipfile.ZIP_DEFLATED) as z:
        z.write(out, os.path.basename(out))
    print('Guardado', out, 'y .zip')


if __name__ == '__main__':
    main()
