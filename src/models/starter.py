"""Red del starter notebook (ancla). Con la config por defecto es idéntica al starter;
admite canales finos extra (features estáticas, GFS interpolado, clim/base) para E1."""
import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F


class StarterNet(nn.Module):
    def __init__(self, grid, static, n_lags=3, n_aux=0, n_vars=4, gfs_interp=False, w=64, n_static_learn=8):
        super().__init__()
        self.register_buffer('grid', torch.as_tensor(grid)[None])          # (1, 70, 35, 2)
        self.register_buffer('static', torch.as_tensor(static)[None])      # (1, Cs, 70, 35)
        self.gfs_interp = gfs_interp
        cin = n_vars * n_lags
        self.enc = nn.Sequential(nn.Conv2d(cin + 2, w, 3, padding=1), nn.GELU(),
                                 nn.Conv2d(w, w, 3, padding=1), nn.GELU())
        self.static_learn = nn.Parameter(torch.zeros(1, n_static_learn, 70, 35))
        cfine = w + static.shape[0] + n_static_learn + n_aux + (cin if gfs_interp else 0)
        self.dec = nn.Sequential(nn.Conv2d(cfine, w, 3, padding=1), nn.GELU(),
                                 nn.Conv2d(w, w, 3, padding=1), nn.GELU(),
                                 nn.Conv2d(w, 4, 1))

    def forward(self, x, h, aux=None):
        """x: (B, L, 17, 13, 4) normalizado · h: (B,) hora UTC · aux: (B, Ca, 70, 35) o None.
        Devuelve (B, 70, 35, 4): residuo normalizado."""
        B, L = x.shape[:2]
        x = x.permute(0, 1, 4, 2, 3).reshape(B, L * x.shape[-1], 17, 13)
        ang = 2 * np.pi * h.float() / 24
        hh = torch.stack([torch.sin(ang), torch.cos(ang)], 1)[..., None, None].expand(B, 2, 17, 13)
        g = self.grid.expand(B, -1, -1, -1)
        f = F.grid_sample(self.enc(torch.cat([x, hh], 1)), g, align_corners=True)
        parts = [f, self.static.expand(B, -1, -1, -1), self.static_learn.expand(B, -1, -1, -1)]
        if self.gfs_interp:
            parts.append(F.grid_sample(x, g, align_corners=True))
        if aux is not None:
            parts.append(aux)
        return self.dec(torch.cat(parts, 1)).permute(0, 2, 3, 1)
