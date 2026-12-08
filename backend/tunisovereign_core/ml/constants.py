"""Constantes partagees du moteur ML. Aucune dependance a Django.

Contributeurs du projet :
- Mraihi Moataz Belleh
- Zouaghi Nour El Houda
- Bouali Oussema
- Labidi Oumaima
"""

# Seuil d'humidite du sol (%) en dessous duquel une mesure est consideree critique
MOISTURE_THRESHOLD_PCT = 35.0

# Z-score glissant
ZSCORE_WINDOW = 24          # nombre de mesures precedentes dans la fenetre
ZSCORE_THRESHOLD = 3.0      # |z| au-dela duquel une mesure est anormale
ZSCORE_MIN_POINTS = 5       # minimum de points dans la fenetre pour calculer un z

# IsolationForest (utilise a partir de la branche 2)
IF_CONTAMINATION = 0.05
IF_N_ESTIMATORS = 100
RANDOM_SEED = 42

# Prevision
FORECAST_HORIZON_H = 24

# Metriques analysees
METRICS = ("moisture_pct", "temp_c", "flow_l_min")