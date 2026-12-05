# Matrices de comparaison : protocoles et approches d'agent


## Matrice 1 : REST, GraphQL et gRPC

| Critère | REST | GraphQL | gRPC |
| :--- | :--- | :--- | :--- |
| **Où dans le projet** | `/api/v1/` (4 ressources + webhook Darja) | `/graphql/` (une seule adresse) | Port 50051 (ingestion des capteurs) |
| **Technologie** | Django REST Framework | Strawberry (+ DataLoader) | grpcio + Protocol Buffers |
| **Transport et format** | HTTP, JSON | HTTP, JSON (une requête POST) | HTTP/2, binaire (Protobuf) |
| **Contrat** | Routes + serializers | Schéma typé, introspection (GraphiQL) | Fichier `.proto`, code généré |
| **Qui choisit les champs** | Le serveur (réponse fixe) | Le client (il demande ce qu'il veut) | Messages fixes définis dans le `.proto` |
| **Imbrication (coop, nœuds, anomalies)** | Plusieurs appels, ou serializers imbriqués | **Une seule requête**, DataLoader : 1 requête SQL par niveau | Non prévu (pas fait pour lire) |
| **Flux continu** | Non (requête puis réponse) | Non (abonnements possibles, non utilisés) | **Oui** : `StreamTelemetry` envoie un flux de paquets |
| **Authentification** | JWT, permissions par rôle | JWT obligatoire (401 sinon), rôle contrôlé par champ | Signature **HMAC-SHA256** par paquet (pas de JWT) |
| **Pagination et filtres** | Pagination de 50, filtres (`governorate`, `node`, `metric_type`, `severity`) | Liste des 10 dernières anomalies par nœud (DataLoader) | Écriture par lots de 200 mesures |
| **Facilité de test à la main** | Très simple (curl, navigateur DRF) | Simple avec GraphiQL, un peu plus verbeux avec curl | Plus lourd : client dédié (le simulateur) |
| **Performance (qualitatif)** | Correcte, risque de requêtes N+1 sans `select_related` | Évite le N+1 grâce au DataLoader | La plus rapide pour de gros volumes (binaire, HTTP/2, flux) |
| **Limite constatée chez nous** | Plusieurs allers-retours pour une vue complète | Plus complexe à sécuriser champ par champ | Canal non chiffré (`insecure_channel`), paquet signé rejouable |

### Rôle de chacun dans TuniSovereign

| Besoin | Protocole choisi | Pourquoi |
| :--- | :--- | :--- |
| Les capteurs envoient des mesures en continu | **gRPC** | Flux de nombreux petits paquets, format compact, signature par paquet |
| Un tableau de bord veut une vue complète (coopérative, nœuds, anomalies, reçus) | **GraphQL** | Une seule requête, le client prend seulement les champs utiles |
| Administration, intégrations, n8n, application simple | **REST** | Standard, simple à tester, filtres et permissions par rôle |
| Un agriculteur envoie un message en Darja | **REST** (webhook `darja-intent/`) | Un appel ponctuel, réponse immédiate |


## Matrice 2 : approches d'agent

L'agent doit : comprendre une demande en Darja, vérifier l'anomalie, calculer le quota, vérifier la politique, puis ancrer une preuve ZK. Cinq façons de le construire :

| Critère | A. Pipeline de skills (état du code actuel) | B. Graphe d'états LangGraph (prévu semaine 3) | C. Agent LLM libre (ReAct, appel d'outils) | D. Workflow no-code (n8n) | E. Règles seules (sans agent) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Principe** | Fonctions appelées dans un ordre fixe | Nœuds et transitions, état partagé, boucles possibles | Un LLM décide à chaque étape quel outil appeler | Blocs visuels reliés | `if / else` dans le code |
| **Contrôle de l'ordre** | Total, fixe | Total, explicite (le graphe) | Faible (le LLM décide) | Total, visuel | Total |
| **Résultat reproductible** | Oui | Oui | **Non** (variable d'un lancement à l'autre) | Oui | Oui |
| **Correction d'erreur (quota dépassé)** | Manuelle, dans le code | **Native** : une arête renvoie vers le calcul | Possible, mais non garantie | Possible, lourd à dessiner | Non |
| **Traçabilité** | Liste `skills_trace` | État complet à chaque nœud (audit simple) | Journal de raisonnement, difficile à auditer | Historique des exécutions n8n | Aucune |
| **Dépend d'un LLM** | Non | Non obligatoire | **Oui** (Groq ou Ollama) | Non | Non |
| **Coût et latence** | Très faibles | Faibles | Plus élevés (appels LLM) | Faibles | Très faibles |
| **Facilité de test** | Simple (fonctions pures) | Simple (nœud par nœud) | Difficile (réponses variables) | Difficile à automatiser | Très simple |
| **Souplesse (cas imprévus)** | Faible | Moyenne | **Élevée** | Faible | Très faible |
| **Adapté à un système qui engage de l'eau et un registre blockchain** | Oui | **Oui, le meilleur compromis** | Risqué (décision non déterministe) | Partiel (orchestration) | Trop rigide |
## Matrice 3 : évaluation des modèles de détection d'anomalies

### 1. Définitions des métriques

Les métriques Precision, Recall et F1-score permettent d'évaluer la qualité d'un modèle de classification, notamment dans la détection des anomalies.

| Métrique | Formule | Interprétation |
| :--- | :--- | :--- |
| **Precision** | TP / (TP + FP) | Proportion des anomalies détectées qui sont réellement des anomalies. Une valeur élevée signifie moins de fausses alertes. |
| **Recall (Rappel)** | TP / (TP + FN) | Proportion des anomalies réelles correctement détectées. Une valeur élevée signifie moins d'anomalies manquées. |
| **F1-score** | 2 × (Precision × Recall) / (Precision + Recall) | Moyenne harmonique de Precision et Recall. Elle mesure l'équilibre entre les deux. |

**Définitions complémentaires :**

- TP (True Positive) : anomalie réelle correctement détectée.
- FP (False Positive) : mesure normale signalée à tort comme anomalie.
- FN (False Negative) : anomalie réelle non détectée.
- TN (True Negative) : mesure normale correctement identifiée comme normale.

### 2. Résultats du benchmark TuniSovereign

Le benchmark est exécuté sur un jeu de données synthétique reproductible : 6 nœuds, 72 mesures horaires par nœud, soit 432 observations. Des chutes brutales d'humidité sont injectées pour simuler des fuites et sont utilisées comme étiquettes de référence.

| Méthode | TP | FP | FN | Precision | Recall | F1-score |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: |
| Z-score | 12 | 2 | 12 | 0.857 | 0.500 | 0.632 |
| Isolation Forest brut | 21 | 3 | 3 | 0.875 | 0.875 | **0.875** |
| Isolation Forest filtré | 15 | 0 | 9 | **1.000** | 0.625 | 0.769 |
| Combinaison | 15 | 2 | 9 | 0.882 | 0.625 | 0.732 |

### 3. Interprétation des résultats

- **Z-score :** détecte 50 % des anomalies réelles. Il manque donc une partie importante des fuites simulées.
- **Isolation Forest brut :** obtient le meilleur F1-score (0.875), avec un bon équilibre entre les anomalies détectées et les fausses alertes.
- **Isolation Forest filtré :** atteint une Precision de 1.000, ce qui signifie qu'aucune fausse alerte n'a été observée dans ce benchmark. En revanche, son Recall est de 0.625.
- **Combinaison :** l'union des prédictions Z-score et Isolation Forest filtré atteint un F1-score de 0.732. Elle ne dépasse pas Isolation Forest brut sur ce jeu de données.

**Conclusion :** sur ce benchmark synthétique, Isolation Forest brut présente le meilleur équilibre global selon le F1-score. Le choix d'un modèle en production doit toutefois tenir compte du coût des fausses alertes et des anomalies manquées.

**Limite :** ces résultats sont issus de données synthétiques générées avec une graine fixe. Ils ne constituent pas une preuve de performance sur des données agricoles réelles. Une validation sur des données terrain étiquetées reste nécessaire.
