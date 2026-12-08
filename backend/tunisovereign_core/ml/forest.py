"""IsolationForest sur (humidite, temperature, debit). Sans Django.

Contributeurs du projet :
- Mraihi Moataz Belleh
- Zouaghi Nour El Houda
- Bouali Oussema
- Labidi Oumaima
"""
import random
from functools import lru_cache

import numpy as np
from sklearn.ensemble import IsolationForest

from .constants import IF_CONTAMINATION, IF_N_ESTIMATORS, RANDOM_SEED


def fit_forest(rows):
    """rows : liste de (moisture_pct, temp_c, flow_l_min). Graine fixe."""
    model = IsolationForest(
        n_estimators=IF_N_ESTIMATORS,
        contamination=IF_CONTAMINATION,
        random_state=RANDOM_SEED,
    )
    model.fit(np.asarray(rows, dtype=float))
    return model


def forest_scores(model, rows):
    """Retourne (scores, flags). Score en 0..1, plus il est haut plus c'est
    anormal. flags[i] est True si le modele juge la ligne anormale."""
    X = np.asarray(rows, dtype=float)
    scores = (-model.score_samples(X)).tolist()
    flags = (model.predict(X) == -1).tolist()
    return scores, flags


@lru_cache(maxsize=1)
@lru_cache(maxsize=1)
def reference_model():
    """Modele entraine une fois sur des mesures 'normales' synthetiques
    (graine fixe), utilise par evaluate() pour une mesure isolee.
    Calque sur le simulateur : le debit a deux regimes normaux, pompe
    allumee (~120 L/min, environ 30 % du temps) et pompe eteinte
    (~8 L/min)."""
    rng = random.Random(RANDOM_SEED)
    rows = []
    for _ in range(1000):
        moisture = rng.gauss(42, 8)
        temp = rng.gauss(28, 5)
        if rng.random() < 0.3:
            flow = rng.gauss(120, 10)   # pompe allumee
        else:
            flow = rng.gauss(8, 3)      # pompe eteinte
        rows.append((moisture, temp, max(0.0, flow)))
    return fit_forest(rows)