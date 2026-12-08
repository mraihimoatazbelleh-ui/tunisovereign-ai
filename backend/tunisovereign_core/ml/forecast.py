"""Prevision du deficit d'humidite a 24 h par tendance lineaire. Sans Django.

Contributeurs du projet :
- Mraihi Moataz Belleh
- Zouaghi Nour El Houda
- Bouali Oussema
- Labidi Oumaima
"""
from .constants import FORECAST_HORIZON_H, MOISTURE_THRESHOLD_PCT


def _slope(values):
    n = len(values)
    if n < 2:
        return 0.0
    xs = range(n)
    mx = (n - 1) / 2
    my = sum(values) / n
    den = sum((x - mx) ** 2 for x in xs)
    return sum((x - mx) * (y - my) for x, y in zip(xs, values)) / den


def forecast_deficit_24h(moisture_values, readings_per_hour=1, last_n=24):
    """Deficit prevu (en points d'humidite sous le seuil) dans 24 h.
    0.0 si l'humidite prevue reste au-dessus du seuil."""
    values = [float(v) for v in moisture_values][-last_n:]
    if not values:
        return 0.0
    predicted = values[-1] + _slope(values) * FORECAST_HORIZON_H * readings_per_hour
    return round(max(0.0, MOISTURE_THRESHOLD_PCT - predicted), 2)