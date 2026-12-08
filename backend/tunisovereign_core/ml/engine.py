"""API unifiee du moteur ML. Sans Django.

Format commun (dict) : is_anomaly, severity, score, method,
forecasted_deficit_24h.


Contributeurs du projet :
- Mraihi Moataz Belleh
- Zouaghi Nour El Houda
- Bouali Oussema
- Labidi Oumaima
"""
from .constants import MOISTURE_THRESHOLD_PCT, ZSCORE_THRESHOLD
from .forecast import forecast_deficit_24h
from .forest import fit_forest, forest_scores, reference_model
from .zscore import rolling_zscores

MIN_POINTS_FOREST = 20
FOREST_MIN_SCORE = 0.7


def severity_from(score, is_anomaly, moisture_pct=None):
    """Valeurs alignees sur AnomalyAndForecastEvent.Severity :
    "LOW", "MEDIUM", "CRITICAL". "none" quand il n'y a pas d'anomalie
    (jamais enregistre en base : D ne cree un evenement que si is_anomaly)."""
    if not is_anomaly:
        return "none"
    if moisture_pct is not None and moisture_pct < MOISTURE_THRESHOLD_PCT * 0.7:
        return "CRITICAL"
    if score >= 0.65:
        return "CRITICAL"
    if score >= 0.55:
        return "MEDIUM"
    return "LOW"


def _method(zscore_flag, forest_flag, threshold_flag):
    used = [name for name, f in (("zscore", zscore_flag),
                                 ("isolation_forest", forest_flag),
                                 ("threshold", threshold_flag)) if f]
    return "+".join(used) if used else "none"


def evaluate(moisture_pct, temp_c, flow_l_min):
    """Une mesure isolee (utilisee par la skill). Pas d'historique donc pas
    de z-score : IsolationForest de reference + seuil d'humidite."""
    scores, flags = forest_scores(reference_model(),
                                  [(moisture_pct, temp_c, flow_l_min)])
    score, forest_flag = scores[0], flags[0]
    threshold_flag = moisture_pct < MOISTURE_THRESHOLD_PCT
    is_anomaly = forest_flag or threshold_flag
    return {
        "is_anomaly": bool(is_anomaly),
        "severity": severity_from(score, is_anomaly, moisture_pct),
        "score": round(score, 4),
        "method": _method(False, forest_flag, threshold_flag),
        "forecasted_deficit_24h": round(
            max(0.0, MOISTURE_THRESHOLD_PCT - moisture_pct), 2),
    }


def analyze_series(moisture, temp=None, flow=None, readings_per_hour=1):
    """Serie d'un noeud (utilisee par le gRPC). temp et flow sont optionnels
    (le simulateur n'envoie que l'humidite). Retourne le format commun pour
    la serie + anomaly_indices (index des mesures anormales)."""
    moisture = list(moisture)
    columns = [moisture]
    if temp is not None:
        columns.append(list(temp))
    if flow is not None:
        columns.append(list(flow))
    n = len(moisture)
    if any(len(c) != n for c in columns):
        raise ValueError("moisture, temp and flow must have the same length")

    if n == 0:
        return {"is_anomaly": False, "severity": "none", "score": 0.0,
                "method": "none", "forecasted_deficit_24h": 0.0,
                "anomaly_indices": []}

    # z-score : une metrique anormale -> point anormal
    z_flags = [False] * n
    z_max = [0.0] * n
    for series in columns:
        for i, z in enumerate(rolling_zscores(series)):
            if z is not None and abs(z) > ZSCORE_THRESHOLD:
                z_flags[i] = True
            if z is not None:
                z_max[i] = max(z_max[i], min(abs(z) / (2 * ZSCORE_THRESHOLD), 1.0))

    # IsolationForest entraine sur la serie elle-meme (si assez de points).
    # Un point n'est retenu que si son score depasse FOREST_MIN_SCORE.
    f_scores, f_flags = [0.0] * n, [False] * n
    if n >= MIN_POINTS_FOREST:
        rows = list(zip(*columns))
        f_scores, raw_flags = forest_scores(fit_forest(rows), rows)
        f_flags = [f and s >= FOREST_MIN_SCORE
                   for f, s in zip(raw_flags, f_scores)]

    t_flags = [m < MOISTURE_THRESHOLD_PCT for m in moisture]
    flags = [z or f or t for z, f, t in zip(z_flags, f_flags, t_flags)]
    indices = [i for i, f in enumerate(flags) if f]

    deficit = forecast_deficit_24h(moisture, readings_per_hour)
    if not indices:
        return {"is_anomaly": False, "severity": "none", "score": 0.0,
                "method": "none", "forecasted_deficit_24h": deficit,
                "anomaly_indices": []}

    worst = max(indices, key=lambda i: max(f_scores[i], z_max[i]))
    score = max(f_scores[worst], z_max[worst])
    return {
        "is_anomaly": True,
        "severity": severity_from(score, True, moisture[worst]),
        "score": round(score, 4),
        "method": _method(z_flags[worst], f_flags[worst], t_flags[worst]),
        "forecasted_deficit_24h": deficit,
        "anomaly_indices": indices,
    }