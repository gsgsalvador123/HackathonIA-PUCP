"""Métrica oficial del leaderboard y score relativo a la climatología del periodo."""
import numpy as np

VARS = ['RH', 'T', 'U', 'V']
D = np.array([25.360, 2.0652, 2.6776, 2.0876])      # RMSE de la climatología en el test (oficial)
EVAL_H = [0, 3, 6, 9, 12, 15, 18, 21]


def hour(t):
    return np.array([int(k[-2:]) for k in t])


def eval_mask(t):
    return np.isin(hour(t), EVAL_H)


def rmse_per_var(P, Y):
    return np.sqrt(((P.astype(np.float64) - Y) ** 2).mean(axis=(0, 1, 2)))


def official_score(P, Y, t):
    """(a) Score con denominadores fijos, solo horas evaluadas."""
    m = eval_mask(t)
    rmse = rmse_per_var(P[m], Y[m])
    return float(1 - (rmse / D).mean()), {v: round(float(r), 4) for v, r in zip(VARS, rmse)}


def relative_score(P, Y, t, clim):
    """(b) Score relativo a la climatología horaria `clim` (24,70,35,4) del train del fold,
    sobre las horas evaluadas del periodo de validación."""
    m = eval_mask(t)
    rmse = rmse_per_var(P[m], Y[m])
    rmse_c = rmse_per_var(clim[hour(t[m])], Y[m])
    return float(1 - (rmse / rmse_c).mean())


def score_from_rmse(rmse):
    return 1 - (np.asarray(rmse) / D).mean()
