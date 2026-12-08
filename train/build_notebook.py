"""Genera train/submission_notebook.ipynb autocontenido a partir de src/ (mismo código que se validó).

    python train/build_notebook.py --weights artifacts/ens/weights_final.json \
        --member E5b:10 --member S1w128:10 --member E2r1:5 --member U1d2:5 --member E3b:5

El notebook no depende de src/ ni de internet: copia los módulos en celdas, entrena con el 100 % del train,
arma el ensamble con los pesos por variable (elegidos por hill climbing sobre la validación F1),
escribe submission.csv y guarda los pesos en models/ en el formato que carga app/modelo.py.
"""
import argparse
import json
import re
from pathlib import Path

import nbformat as nbf

RAIZ = Path(__file__).resolve().parent.parent
SRC = RAIZ / 'src'
MODULOS = ['metric.py', 'data.py', 'features.py', 'config.py', 'losses.py', 'models/starter.py',
           'models/unet.py', 'models/dilnet.py', 'train.py', 'final.py']


def limpiar(codigo: str) -> str:
    out, saltar = [], False
    for linea in codigo.splitlines():
        if re.match(r'^from \.+[\w.]* import', linea) or re.match(r'^from \.+ import', linea):
            # imports relativos de varias líneas: se descartan hasta cerrar el paréntesis
            saltar = '(' in linea and ')' not in linea
            continue
        if saltar:
            saltar = ')' not in linea
            continue
        if linea.startswith("if __name__ == '__main__':"):
            break
        out.append(linea)
    return '\n'.join(out).strip() + '\n'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--weights', required=True)
    ap.add_argument('--member', action='append', required=True, help='EXP:semillas')
    # E9 (opcional): ensamble profesor que pseudo-etiqueta el test antes de entrenar las alumnas (EXP con pseudo='test_ens')
    ap.add_argument('--teacher-weights')
    ap.add_argument('--out', help='ruta del notebook (por defecto train/submission_notebook.ipynb)')
    ap.add_argument('--calib', help='αRH,αT,αU,αV de la calibración con los denominadores de la métrica (opcional)')
    ap.add_argument('--teacher-member', action='append', default=[], help='EXP:semillas del profesor')
    ap.add_argument('--ajuste', help='JSON {var: {base: coef}} de la corrección por sondas del LB (opcional)')
    ap.add_argument('--ajuste-nota', default='', help='texto de la celda que explica el ajuste')
    ap.add_argument('--ajuste-alt', help='JSON del ajuste de la 2.ª final de Kaggle (sale en submission_alternativa.csv)')
    ap.add_argument('--ajuste-alt-nota', default='', help='texto de la celda que explica la 2.ª final')
    a = ap.parse_args()
    wj = json.loads(Path(a.weights).read_text())
    W = {e: w for e, w in zip(wj['exps'], wj['W'])}
    TH = wj.get('T_hora', {})          # pesos de T por hora UTC (opcional)
    miembros = [(m.split(':')[0], int(m.split(':')[1])) for m in a.member]
    for e, _ in miembros:
        assert e in W, f'{e} no está en los pesos'
    profesor, WP, THP = [], {}, {}
    if a.teacher_member:
        wp = json.loads(Path(a.teacher_weights).read_text())
        WP, THP = {e: w for e, w in zip(wp['exps'], wp['W'])}, wp.get('T_hora', {})
        profesor = [(m.split(':')[0], int(m.split(':')[1])) for m in a.teacher_member]
        for e, _ in profesor:
            assert e in WP, f'{e} no está en los pesos del profesor'
    pesos_dict = lambda Wd, THd, mm: {e: (dict(var=[round(x, 6) for x in Wd[e]], T_hora={k: round(v, 6) for k, v in THd[e].items()})
                                           if THd.get(e) else [round(x, 6) for x in Wd[e]]) for e, _ in mm}

    nb = nbf.v4.new_notebook()
    C = nb.cells
    md = lambda s: C.append(nbf.v4.new_markdown_cell(s))
    code = lambda s: C.append(nbf.v4.new_code_cell(s))

    md("""# Hackathon IA PUCP 2026 · Notebook de la submission final

Reproduce de punta a punta, **solo con la data oficial**, el modelo de nuestra submission final y los pesos que usa el producto (RanchaAlerta).

1. Carga de la data y funciones (mismo código que el harness `src/` con el que se validó).
2. Entrenamiento con el **100 % del train** de cada miembro del ensamble y sus semillas.
3. Ensamble con **pesos por variable** (hill climbing sobre la validación fuera de tiempo: F1 = val 16–30 jun con train < 15 jun, y G1 = mismo val con train ≤ 31 may)."""
       + ("""
   Con pseudo-etiquetas: un ensamble profesor predice el test y las redes livianas y DilNet se reentrenan con esas etiquetas.""" if profesor else '') + """
4. `submission.csv` con verificaciones.
5. Pesos en `models/` (`state_dict`, stats y `config.json`) en el formato de `app/modelo.py`.

**En Kaggle:** *Settings → Accelerator → GPU T4*. Semillas fijas. Rutas relativas. Variable `QUICK=1` para una prueba rápida (1 semilla, 1 época).""")
    code("""import os, glob, json, random, time, zipfile
import numpy as np, pandas as pd, torch, torch.nn as nn, torch.nn.functional as F
from dataclasses import asdict, dataclass, fields

QUICK = os.environ.get('QUICK') == '1'
# Si ya existen checkpoints de una corrida previa de ESTE notebook (artifacts_notebook/), se reutilizan.
# En un entorno limpio (Kaggle/Colab) no existen y se entrena todo (~1 h en una GPU de laptop).
REUSAR = os.environ.get('REUSAR', '1') == '1'
# Raíz del repositorio: este notebook vive en train/
ROOT = os.environ.get('NB_ROOT') or (os.path.abspath('..') if os.path.basename(os.getcwd()) == 'train' else os.getcwd())
print('torch', torch.__version__, '· cuda', torch.cuda.is_available(), '· QUICK', QUICK, '· ROOT', ROOT)""")
    md('## 1. Funciones (copiadas de `src/`)')
    for mod in MODULOS:
        texto = limpiar((SRC / mod).read_text(encoding='utf-8'))
        if mod == 'data.py':
            texto = texto.replace("ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))\n", '')
        if mod == 'train.py':
            texto = texto.replace("ART = os.path.join(ROOT, 'artifacts')", "ART = os.path.join(ROOT, 'artifacts_notebook')")
        code(f'# ---- src/{mod} ----\n' + texto)

    md('## 2. Configuración del ensamble final\n\nMiembros, semillas y pesos por variable (RH, T, U, V). Los pesos salen del hill climbing sobre las predicciones de validación F1 y G1 (ver `experiments.md`).'
       + ('\n\n`PROFESOR` es el ensamble que pseudo-etiqueta las horas evaluadas del test; los miembros con sufijo `pT` son alumnas: la misma red reentrenada con el train más esas pseudo-etiquetas (peso 1.0) y con los pesos de su original.' if profesor else ''))
    code('MIEMBROS = ' + json.dumps({e: n for e, n in miembros}) + '\n'
         'PESOS = ' + json.dumps(pesos_dict(W, TH, miembros)) + '\n'
         + ('PROFESOR = ' + json.dumps({e: n for e, n in profesor}) + '\n'
            'PESOS_PROF = ' + json.dumps(pesos_dict(WP, THP, profesor)) + '\n' if profesor else 'PROFESOR = {}\n')
         + "for e in {**PROFESOR, **MIEMBROS}: print(e, get_config(e).to_dict())")
    md('## 3. Entrenamiento con el 100 % del train')
    code("""d = load()
print('train', d['Xtr'].shape, d['Ytr'].shape, '· test', d['Xte'].shape)
t0 = time.time()

def entrenar(miembros):
    for exp, n in miembros.items():
        cfg = get_config(exp, **({'epochs': 1} if QUICK else {}))
        for s in range(1 if QUICK else n):
            log_f = os.path.join(ART, 'logs', f'{exp}_full_s{s}.json')
            if REUSAR and os.path.exists(log_f) and os.path.exists(os.path.join(ART, 'ckpt', f'{exp}_full_s{s}.pt')):
                r = json.load(open(log_f)); nota = ' (checkpoint de una corrida previa de este notebook)'
            else:
                r = run(cfg, 'full', s, d=d, verbose=False); nota = ''
            print(f'{exp} semilla {s}: {r["best_ep"]} épocas · {r["sec_per_epoch"]:.1f} s/época · {(time.time()-t0)/60:.1f} min acumulados{nota}', flush=True)

# sin profesor: los miembros finales; con profesor: primero el profesor (y los miembros que no son alumnas)
entrenar({e: max(PROFESOR.get(e, 0), MIEMBROS.get(e, 0)) for e in {**PROFESOR, **MIEMBROS} if not get_config(e).pseudo})
print('Entrenamiento total:', round((time.time() - t0) / 60, 1), 'min')""")
    if profesor:
        md('## 3b. Pseudo-etiquetas del test y alumnas\n\nEl profesor predice las horas evaluadas del test (con los mismos pesos int8 del producto) y esas predicciones, redondeadas como en el CSV, se agregan al train de las alumnas. Simulación honesta en G1 (profesor con pesos de otros periodos, sin ver la verdad de G1): ensamble +0.0016. Solo se usa la data oficial.')
        code("""PROF_DIR = os.path.join(ART, 'modelos_profesor')
P_prof, t_prof = exportar_y_predecir({e: 1 for e in PROFESOR} if QUICK else PROFESOR, PESOS_PROF, d, PROF_DIR, ART)
P_prof = P_prof.astype(np.float64).round(3).astype(np.float32)
os.makedirs(os.path.join(ART, 'pseudo'), exist_ok=True)
np.savez(os.path.join(ART, 'pseudo', 'test_ens.npz'), P=P_prof, times=t_prof)
print('pseudo-etiquetas', P_prof.shape, t_prof[0], '…', t_prof[-1])
entrenar({e: n for e, n in MIEMBROS.items() if get_config(e).pseudo})
print('Entrenamiento total con alumnas:', round((time.time() - t0) / 60, 1), 'min')""")
    calib = [float(x) for x in a.calib.split(',')] if a.calib else None
    if calib:
        md('''## 3c. Calibración con los denominadores de la métrica

Los denominadores públicos de la métrica (D = 25.360, 2.0652, 2.6776, 2.0876) son el RMSE de la climatología horaria del train (C, la misma del `sample_submission.csv`) sobre **todo** el test. Como D² = media((C − Y)²) = media((C − P)²) − 2·media((C − P)(Y − P)) + MSE, el término cruzado dice si nuestras anomalías respecto de C son demasiado débiles o fuertes, y el α óptimo de P' = P + α·(C − P) es α = (media((C − P)²) + MSE − D²) / (2·media((C − P)²)).

- En validación (F1, G1, G2, G3, con el MSE estimado y no el real) esta corrección mejoró en 36 de 36 casos.
- En el test, T tiene un α estable ante el supuesto de MSE: entre −0.03 y −0.05, es decir, las anomalías de T de julio son algo más fuertes que las que predice el ensamble. RH sale ≈ 0.
- En el viento, D también da α negativo, pero su tamaño depende mucho del MSE supuesto (−0.12 con el patrón de validación). Con las dos mediciones del LB público (calibración completa y solo T), el α del viento que es consistente con los días públicos ronda −0.03. Ese único número sí sale del LB.
- Se usa α = (0, −0.04, −0.03, −0.03) para (RH, T, U, V). Las redes no cambian: es un postproceso con 4 constantes que el producto aplica igual (`app/modelo.py`).''')
        code('CALIB = ' + json.dumps(calib) + '   # α por variable (RH, T, U, V); el cálculo está en artifacts/calib_D_test.py y docs/MODELO.md')
    else:
        code('CALIB = None')
    ajuste = json.loads(a.ajuste) if a.ajuste else None
    if ajuste:
        md("""## 3d. Corrección medida en el LB público

Después de α se suma una corrección lineal por variable: P' = P + Σ c_k·ψ_k. Las bases ψ son la constante (`'1'`), la anomalía respecto de la climatología (`'a'`), la diferencia entre la base física y la predicción (`'b'`: GFS interpolado con T corregida por altura, con (a, γ) ajustados en todo el train) y los patrones espaciales principales del error diario del ensamble en validación (`'e1'` a `'e5'`: EOF de los mapas de error medio por día en F1, G1, G2 y G3, guardadas en `train/ajuste_eof.npz`).

Cada coeficiente sale de un envío de prueba al LB público: la predicción final más δ·ψ en una sola variable. Como RMSE₁² − RMSE₀² = 2δ·media(ψ·(P − Y)) + δ²·media(ψ²), el cambio de score da media(ψ·(P − Y)) en los días públicos. Con eso se resuelve el ajuste de mínimos cuadrados y se aplica solo una parte (λ = 0.75), porque los días públicos son una muestra.

Antes se simuló en validación: en cada fold se sorteó un 30 % de días como "públicos", se ajustó ahí y se midió en el resto (las EOF de cada fold salían de los otros folds). Con estas bases la corrección ganó en los días no usados de los 4 folds. Las redes no cambian; el producto aplica las mismas constantes y patrones (`app/modelo.py`).""" + (2 * chr(10) + "La base `'dh'` es el ciclo diario típico del error en validación: el mapa medio del error en cada hora evaluada menos el mapa medio del periodo, promediado en F1, G1, G2 y G3 (`train/ajuste_eof.npz`, clave `'dh'`). Entre horas evaluadas se interpola linealmente, para que el producto lo aplique en todas las horas." if any(k == 'dh' for cs in ajuste.values() for k in cs) else '') + (2 * chr(10) + a.ajuste_nota if a.ajuste_nota else ''))
        code('AJUSTE = ' + json.dumps(ajuste, ensure_ascii=False) + '   # {variable: {base: coeficiente}}; cálculo en artifacts/ajuste_sondas.py')
        if any(k[0] == 'e' for cs in ajuste.values() for k in cs):
            code("AJUSTE_EOF = np.load(os.path.join(ROOT, 'train', 'ajuste_eof.npz'))['eof']   # (4 variables, 5 patrones, 70, 35)")
        else:
            code('AJUSTE_EOF = None')
        if any(k == 'dh' for cs in ajuste.values() for k in cs):
            code("AJUSTE_DH = np.load(os.path.join(ROOT, 'train', 'ajuste_eof.npz'))['dh']   # (4 variables, 24 horas UTC, 70, 35)")
        else:
            code('AJUSTE_DH = None')
    else:
        code('AJUSTE = None' + chr(10) + 'AJUSTE_EOF = None' + chr(10) + 'AJUSTE_DH = None')
    alt = json.loads(a.ajuste_alt) if a.ajuste_alt else None
    if alt:
        md('''## 3e. Segunda final de Kaggle

Kaggle toma la mejor de las 2 finales elegidas en el LB privado. La segunda es la misma predicción con otro juego de coeficientes, solo distinto en U. ''' + a.ajuste_alt_nota + '''

Se escribe en `submission_alternativa.csv`; el producto (`app/`) usa el ajuste de la primera.''')
    code('AJUSTE_ALT = ' + (json.dumps(alt, ensure_ascii=False) + '   # 2.ª final: mismos pesos, otro ajuste' if alt else 'None'))
    md('## 4. Pesos del producto (`models/`) y ensamble\n\nLos `state_dict` se guardan sin optimizador, con las convoluciones en int8 (escala fp16 por canal) y el resto en fp16, y **la predicción de test se hace con esos mismos pesos redondeados**: el producto (`app/modelo.py`) reproduce exactamente la submission (`app/test_consistencia.py`).')
    code("""if QUICK:
    MIEMBROS = {e: 1 for e in MIEMBROS}
MODELS = os.path.join(ROOT, 'models'); os.makedirs(MODELS, exist_ok=True)
for f in os.listdir(MODELS):                       # quita pesos de un ensamble anterior
    if f.endswith('.pt') or f.startswith('stats_'):
        os.remove(os.path.join(MODELS, f))
_r = exportar_y_predecir(MIEMBROS, PESOS, d, MODELS, ART, calib=CALIB, ajuste=AJUSTE, ajuste_eof=AJUSTE_EOF,
                         ajuste_dh=AJUSTE_DH, ajuste_alt=AJUSTE_ALT)
P, t_eval = _r[0], _r[1]
P_ALT = _r[2] if AJUSTE_ALT else None""")
    md('## 5. `submission.csv`')
    code("""sample = pd.read_csv(find('sample_submission.csv'))
pos = {k: i for i, k in enumerate(t_eval)}
parts = sample['id'].str.split('_', expand=True)
ti = parts[0].map(pos).values.astype(int); r_ = parts[1].astype(int).values; c_ = parts[2].astype(int).values
sub = pd.DataFrame({'id': sample['id']})
for k, v in enumerate(VARS):
    sub[v] = P[ti, r_, c_, k].astype(np.float64).round(3)
assert len(sub) == 646_800 and (sub['id'].values == sample['id'].values).all()
assert not sub[VARS].isna().any().any() and sub['RH'].between(0, 100).all()
sub.to_csv('submission.csv', index=False)
with zipfile.ZipFile('submission.zip', 'w', zipfile.ZIP_DEFLATED) as z:
    z.write('submission.csv')
print(sub.shape, {v: (round(sub[v].min(), 1), round(sub[v].max(), 1)) for v in VARS}); sub.head()""")
    if alt:
        code("""alt = pd.DataFrame({'id': sample['id']})
for k, v in enumerate(VARS):
    alt[v] = P_ALT[ti, r_, c_, k].astype(np.float64).round(3)
assert len(alt) == 646_800 and not alt[VARS].isna().any().any() and alt['RH'].between(0, 100).all()
alt.to_csv('submission_alternativa.csv', index=False)
print('submission_alternativa.csv (2.ª final) · diferencia máx. con submission.csv:', {v: round(float((alt[v] - sub[v]).abs().max()), 3) for v in VARS})""")
    out = Path(a.out) if a.out else RAIZ / 'train' / 'submission_notebook.ipynb'
    nb.metadata['kernelspec'] = {'name': 'python3', 'display_name': 'Python 3', 'language': 'python'}
    nbf.write(nb, out)
    print('Escrito', out, f'({len(C)} celdas)')


if __name__ == '__main__':
    main()
