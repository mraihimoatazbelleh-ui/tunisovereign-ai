"""Detecteur z-score glissant. Python pur, sans Django.

Contributeurs du projet :
- Mraihi Moataz Belleh
- Zouaghi Nour El Houda
- Bouali Oussema
- Labidi Oumaima
"""
from statistics import mean, pstdev

from .constants import ZSCORE_MIN_POINTS, ZSCORE_THRESHOLD, ZSCORE_WINDOW


def rolling_zscores(values, window=ZSCORE_WINDOW, min_points=ZSCORE_MIN_POINTS):
    """Retourne un z-score par valeur, calcule sur les `window` valeurs
    PRECEDENTES (la valeur courante est exclue pour qu'un pic ne masque pas
    sa propre detection). None tant qu'il n'y a pas assez d'historique."""
    values = list(values)
    zs = []
    for i, x in enumerate(values):
        past = values[max(0, i - window):i]
        if len(past) < min_points:
            zs.append(None)
            continue
        mu = mean(past)
        sigma = pstdev(past)
        if sigma == 0:
            # serie parfaitement plate : tout ecart est infiniment anormal
            zs.append(0.0 if x == mu else float("inf"))
        else:
            zs.append((x - mu) / sigma)
    return zs


def detect_zscore_anomalies(values, window=ZSCORE_WINDOW,
                            threshold=ZSCORE_THRESHOLD,
                            min_points=ZSCORE_MIN_POINTS):
    """Retourne une liste de booleens (True = anomalie) alignee sur `values`."""
    return [z is not None and abs(z) > threshold
            for z in rolling_zscores(values, window, min_points)]