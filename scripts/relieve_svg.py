"""Genera app/web/public/relieve.svg: curvas de nivel reales del DEM del dominio (Cordillera Blanca),
norte arriba. Es la identidad visual del panel (login y estados vacíos).

    python scripts/relieve_svg.py
"""
from pathlib import Path

import matplotlib
import numpy as np
from scipy.ndimage import gaussian_filter, zoom

matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402

RAIZ = Path(__file__).resolve().parent.parent
st = np.load(RAIZ / 'data' / 'static.npz')
dem = gaussian_filter(zoom(st['dem'].astype(float), 6, order=3), 2.0)
H, W = dem.shape                                       # fila 0 = sur
cs = plt.contour(np.arange(W), np.arange(H), dem, levels=np.arange(250, 6000, 125))
paths = []
for nivel, segs in zip(cs.levels, cs.allsegs):
    maestra = int(nivel) % 1000 == 0
    for seg in segs:
        if len(seg) < 6:
            continue
        pts = ' '.join(f'{x:.0f},{H - y:.0f}' for x, y in seg[::3])   # invierte: norte arriba
        clase = 'm' if maestra else ('i' if int(nivel) % 500 == 0 else 'c')
        paths.append(f'<polyline class="{clase}" points="{pts}"/>')
plt.close('all')
svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" preserveAspectRatio="xMidYMid slice">'
       '<style>polyline{fill:none;stroke:#97683F;stroke-linejoin:round;vector-effect:non-scaling-stroke}'
       '.c{stroke-width:.6;opacity:.45}.i{stroke-width:.9;opacity:.6}.m{stroke-width:1.5;opacity:.85}</style>'
       + ''.join(paths) + '</svg>')
out = RAIZ / 'app' / 'web' / 'public' / 'relieve.svg'
out.write_text(svg, encoding='utf-8')
print(out, f'{len(paths)} curvas', f'{out.stat().st_size / 1024:.0f} KB')
