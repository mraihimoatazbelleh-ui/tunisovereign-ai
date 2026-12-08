"""Benchmark reproductible P/R/F1 : z-score, IsolationForest, combinaison.

Lancer depuis backend/ :
    python -m tunisovereign_core.ml.benchmark

Jeu de donnees synthetique (graine fixe) : plusieurs noeuds, humidite
horaire avec cycle diurne + bruit (comme le simulateur gRPC, qui n'envoie
que l'humidite), fuites injectees ET etiquetees. Sans Django.


Contributeurs du projet :
- Mraihi Moataz Belleh
- Zouaghi Nour El Houda
- Bouali Oussema
- Labidi Oumaima
"""
import math
import random

from .constants import RANDOM_SEED, ZSCORE_MIN_POINTS, ZSCORE_THRESHOLD
from .engine import FOREST_MIN_SCORE, MIN_POINTS_FOREST
from .forest import fit_forest, forest_scores
from .zscore import rolling_zscores

N_NODES = 6
N_POINTS = 72            # 3 jours de mesures horaires par noeud
ANOMALY_RATE = 0.06
MIN_GAP = 6              # ecart minimal entre deux anomalies d'un meme noeud


def make_dataset(seed=RANDOM_SEED):
    """Retourne une liste de noeuds : dict(moisture, labels)."""
    rng = random.Random(seed)
    nodes = []
    for _ in range(N_NODES):
        base = rng.uniform(40, 48)
        moisture = []
        for i in range(N_POINTS):
            diurnal = -5 * math.sin(2 * math.pi * (i % 24 - 6) / 24)
            moisture.append(base + diurnal + rng.gauss(0, 0.6))
        labels = [False] * N_POINTS
        n_anom = max(1, round(N_POINTS * ANOMALY_RATE))
        last, placed = -MIN_GAP, 0
        candidates = sorted(rng.sample(range(ZSCORE_MIN_POINTS + 2, N_POINTS),
                                       n_anom * 3))
        for idx in candidates:
            if placed >= n_anom:
                break
            if idx - last < MIN_GAP:
                continue
            moisture[idx] -= rng.uniform(10, 22)   # fuite : chute brutale
            labels[idx] = True
            last, placed = idx, placed + 1
        nodes.append({"moisture": moisture, "labels": labels})
    return nodes


def predict_zscore(node):
    return [z is not None and abs(z) > ZSCORE_THRESHOLD
            for z in rolling_zscores(node["moisture"])]


def predict_forest(node, min_score=FOREST_MIN_SCORE):
    """IsolationForest entraine sur la serie du noeud. min_score=0 donne le
    resultat brut du modele (sans filtre de score)."""
    if N_POINTS < MIN_POINTS_FOREST:
        return [False] * N_POINTS
    rows = [(m,) for m in node["moisture"]]
    scores, raw = forest_scores(fit_forest(rows), rows)
    return [f and s >= min_score for f, s in zip(raw, scores)]


def prf1(y_true, y_pred):
    tp = sum(t and p for t, p in zip(y_true, y_pred))
    fp = sum((not t) and p for t, p in zip(y_true, y_pred))
    fn = sum(t and (not p) for t, p in zip(y_true, y_pred))
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = (2 * precision * recall / (precision + recall)
          if precision + recall else 0.0)
    return {"tp": tp, "fp": fp, "fn": fn, "precision": precision,
            "recall": recall, "f1": f1}


def run_benchmark(seed=RANDOM_SEED):
    """Retourne {methode: {tp, fp, fn, precision, recall, f1}}."""
    nodes = make_dataset(seed)
    y_true = []
    preds = {"zscore": [], "forest_raw": [], "forest_filtered": [],
             "combined": []}
    for node in nodes:
        z = predict_zscore(node)
        raw = predict_forest(node, min_score=0.0)
        filt = predict_forest(node)
        y_true += node["labels"]
        preds["zscore"] += z
        preds["forest_raw"] += raw
        preds["forest_filtered"] += filt
        preds["combined"] += [a or b for a, b in zip(z, filt)]
    return {name: prf1(y_true, p) for name, p in preds.items()}


def format_table(results):
    lines = ["Methode            TP  FP  FN  Precision  Rappel    F1",
             "-" * 56]
    for name, r in results.items():
        lines.append(f"{name:<17}{r['tp']:>4}{r['fp']:>4}{r['fn']:>4}"
                     f"{r['precision']:>11.3f}{r['recall']:>8.3f}{r['f1']:>7.3f}")
    return "\n".join(lines)


if __name__ == "__main__":
    print(format_table(run_benchmark()))