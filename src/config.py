"""Config de experimentos y registro EXPS (una idea por experimento)."""
from dataclasses import asdict, dataclass, field, fields


@dataclass
class Config:
    exp: str = 'B2'
    # modelo
    model: str = 'starter'            # 'starter' | 'unet'
    width: int = 64
    n_static_learn: int = 8           # canales del mapa estático aprendible
    dropout: float = 0.0
    bloques: int = 12                 # DilNet: bloques residuales dilatados
    se: bool = False                  # DilNet: atención por canal (squeeze-excitation)
    mapas_hora: int = 0               # DilNet: k mapas aprendibles por hora del día (patrón diurno por píxel)
    peso_eval: float = 1.0            # sobremuestreo de las horas evaluadas (00, 03, …, 21 UTC)
    # inputs
    lags: tuple = (2, 1, 0)           # horas del GFS: t-2, t-1, t
    derived: bool = False             # + punto de rocío y velocidad del viento del GFS como entradas
    ctx_dia: int = 0                  # DilNet: >0 = canales del contexto diario (GFS 00…23 UTC codificado y atendido según la hora)
    init_frame: bool = False          # + GFS de las 00 UTC del día (condición inicial de la simulación WRF)
    static_feats: tuple = ('dem',)    # features estáticas en la grilla fina
    gfs_interp: bool = False          # GFS de la ventana interpolado a la grilla fina como input
    aux: tuple = ()                   # inputs dinámicos finos: 'clim', 'base'
    # objetivo y pérdida
    target: str = 'clim'              # residuo respecto de 'clim' (anomalía) o 'base' (física)
    clim_days: int = 0                # >0: climatología (ref y aux) solo con los últimos N días del train
    base_cc: bool = True              # base física: RH ajustada por Clausius-Clapeyron
    base_lapse_h: bool = False        # base física: gradiente térmico distinto para cada hora UTC (inversiones)
    sim_w: float = 0.0                # >0: mezcla del muestreo por recencia con el parecido de cada día al periodo a predecir (0..1)
    recency_tau: float = 0.0          # >0: muestreo de train con peso exp((t − t_max)/tau días)
    pseudo: str = ''                  # E9: artifacts/pseudo/<pseudo>.npz (P, times) con etiquetas del ensamble
    pseudo_w: float = 0.5             # peso de las muestras pseudo-etiquetadas en la pérdida
    loss: str = 'mse_norm'            # 'mse_norm' | 'mse_phys' | 'metric' | 'huber'
    loss_w: tuple = (1.0, 1.0, 1.0, 1.0)   # peso por variable en la pérdida (RH, T, U, V)
    # entrenamiento
    epochs: int = 25
    bs: int = 32
    lr: float = 2e-3
    wd: float = 1e-4
    sched: str = 'onecycle'           # 'onecycle' | 'cosine'
    warmup: float = 0.05              # fracción de pasos de warmup (cosine)
    ema: float = 0.0                  # decay EMA (0 = sin EMA)
    amp: bool = False
    stop_ep: int = 0                  # fold 'full': corta en esta época (la validada), con el mismo calendario de lr
    da_w: float = 0.0                 # adaptación de dominio adversarial (DANN) con las entradas SIN etiqueta del periodo a predecir
    patience: int = 0                 # early stopping (0 = no corta; igual guarda la mejor época)
    noise: float = 0.0                # ruido gaussiano en el GFS normalizado (train)

    def update(self, **kw):
        names = {f.name: f for f in fields(self)}
        for k, v in kw.items():
            if k not in names:
                raise KeyError(f'Config no tiene {k}')
            cur = getattr(self, k)
            if k == 'lags' and v == 'dia':                    # secuencia diaria completa
                setattr(self, k, 'dia'); continue
            if isinstance(v, str) and not isinstance(cur, str):
                v = _parse(v, cur)
            setattr(self, k, tuple(v) if isinstance(cur, tuple) and not isinstance(v, tuple) else v)
        return self

    def to_dict(self):
        return asdict(self)


def _parse(s, cur):
    if isinstance(cur, bool):
        return s.lower() in ('1', 'true', 'yes')
    if isinstance(cur, int):
        return int(s)
    if isinstance(cur, float):
        return float(s)
    if isinstance(cur, tuple):
        items = [x for x in s.split(',') if x != '']
        if cur and isinstance(cur[0], float):
            return tuple(float(x) for x in items)
        if cur and isinstance(cur[0], int):
            return tuple(int(x) for x in items)
        try:
            return tuple(int(x) for x in items)
        except ValueError:
            return tuple(items)
    return s


ALL_STATIC = ('dem', 'dz', 'slope', 'asp_sin', 'asp_cos', 'tpi3', 'tpi5', 'tpi15', 'lat', 'lon')   # dz == tpi9

EXPS = {
    # B2: starter reproducido (ancla para calibrar con ~0.40 del LB)
    'B2': dict(),
    # E1: inputs/features con la red del starter (acumulativo)
    'E1a': dict(static_feats=ALL_STATIC),                                      # relieve completo
    'E1b': dict(static_feats=ALL_STATIC, aux=('clim', 'base')),                # + clim[h] y base física
    'E1c': dict(static_feats=ALL_STATIC, aux=('clim', 'base'), gfs_interp=True),  # + GFS interpolado (12 canales)
    # E2: U-Net residual de doble rama con los inputs de E1 (la U-Net siempre usa GFS interpolado)
    'E2': dict(model='unet', width=48, n_static_learn=16, static_feats=ALL_STATIC, aux=('clim', 'base'),
               epochs=60, lr=1e-3, sched='cosine', warmup=0.05, ema=0.999, amp=True),
}
# Regularización de la U-Net (E2 sobreajusta: loss train 0.07, val cae después de la ép 39)
_E2 = EXPS['E2']
EXPS.update({
    'E2r0': dict(_E2, epochs=40),                                        # solo menos épocas
    'E2r1': dict(_E2, epochs=40, dropout=0.1, wd=0.05),                  # dropout + weight decay
    'E2r2': dict(_E2, epochs=40, dropout=0.1, wd=0.05, width=32),        # + más angosta
    'E2r3': dict(_E2, epochs=40, dropout=0.1, wd=0.05, noise=0.1),       # + ruido en el GFS
})


def get_config(exp, **overrides):
    if exp not in EXPS:
        raise KeyError(f'Experimento {exp} no registrado. Disponibles: {list(EXPS)}')
    return Config(exp=exp).update(**EXPS[exp]).update(**overrides)

# Estacionalidad (validación adversarial: AUC 0.99 train vs test; junio es lo más parecido)
_E1b = EXPS['E1b']
EXPS.update({
    'S1c30': dict(_E1b, clim_days=30),          # climatología de los últimos 30 días
    'S1c45': dict(_E1b, clim_days=45),
    'S1r20': dict(_E1b, recency_tau=20),        # muestreo con más peso a lo reciente
    'S1r45': dict(_E1b, recency_tau=45),
})

# U-Net con lo aceptado: E2r1 (dropout 0.1, wd 0.05, 40 ép) + recencia τ=45
_U1 = dict(EXPS['E2r1'], recency_tau=45)
EXPS.update({
    'U1': _U1,
    'U1w32': dict(_U1, width=32),
    'U1d2': dict(_U1, dropout=0.2, wd=0.1),
    'E3a': dict(_U1, loss='mse_phys'),          # MSE física ponderada por 1/D²
    'E3b': dict(_U1, loss='metric'),            # la métrica misma por batch
    'E4b': dict(_U1, target='base'),            # residuo vs. base física (en vez de clim)
})

# E5: contexto temporal sobre S1r45 (lag<0 = horas futuras del GFS, disponibles en test y en el pronóstico del producto)
_S = EXPS['S1r45']
EXPS.update({
    'E5a': dict(_S, lags=(4, 3, 2, 1, 0)),
    'E5b': dict(_S, lags=(2, 1, 0, -1)),
    'E5c': dict(_S, lags=(2, 1, 0, -1, -2)),
    'E5d': dict(_S, lags=(4, 3, 2, 1, 0, -1, -2, -3)),
    'E5e': dict(_S, lags=(6, 3, 2, 1, 0, -1, -2, -3, -6)),
})

# Capacidad del modelo rápido (S1r45)
EXPS.update({
    'S1w128': dict(EXPS['S1r45'], width=128),
    'S1e40': dict(EXPS['S1r45'], epochs=40),
})

# Pérdida ponderada hacia el viento (V y U son lo que más pesa en la métrica)
_E5b = EXPS['E5b']
EXPS.update({
    'V1': dict(_E5b, loss_w=(0.5, 0.5, 1.5, 1.5)),
    'V2': dict(_E5b, loss_w=(0.25, 0.25, 1.75, 1.75)),
    'V3': dict(_E5b, loss_w=(0.0, 0.0, 1.0, 1.0)),          # especialista en viento
})

# E9: pseudo-etiquetado (simulación en F1 con el val pseudo-etiquetado; en 'full' con el test)
EXPS.update({
    'P1': dict(EXPS['E5b'], pseudo='F1_ens', pseudo_w=0.5),
    'P2': dict(EXPS['E5b'], pseudo='F1_ens', pseudo_w=1.0),
})

# Ajustes finales (2 dic, tarde)
EXPS.update({
    'R30': dict(EXPS['E5b'], recency_tau=30),
    'R90': dict(EXPS['E5b'], recency_tau=90),
    'TB': dict(EXPS['E5b'], target='base'),
    'E2r60': dict(EXPS['E2r1'], epochs=60),
})
EXPS.update({
    'UB': dict(EXPS['E2r1'], target='base'),          # U-Net con residuo sobre la base física
    'UBd': dict(EXPS['U1d2'], target='base'),
    'SB': dict(EXPS['S1w128'], target='base'),        # starter ancho con base física
})
EXPS.update({'UBm': dict(EXPS['E3b'], target='base')})     # U-Net con pérdida = métrica + base física
EXPS.update({
    'TBm': dict(EXPS['TB'], loss='metric'),
    'SBm': dict(EXPS['SB'], loss='metric'),
})

# Base MOS (ridge por píxel) como referencia del residuo
EXPS.update({
    'TM': dict(EXPS['E5b'], target='mos'),       'TMc': dict(EXPS['E5b'], target='mosc'),
    'UM': dict(EXPS['UBm'], target='mos'),       'UMc': dict(EXPS['UBm'], target='mosc'),
})

EXPS.update({
    'TB2': dict(EXPS['TB'], base_cc=False),
    'TBh': dict(EXPS['TB'], base_lapse_h=True),
    'TBh2': dict(EXPS['TB'], base_lapse_h=True, base_cc=False),
})
EXPS.update({
    'UBv': dict(EXPS['UB'], loss_w=(0.6, 0.6, 1.4, 1.4)),    # U-Net base física, más peso al viento
    'UB64': dict(EXPS['UB'], width=64),
    'UBr': dict(EXPS['UB'], recency_tau=45),
})

# Condición inicial: GFS de las 00 UTC del mismo día (el WRF arranca cada día a las 00 UTC)
EXPS.update({
    'E5bi': dict(EXPS['E5b'], init_frame=True),
    'TBi': dict(EXPS['TB'], init_frame=True),
})
EXPS.update({
    'UB64e60': dict(EXPS['UB64'], epochs=60),
    'UB64m': dict(EXPS['UBm'], width=64),
    'UB64me60': dict(EXPS['UBm'], width=64, epochs=60),
})

EXPS.update({
    'TBd': dict(EXPS['TB'], derived=True),
    'E5bd': dict(EXPS['E5b'], derived=True),
})
EXPS.update({
    'TBnc': dict(EXPS['TB'], aux=('base',)),          # sin la climatología como entrada (más robusto al cambio de estación)
    'SBnc': dict(EXPS['SB'], aux=('base',)),
})
EXPS.update({
    'SBt0': dict(EXPS['SB'], recency_tau=0.0), 'SBt20': dict(EXPS['SB'], recency_tau=20),
    'SBt90': dict(EXPS['SB'], recency_tau=90),
})
EXPS.update({'TBns': dict(EXPS['TBnc'], n_static_learn=0)})   # sin mapa estático aprendible (¿memoriza la estación?)
# Red residual dilatada a resolución completa (diversidad de arquitectura para el ensamble)
EXPS.update({
    'DB': dict(EXPS['UBm'], model='dilnet', width=64),             # base física + pérdida = métrica
    'DBv': dict(EXPS['UBv'], model='dilnet', width=64),
})
EXPS.update({
    'TBs': dict(EXPS['TBnc'], aux=('base', 'sol')),          # + geometría solar por celda y hora
    'SBs': dict(EXPS['SBnc'], aux=('base', 'sol')),
})

EXPS.update({
    'DBd': dict(EXPS['DB'], bloques=20),          # DilNet más profunda
    'DBw': dict(EXPS['DB'], width=96),            # DilNet más ancha
    'DBmse': dict(EXPS['DB'], loss='mse_norm'),   # DilNet con MSE
})
EXPS.update({'DBnc': dict(EXPS['DB'], aux=('base',))})     # DilNet sin la climatología como entrada
EXPS.update({'DBf': dict(EXPS['DB'], lags=(2, 1, 0, -1))})   # DilNet con la hora siguiente del GFS (como E5b)

EXPS.update({'DBse': dict(EXPS['DB'], se=True)})

EXPS.update({
    'DBe2': dict(EXPS['DB'], peso_eval=2.0),      # horas evaluadas con el doble de probabilidad
    'DBh': dict(EXPS['DB'], mapas_hora=4),        # 4 mapas aprendibles por hora UTC
})
# Ajuste de hiperparámetros de DilNet (noche del 3 al 4 de dic)
_DB = EXPS['DB']
EXPS.update({
    'DBlr2': dict(_DB, lr=2e-3), 'DBlr5': dict(_DB, lr=5e-4), 'DBbs16': dict(_DB, bs=16),
    'DBd0': dict(_DB, dropout=0.0), 'DBd2': dict(_DB, dropout=0.2), 'DBwd1': dict(_DB, wd=0.1),
    'DBwd01': dict(_DB, wd=0.01), 'DBe60': dict(_DB, epochs=60), 'DBclim': dict(_DB, target='clim'),
})
EXPS.update({
    'DBb2': dict(EXPS['DB'], base_cc=False),
    'DBbh': dict(EXPS['DB'], base_lapse_h=True),
})
EXPS.update({'DBlong': dict(EXPS['DB'], lags=(6, 4, 2, 1, 0, -1, -2))})   # DilNet con más contexto temporal

EXPS.update({'DBdia': dict(EXPS['DB'], lags='dia', bs=16)})   # DilNet con la secuencia de las 24 h del día
EXPS.update({'DBdia20': dict(EXPS['DBdia'], epochs=20, dropout=0.2)})   # secuencia diaria, menos épocas y más dropout
EXPS.update({'DBctx': dict(EXPS['DB'], ctx_dia=32)})   # DilNet + contexto diario comprimido
EXPS.update({'DBsim5': dict(EXPS['DB'], sim_w=0.5), 'DBsim10': dict(EXPS['DB'], sim_w=1.0)})   # covariate shift: pesos por parecido
EXPS.update({'UBdia': dict(EXPS['UB64m'], lags='dia', bs=16)})   # U-Net ancha + secuencia diaria
# Época de corte para el reentrenamiento con el 100 %: media de las mejores épocas en F1 y G1 (mismo calendario de lr).
for _e, _k in {'DBdia': 18, 'UBdia': 24, 'DBnc': 33, 'DB': 34, 'UB64me60': 44}.items():
    EXPS[_e] = dict(EXPS[_e], stop_ep=_k)
EXPS.update({'SBdia': dict(EXPS['SBnc'], lags='dia')})   # red ligera de base física + secuencia diaria
EXPS['SBdia'] = dict(EXPS['SBdia'], stop_ep=17)   # mejores épocas F1/G1: 15-20
EXPS.update({'SBdiam': dict(EXPS['SBdia'], loss='metric')})   # SBdia con pérdida = métrica
EXPS.update({'TBdia': dict(EXPS['TBnc'], lags='dia'),     # starter de base física + secuencia diaria
             'E5bdia': dict(EXPS['E5b'], lags='dia')})    # starter de anomalía + secuencia diaria
EXPS.update({'DBdianc': dict(EXPS['DBdia'], aux=('base',))})   # DilNet con secuencia diaria y sin climatología como entrada
EXPS.update({'UB64mnc': dict(EXPS['UB64m'], aux=('base',))})   # U-Net ancha (pérdida = métrica) sin climatología como entrada
EXPS.update({'DBr90': dict(EXPS['DB'], recency_tau=90)})   # ¿recencia más larga en DilNet? (G1 tiene 15 días de separación, como el test)
EXPS.update({'SBdiaR25': dict(EXPS['SBdia'], recency_tau=25),     # ¿más peso a lo reciente? (el test se parece a fines de junio)
             'DBncR25': dict(EXPS['DBnc'], recency_tau=25),
             'UBdiaR25': dict(EXPS['UBdia'], recency_tau=25)})
# E9 v2: alumnos con pseudo-etiquetas del ensamble (simulación honesta en G1: profesor con pesos de G2+G3)
for _e in ('E5b', 'TBnc', 'SBnc', 'UB64me60', 'DBdia', 'DBnc', 'UBdia', 'SBdia'):
    EXPS[_e + 'pG1'] = dict(EXPS[_e], pseudo='G1_ens', pseudo_w=1.0)
# E9 en el test: solo livianas y DilNet como alumnas (en la simulación las U-Net alumnas empeoran el ensamble)
for _e in ('E5b', 'TBnc', 'SBnc', 'SBdia', 'DBnc', 'DBdia'):
    EXPS[_e + 'pT'] = dict(EXPS[_e], pseudo='test_ens', pseudo_w=1.0, stop_ep=0)   # alumnas: mejoran hasta la última época
# DANN: alineación adversarial de rasgos entre el train y el periodo a predecir (solo entradas, sin etiquetas)
for _a, _n in ((1e-3, '3'), (1e-2, '2'), (1e-1, '1')):
    EXPS['SBdiaDA' + _n] = dict(EXPS['SBdia'], da_w=_a)
# 7 dic: viento del GFS contra el relieve (componente que sube la ladera en t y t−1 + |viento|·TPI) como input fino
EXPS.update({'SBo': dict(EXPS['SBnc'], aux=('base', 'oro')), 'DBo': dict(EXPS['DBnc'], aux=('base', 'oro'))})
