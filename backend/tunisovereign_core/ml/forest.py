"""IsolationForest sur (humidite, temperature, debit). Sans Django."""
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
def reference_model():
    """Modele entraine une fois sur des mesures 'normales' synthetiques
    (graine fixe), utilise par evaluate() pour une mesure isolee.
    A ADAPTER : moyennes et ecarts-types proches de seed_demo."""
    rng = random.Random(RANDOM_SEED)
    rows = [
        (rng.gauss(42, 8), rng.gauss(24, 4), rng.gauss(12, 2.5))
        for _ in range(500)
    ]
    return fit_forest(rows)