"""U-Net residual de doble rama (patrón DeepRU / doble entrada).

Rama gruesa: convoluciones sobre los 17×13 completos (+ hora) → grid_sample a 70×35.
Rama fina: rama gruesa + GFS interpolado + features estáticas + mapa estático aprendible
+ inputs dinámicos finos (clim, base) + hora → U-Net (72×40 → 36×20 → 18×10 → 9×5).
La salida es la corrección normalizada sobre la referencia (clim o base): conexión residual global.
"""
import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F


def gn(c):
    g = next(k for k in (8, 4, 2, 1) if c % k == 0)
    return nn.GroupNorm(g, c)


class ResBlock(nn.Module):
    def __init__(self, cin, cout, dropout=0.0):
        super().__init__()
        self.body = nn.Sequential(
            nn.Conv2d(cin, cout, 3, padding=1), gn(cout), nn.GELU(),
            nn.Dropout2d(dropout) if dropout > 0 else nn.Identity(),
            nn.Conv2d(cout, cout, 3, padding=1), gn(cout), nn.GELU())
        self.skip = nn.Conv2d(cin, cout, 1) if cin != cout else nn.Identity()

    def forward(self, x):
        return self.body(x) + self.skip(x)


class Up(nn.Module):
    def __init__(self, cin, cskip, cout, dropout=0.0):
        super().__init__()
        self.conv = nn.Conv2d(cin, cout, 3, padding=1)
        self.block = ResBlock(cout + cskip, cout, dropout)

    def forward(self, x, skip):
        x = F.interpolate(x, size=skip.shape[-2:], mode='bilinear', align_corners=False)
        return self.block(torch.cat([self.conv(x), skip], 1))


class UNet(nn.Module):
    PAD = (2, 3, 1, 1)          # (izq, der, arriba, abajo): 70×35 → 72×40

    def __init__(self, grid, static, n_lags=3, n_aux=0, n_vars=4, w=48, n_static_learn=16, dropout=0.0,
                 w_coarse=64):
        super().__init__()
        self.register_buffer('grid', torch.as_tensor(grid)[None])
        self.register_buffer('static', torch.as_tensor(static)[None])
        cin = n_vars * n_lags
        self.coarse = nn.Sequential(nn.Conv2d(cin + 2, w_coarse, 3, padding=1), nn.GELU(),
                                    ResBlock(w_coarse, w_coarse), ResBlock(w_coarse, w_coarse))
        self.static_learn = nn.Parameter(torch.zeros(1, n_static_learn, 70, 35))
        cfine = w_coarse + cin + static.shape[0] + n_static_learn + n_aux + 2
        ws = [w, 2 * w, 4 * w, int(16 * w / 3)]          # 48/96/192/256
        self.stem = ResBlock(cfine, ws[0], dropout)
        self.down = nn.ModuleList([nn.Conv2d(ws[i], ws[i], 3, stride=2, padding=1) for i in range(3)])
        self.enc = nn.ModuleList([ResBlock(ws[i], ws[i + 1], dropout) for i in range(3)])
        self.mid = ResBlock(ws[3], ws[3], dropout)
        self.up = nn.ModuleList([Up(ws[i + 1], ws[i], ws[i], dropout) for i in reversed(range(3))])
        self.head = nn.Conv2d(ws[0], 4, 1)
        nn.init.zeros_(self.head.weight); nn.init.zeros_(self.head.bias)   # arranca = referencia

    def forward(self, x, h, aux=None):
        B, L = x.shape[:2]
        x = x.permute(0, 1, 4, 2, 3).reshape(B, L * x.shape[-1], 17, 13)
        ang = 2 * np.pi * h.float() / 24
        hv = torch.stack([torch.sin(ang), torch.cos(ang)], 1)[..., None, None]
        g = self.grid.expand(B, -1, -1, -1)
        c = self.coarse(torch.cat([x, hv.expand(B, 2, 17, 13)], 1))
        parts = [F.grid_sample(c, g, align_corners=True), F.grid_sample(x, g, align_corners=True),
                 self.static.expand(B, -1, -1, -1), self.static_learn.expand(B, -1, -1, -1),
                 hv.expand(B, 2, 70, 35)]
        if aux is not None:
            parts.append(aux)
        f = F.pad(torch.cat(parts, 1), self.PAD, mode='replicate')
        skips = [self.stem(f)]
        for dn, enc in zip(self.down, self.enc):
            skips.append(enc(dn(skips[-1])))
        y = self.mid(skips[-1])
        for up, s in zip(self.up, reversed(skips[:-1])):
            y = up(y, s)
        y = self.head(y)[:, :, 1:71, 2:37]
        return y.permute(0, 2, 3, 1)
