"""Descarga un episodio lluvioso pasado del GFS (Open-Meteo, archivo histórico) y la lluvia en las parcelas
de la demo, y lo guarda en app/demo/gfs_demo.npz para que la demo funcione sin internet.

    python scripts/fetch_demo.py 2026-02-01 2026-02-14
Elige automáticamente la ventana de 10 días con más blight units en las parcelas de la demo
(7 días de historia para acumular + 3 días de "pronóstico").
"""
import sys
from pathlib import Path

import numpy as np

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / 'app'))

import gfs_forecast  # noqa: E402
import modelo  # noqa: E402
from api.catalogos import CASERIOS, DEMO_AGRICULTORES  # noqa: E402
from api.pipeline import DEMO_NPZ, lluvia_open_meteo, pixel_de, static  # noqa: E402

desde, hasta = (sys.argv[1], sys.argv[2]) if len(sys.argv) > 2 else ('2026-02-01', '2026-02-14')
X, t = gfs_forecast.get_gfs_forecast(start_date=desde, end_date=hasta)
print('GFS', X.shape, t[0], t[-1])
st = static()
Y = modelo.predecir(X, t, st)
cas = {c[0]: c for c in CASERIOS}
from api.pipeline import serie_parcela  # noqa: E402
from api.risk import rancha_por_dia  # noqa: E402
import config_rancha as C  # noqa: E402
pp = [(pixel_de(cas[a[3]][3] + a[4], cas[a[3]][4] + a[5]), C.VARIEDADES[a[6]]) for a in DEMO_AGRICULTORES]
H = 10 * 24
scores = []
for k in range(0, len(t) - H + 1, 24):
    tot = 0
    for (i, j), clase in pp:
        dias = rancha_por_dia(serie_parcela(Y[k:k + H], t[k:k + H], i, j), clase)
        tot += sum(dd.bu for dd in dias[:7])
    scores.append(tot / len(pp))
best = int(np.argmax(scores)) * 24
print('BU medias (7 días) por ventana:', np.round(scores, 1))
X, t = X[best:best + H], t[best:best + H]
print('ventana elegida', t[0], t[-1], 'BU media en 7 días', round(max(scores), 1))
pix = sorted({pixel_de(cas[a[3]][3] + a[4], cas[a[3]][4] + a[5]) for a in DEMO_AGRICULTORES}
             | {pixel_de(c[3], c[4]) for c in CASERIOS})
puntos = [(float(st['wrf_lats'][i]), float(st['wrf_lons'][j])) for i, j in pix]
d0 = f'{t[0][:4]}-{t[0][4:6]}-{t[0][6:8]}'
d1 = f'{t[-1][:4]}-{t[-1][4:6]}-{t[-1][6:8]}'
ll = lluvia_open_meteo(puntos, t, d0, d1)
print('lluvia total media (mm):', ll.sum(1).mean().round(1))
DEMO_NPZ.parent.mkdir(parents=True, exist_ok=True)
np.savez_compressed(DEMO_NPZ, X=X, times=t, lluvia=ll, lluvia_pix=np.array(pix))
print('Guardado', DEMO_NPZ)
