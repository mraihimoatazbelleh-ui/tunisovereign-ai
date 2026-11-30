# État de la semaine 2 (au 30 novembre 2026)

Projet TuniSovereign-AI, Track 1 TunicChain-Sovereign. Bloc D : intégration gRPC vers ML, test de bout en bout, CORS et Docker.

## Vérifié, avec la preuve

- **gRPC vers ML (D1)** : après l'écriture des mesures, le serveur appelle `analyze_series` sur la série d'humidité de chaque nœud et crée **un** `AnomalyAndForecastEvent` par nœud anormal (champs : `anomaly_type` = méthode, `isolation_forest_score` = score, `forecasted_deficit_24h`). Le seuil d'humidité vient de `ml/constants.py` (`MOISTURE_THRESHOLD_PCT`), le serveur et le simulateur n'ont plus de 35 en dur. Si le moteur plante, le serveur journalise l'erreur et se replie sur le seuil. 4 tests dans `tests_grpc.py` (série avec chute, série normale, seuil, repli).
- **Bout en bout (D2)** : `tests_e2e.py` rejoue le simulateur avec un début fixe, vérifie 216 paquets acceptés, l'événement créé, puis sa lecture par REST, GraphQL (auditeur), l'outil MCP `get_recent_anomalies`, et le bon fonctionnement de la boucle de l'agent. 5 tests.
- **CORS et Compose (D3)** : `CorsMiddleware` actif, origines autorisées configurables (`CORS_ALLOWED_ORIGINS`), 2 tests. `seed_demo --if-empty` : le service `migrate` ne réinitialise plus les mesures à chaque démarrage, 3 tests. Le port 5432 n'est plus publié par défaut. Les services `migrate` et `grpc` reçoivent le mot de passe PostgreSQL de la même source que `db`.
- **Suite complète** : `python manage.py test tunisovereign_core` donne 132 tests `OK`.
- **`docker compose up` de la pile** : prouvé sur un clone neuf le 30 novembre : db (healthy), redis, anvil-blockchain, n8n-boundary et dashboard en marche, migrate terminé (code 0), grpc en marche, simulateur accepted=216 rejected=0, base : 216 lignes gRPC et 2 événements (1 CRITICAL, 1 LOW), seed_demo --if-empty ignoré au second passage.

## Points à connaître

- Sur des données normales du simulateur, le z-score signale parfois une mesure isolée avec une gravité `LOW` (faux positif, cohérent avec la précision de 0,857 du benchmark). Avec `--no-anomaly`, `anomaly_triggered` peut donc valoir `True`. À discuter avec le bloc A si le groupe veut ignorer les `LOW`.
- Le moteur analyse la série reçue dans le flux, pas l'historique de la base.
- Le simulateur accepte `--start` (début fixe) pour des données identiques à chaque exécution.
- Un paquet signé peut toujours être rejoué (pas de nonce ni de fenêtre de validité).
- `TriggerUrgentAudit` renvoie `QUEUED` : le branchement sur l'agent LangGraph est prévu en semaine 3.

## Comment accéder à la base Docker depuis la machine

Le port 5432 n'est plus publié. Créer `docker-compose.override.yml` (ignoré par Git) :

```yaml
services:
  db:
    ports: !override
      - "5434:5432"
```

## À faire (semaine 3 et 4)

- Agent LangGraph : checkpoints PostgreSQL, boucle de correction du quota, branchement de `TriggerUrgentAudit`.
- Contrat Solidity, Web3.py et preuve de compatibilité au quota.
- Tableau de bord, n8n, vidéo, slides, test à neuf avant le rendu du 8 décembre.
