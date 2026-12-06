"""Red residual dilatada a resolución completa (sin bajar de escala, a diferencia de la U-Net).

Mismas entradas que la U-Net: rama gruesa sobre el GFS → grid_sample a 3 km, más GFS interpolado,
relieve, mapa estático aprendible, hora y canales auxiliares (clim/base). El campo receptivo crece con
dilataciones 1-2-4-8 repetidas. Otro sesgo inductivo que la U-Net → diversidad para el ensamble.
"""
import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F


def _gn(c):
    return nn.GroupNorm(next(k for k in (8, 4, 2, 1) if c % k == 0), c)


class BloqueDil(nn.Module):
    def __init__(self, c, d, dropout=0.0, se=False):
        super().__init__()
        # squeeze-excitation: resumen global del dominio (régimen del día) que reescala los canales
        self.se = nn.Sequential(nn.AdaptiveAvgPool2d(1), nn.Conv2d(c, c // 4, 1), nn.GELU(),
                                nn.Conv2d(c // 4, c, 1), nn.Sigmoid()) if se else None
        self.f = nn.Sequential(nn.Conv2d(c, c, 3, padding=d, dilation=d, padding_mode='replicate'), _gn(c), nn.GELU(),
                               nn.Dropout2d(dropout) if dropout > 0 else nn.Identity(),
                               nn.Conv2d(c, c, 3, padding=1, padding_mode='replicate'), _gn(c))

    def forward(self, x):
        y = self.f(x)
        if self.se is not None:
            y = y * self.se(y)
        return F.gelu(x + y)


class ContextoDiario(nn.Module):
    """Codifica los 24 cuadros del GFS del día con pesos compartidos (+ posición horaria aprendible)
    y los resume con atención temporal cuya consulta es la hora objetivo (4 cabezas)."""
    def __init__(self, n_vars, c=32, cabezas=4):
        super().__init__()
        self.pos = nn.Parameter(torch.zeros(24, c, 1, 1))
        self.enc = nn.Sequential(nn.Conv2d(n_vars, c, 3, padding=1), nn.GELU(), nn.Conv2d(c, c, 3, padding=1))
        self.q = nn.Embedding(24, cabezas * 24)
        nn.init.zeros_(self.q.weight)        # arranca como promedio diario
        self.cabezas = cabezas

    def forward(self, xd, h):
        B, T, V = xd.shape[0], xd.shape[1], xd.shape[-1]
        f = self.enc(xd.permute(0, 1, 4, 2, 3).reshape(B * T, V, 17, 13)).reshape(B, T, -1, 17, 13) + self.pos
        a = self.q(h.long()).reshape(B, self.cabezas, T).softmax(-1)          # (B, cabezas, 24)
        f = f.reshape(B, T, self.cabezas, -1, 17, 13)
        return torch.einsum('bkt,btkchw->bkchw', a, f).reshape(B, -1, 17, 13)


class DilNet(nn.Module):
    def __init__(self, grid, static, n_lags=3, n_aux=0, n_vars=4, w=64, n_bloques=12, n_static_learn=16,
                 dropout=0.0, w_coarse=64, se=False, mapas_hora=0, ctx_dia=0):
        super().__init__()
        self.register_buffer('grid', torch.as_tensor(grid)[None])
        self.register_buffer('static', torch.as_tensor(static)[None])
        cin = n_vars * n_lags
        self.n_lags = n_lags
        self.ctx = ContextoDiario(n_vars, ctx_dia) if ctx_dia else None
        self.coarse = nn.Sequential(nn.Conv2d(cin + 2 + ctx_dia, w_coarse, 3, padding=1), nn.GELU(),
                                    nn.Conv2d(w_coarse, w_coarse, 3, padding=1), nn.GELU())
        self.static_learn = nn.Parameter(torch.zeros(1, n_static_learn, 70, 35))
        self.mapas_hora = nn.Parameter(torch.zeros(24, mapas_hora, 70, 35)) if mapas_hora else None
        cfine = w_coarse + cin + static.shape[0] + n_static_learn + n_aux + 2 + mapas_hora
        self.stem = nn.Sequential(nn.Conv2d(cfine, w, 3, padding=1), _gn(w), nn.GELU())
        dil = [1, 2, 4, 8]
        self.cuerpo = nn.Sequential(*[BloqueDil(w, dil[k % 4], dropout, se) for k in range(n_bloques)])
        self.head = nn.Conv2d(w, 4, 1)
        nn.init.zeros_(self.head.weight); nn.init.zeros_(self.head.bias)

    def forward(self, x, h, aux=None):
        B = x.shape[0]
        xd = x[:, self.n_lags:] if self.ctx is not None else None
        x = x[:, :self.n_lags]
        x = x.permute(0, 1, 4, 2, 3).reshape(B, self.n_lags * x.shape[-1], 17, 13)
        ang = 2 * np.pi * h.float() / 24
        hv = torch.stack([torch.sin(ang), torch.cos(ang)], 1)[..., None, None]
        g = self.grid.expand(B, -1, -1, -1)
        cin = [x, hv.expand(B, 2, 17, 13)] + ([self.ctx(xd, h)] if xd is not None else [])
        c = self.coarse(torch.cat(cin, 1))
        parts = [F.grid_sample(c, g, align_corners=True), F.grid_sample(x, g, align_corners=True),
                 self.static.expand(B, -1, -1, -1), self.static_learn.expand(B, -1, -1, -1), hv.expand(B, 2, 70, 35)]
        if self.mapas_hora is not None:
            parts.append(self.mapas_hora[h.long()])
        if aux is not None:
            parts.append(aux)
        y = self.head(self.cuerpo(self.stem(torch.cat(parts, 1))))
        return y.permute(0, 2, 3, 1)
