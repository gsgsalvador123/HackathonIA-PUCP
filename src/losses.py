"""Pérdidas. `out` y `y` son residuos normalizados (B, 70, 35, 4); `sd` (4,) los pasa a unidades físicas."""
import torch
import torch.nn.functional as F

D = torch.tensor([25.360, 2.0652, 2.6776, 2.0876])


def make_loss(name, sd, var_w=(1.0, 1.0, 1.0, 1.0)):
    d = D.to(sd.device)
    w = (sd / d) ** 2                      # pondera cada variable como en la métrica
    vw = torch.tensor(var_w, dtype=torch.float32, device=sd.device)
    vw = vw / vw.mean()

    def mse_norm(out, y):                  # (c) starter: MSE sobre lo normalizado por desviación
        if bool((vw != 1).any()):
            return (((out - y) ** 2).mean((0, 1, 2)) * vw).mean()
        return F.mse_loss(out, y)

    def mse_phys(out, y):                  # (a) MSE física ponderada por 1/D²
        return (((out - y) ** 2).mean((0, 1, 2)) * w).mean()

    def metric(out, y):                    # (b) la métrica misma por batch
        return (torch.sqrt(((out - y) ** 2).mean((0, 1, 2)) + 1e-8) * sd / d).mean()

    def huber(out, y):                     # (d)
        return F.smooth_l1_loss(out, y, beta=1.0)

    return {'mse_norm': mse_norm, 'mse_phys': mse_phys, 'metric': metric, 'huber': huber}[name]
