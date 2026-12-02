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
    # inputs
    lags: tuple = (2, 1, 0)           # horas del GFS: t-2, t-1, t
    static_feats: tuple = ('dem',)    # features estáticas en la grilla fina
    gfs_interp: bool = False          # GFS de la ventana interpolado a la grilla fina como input
    aux: tuple = ()                   # inputs dinámicos finos: 'clim', 'base'
    # objetivo y pérdida
    target: str = 'clim'              # residuo respecto de 'clim' (anomalía) o 'base' (física)
    loss: str = 'mse_norm'            # 'mse_norm' | 'mse_phys' | 'metric' | 'huber'
    # entrenamiento
    epochs: int = 25
    bs: int = 32
    lr: float = 2e-3
    wd: float = 1e-4
    sched: str = 'onecycle'           # 'onecycle' | 'cosine'
    warmup: float = 0.05              # fracción de pasos de warmup (cosine)
    ema: float = 0.0                  # decay EMA (0 = sin EMA)
    amp: bool = False
    patience: int = 0                 # early stopping (0 = no corta; igual guarda la mejor época)
    noise: float = 0.0                # ruido gaussiano en el GFS normalizado (train)

    def update(self, **kw):
        names = {f.name: f for f in fields(self)}
        for k, v in kw.items():
            if k not in names:
                raise KeyError(f'Config no tiene {k}')
            cur = getattr(self, k)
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
        if cur and isinstance(cur[0], int):
            return tuple(int(x) for x in items)
        try:
            return tuple(int(x) for x in items)
        except ValueError:
            return tuple(items)
    return s


ALL_STATIC = ('dem', 'dz', 'slope', 'asp_sin', 'asp_cos', 'tpi3', 'tpi5', 'tpi9', 'tpi15', 'lat', 'lon')

EXPS = {
    # B2: starter reproducido (ancla para calibrar con ~0.40 del LB)
    'B2': dict(),
}


def get_config(exp, **overrides):
    if exp not in EXPS:
        raise KeyError(f'Experimento {exp} no registrado. Disponibles: {list(EXPS)}')
    return Config(exp=exp).update(**EXPS[exp]).update(**overrides)
