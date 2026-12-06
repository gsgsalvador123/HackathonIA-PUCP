"""Prueba de consistencia: app/modelo.py debe reproducir las predicciones del entrenamiento
(models/check_pred.npz) con diferencia máxima < 1e-3. Garantiza que el producto usa el modelo de Kaggle.

    python app/test_consistencia.py
"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from modelo import MODELS, RAIZ, Modelo  # noqa: E402


def test_consistencia():
    ck = np.load(MODELS / 'check_pred.npz')
    tr = np.load(RAIZ / 'data' / 'train.npz')
    X, t = tr['X'].astype(np.float32), tr['times'].astype(str)
    m = Modelo(static=dict(np.load(RAIZ / 'data' / 'static.npz')), dev='cpu')
    idx = ck['idx']
    lo, hi = max(0, idx.min() - 12), idx.max() + 13           # contexto temporal alrededor
    # días completos: los miembros con secuencia diaria usan las 24 h del día de cada muestra
    dias = {t[i][:8] for i in idx}
    sel = [i for i in range(len(t)) if t[i][:8] in dias or any(abs(i - j) <= 12 for j in idx)]
    P = m.predecir(X[sel], t[sel])
    pos = {i: k for k, i in enumerate(sel)}
    P = P[[pos[i] for i in idx]]
    diff = np.abs(P - ck['P']).max()
    print(f'diferencia máxima app vs. entrenamiento: {diff:.2e}')
    assert diff < 1e-3, diff


if __name__ == '__main__':
    test_consistencia()
    print('OK')
