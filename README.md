# TuniSovereign-AI

**Track 1 — TunicChain-Sovereign**\
*Autonomous ZK Water, SONEDE/GDA Aquifer & Agricultural Co-op Network for Interior Governorates*

Projet DS2 — Année universitaire 2026–2027\
Institut Supérieur de Gestion de Tunis (ISG)

**Équipe :**\
Mraihi Moataz Belleh — Bouali Oussema — Zouaghi Nour El Houda — Labidi Oumaima

**Dépôt GitHub :** https://github.com/mraihimoatazbelleh-ui/tunisovereign-ai

---

## 1. Présentation du projet

TuniSovereign-AI est une plateforme de gestion intelligente et souveraine des ressources hydriques agricoles. Elle vise à améliorer le suivi de l'eau, la détection des anomalies, la transparence des allocations et la traçabilité des décisions.

Le projet s'intéresse notamment aux problématiques rencontrées dans les gouvernorats de Kasserine, Sidi Bouzid, Gafsa et Kairouan :

- Surexploitation et raréfaction des nappes phréatiques.
- Manque de transparence dans le rationnement des Groupements de Développement Agricole (GDA).
- Fuites et pertes d'eau dans les réseaux.
- Difficulté d'accès aux mécanismes de financement vert.

La plateforme combine ingestion de télémétrie, détection d'anomalies, agent intelligent, outils MCP, engagement cryptographique et registre blockchain.

## 2. Architecture générale

L'architecture repose sur six couches complémentaires.

### Couche 1 — Backend Django multi-protocoles

Le backend Django assure la gestion des données, des utilisateurs et des interfaces de communication.

- **REST API :** Django REST Framework avec authentification JWT et permissions par rôle.
- **GraphQL :** Strawberry GraphQL avec DataLoader pour limiter les requêtes N+1.
- **gRPC :** ingestion des mesures de télémétrie en flux continu à l'aide de Protocol Buffers.
- **Communication temps réel :** Django Channels et composants associés.

### Couche 2 — Machine Learning et détection d'anomalies

Le moteur ML analyse les séries de mesures hydriques.

- Z-score glissant.
- Isolation Forest.
- Seuils d'humidité configurables.
- Prévision du déficit hydrique sur 24 heures.
- Évaluation avec Precision, Recall et F1-score.

Les résultats détaillés du benchmark sont disponibles dans `docs/comparison_matrices.md`.

### Couche 3 — Agent intelligent et outils MCP

L'agent repose sur LangGraph et organise le traitement des demandes et des alertes.

Il intègre notamment :

- Compréhension des demandes en Darja tunisienne.
- Analyse des anomalies.
- Calcul et validation des allocations de quotas.
- Boucle de correction des allocations.
- Appels aux outils exposés par le serveur FastMCP.
- Génération d'explications avec un fournisseur LLM compatible, notamment Groq ou Ollama.
- Persistance des exécutions et des résultats.

Les compétences de l'agent sont regroupées dans `agent/skills/`.

### Couche 4 — Blockchain et engagement cryptographique

La couche blockchain utilise :

- Le contrat Solidity `TuniSovereignLedger.sol`.
- Anvil pour l'environnement blockchain local.
- Web3.py pour communiquer avec le contrat.
- SHA-256 et HMAC-SHA256 pour produire et vérifier les engagements cryptographiques.

Le contrat contrôle notamment les quotas et empêche la réutilisation d'un engagement déjà enregistré.

**Limite cryptographique importante :** l'implémentation actuelle utilise un hash commitment. Elle ne constitue pas une preuve ZK-SNARK. Le contrôle du quota est effectué séparément par le smart contract.

Détails : `docs/zk_commitment.md`.

### Couche 5 — Tableau de bord

Le tableau de bord Streamlit présente les fonctionnalités de supervision et d'analyse :

- Vue d'ensemble.
- Carte des gouvernorats.
- Télémétrie et humidité.
- Console de l'agent.
- Inspection des traces d'exécution.
- Vérification blockchain.
- Événements en temps réel.

### Couche 6 — Automatisation n8n

L'intégration n8n permet de connecter Django à des workflows externes.

Deux flux sont documentés :

- Alertes Django vers n8n lors d'une anomalie critique ou de l'ancrage d'un reçu.
- Réception d'un message Darja dans n8n puis transmission à l'API Django.

Le workflow importable est disponible dans `workflows/`.

Documentation : `docs/n8n_integration.md`.

## 3. Structure du dépôt

```text
tunisovereign-ai/
│
├── agent/
│   ├── langgraph_agent.py
│   ├── llm_provider.py
│   ├── persistence.py
│   └── skills/
│
├── backend/
│   └── tunisovereign_core/
│       ├── models.py
│       ├── ...
│       └── tests/
│
├── contracts/
│   ├── TuniSovereignLedger.sol
│   ├── deploy_contract.py
│   ├── chain_verifier.py
│   └── web3_zk_client.py
│
├── dashboard/
│   ├── Home.py
│   ├── streamlit_command_center.py
│   └── pages/
│
├── docs/
│   ├── uml_class.mmd
│   ├── uml_sequence.mmd
│   ├── uml-class.png
│   ├── uml-class.svg
│   ├── uml-sequence.png
│   ├── uml-sequence.svg
│   ├── week1_status.md
│   ├── week2_status.md
│   ├── WEEK3_IMPLEMENTATION.md
│   ├── comparison_matrices.md
│   ├── zk_commitment.md
│   └── n8n_integration.md
│
├── grpc_service/
├── mcp_server/
├── protos/
├── simulator/
├── tests/
├── workflows/
│
├── .env.example
├── .gitignore
├── Dockerfile
├── docker-compose.yml
└── requirements.txt
```

## 4. Technologies utilisées

| Domaine | Technologies |
|---|---|
| Backend | Python, Django 6 |
| API REST | Django REST Framework, SimpleJWT |
| API GraphQL | Strawberry GraphQL, DataLoader |
| Communication | gRPC, Protocol Buffers, Django Channels |
| Machine Learning | Scikit-learn, NumPy, Pandas |
| Agent intelligent | LangGraph, LangChain Core |
| Outils | FastMCP |
| LLM | Groq ou Ollama |
| Base de données | PostgreSQL |
| Temps réel | Redis |
| Blockchain | Solidity, Foundry Anvil, Web3.py |
| Interface | Streamlit, Plotly |
| Automatisation | n8n |
| Conteneurisation | Docker, Docker Compose |

## 5. Prérequis

Pour exécuter le projet :

- Python 3.12 ou version compatible avec les dépendances.
- Docker et Docker Compose.
- Git.
- Un environnement Windows, Linux ou macOS.
- Node.js et Mermaid CLI uniquement si l'on souhaite régénérer les diagrammes UML.

Un fournisseur LLM externe ou local peut être configuré pour les fonctionnalités qui nécessitent une génération de texte.

## 6. Configuration de l'environnement

Cloner le dépôt :

```powershell
git clone https://github.com/mraihimoatazbelleh-ui/tunisovereign-ai.git
cd tunisovereign-ai
```

Créer le fichier d'environnement local :

```powershell
Copy-Item .env.example .env
```

Le fichier `.env` contient les paramètres locaux. Il ne doit jamais être ajouté à Git.

### Principales variables d'environnement

| Variable | Description |
|---|---|
| `DJANGO_SECRET_KEY` | Clé secrète Django |
| `DEBUG` | Mode de développement |
| `POSTGRES_DB` | Nom de la base PostgreSQL |
| `POSTGRES_USER` | Utilisateur PostgreSQL |
| `POSTGRES_PASSWORD` | Mot de passe PostgreSQL |
| `POSTGRES_HOST` | Hôte PostgreSQL |
| `POSTGRES_PORT` | Port PostgreSQL |
| `REDIS_URL` | Adresse de Redis |
| `GROQ_API_KEY` | Clé API Groq, si utilisé |
| `GROQ_MODEL` | Modèle Groq |
| `OLLAMA_BASE_URL` | Adresse du serveur Ollama |
| `OLLAMA_MODEL` | Modèle Ollama |
| `WEB3_RPC_URL` | Adresse RPC blockchain |
| `CONTRACT_ADDRESS` | Adresse du contrat déployé |
| `AGENT_PRIVATE_KEY` | Clé du compte blockchain local |
| `ZK_COMMITMENT_SECRET` | Secret utilisé pour dériver le salt |
| `GRPC_HMAC_SECRET` | Secret de signature HMAC des paquets |
| `GRPC_PORT` | Port du serveur gRPC |
| `CORS_ALLOWED_ORIGINS` | Origines autorisées |
| `N8N_WEBHOOK_URL` | URL du webhook sortant n8n |
| `N8N_WEBHOOK_SECRET` | Secret optionnel du webhook |

Les valeurs présentes dans `.env.example` sont destinées au développement et à la démonstration locale. Elles doivent être remplacées par des valeurs sécurisées dans tout autre environnement. La clé privée fournie pour Anvil est une clé de test locale et ne doit jamais être utilisée avec des fonds réels.

## 7. Lancement avec Docker Compose

Docker Compose permet d'orchestrer les services du projet.

Créer le fichier `.env` à partir de `.env.example`, puis lancer :

```powershell
docker compose up -d --build
```

Cette commande démarre les services définis dans le fichier Compose, notamment :

- PostgreSQL.
- Redis.
- Anvil.
- Déploiement automatique du contrat.
- Migrations Django et initialisation des données de démonstration.
- Serveur gRPC.
- Dashboard Streamlit.
- Service n8n.

Le simulateur est défini dans le profil `sim`. Pour le lancer :

```powershell
docker compose --profile sim run --rm simulator
```

Consulter l'état des services :

```powershell
docker compose ps -a
```

Consulter les journaux :

```powershell
docker compose logs -f grpc
docker compose logs -f deploy-contract
docker compose logs -f dashboard
```

Accès locaux :

| Service | Adresse |
|---|---|
| Dashboard | http://localhost:8501 |
| n8n | http://localhost:5678 |
| Anvil RPC | http://localhost:8545 |
| gRPC | localhost:50051 |

Arrêter les services :

```powershell
docker compose down
```

Les volumes persistants ne sont pas supprimés par cette commande. Pour supprimer également les volumes, utiliser `docker compose down -v` avec prudence.

## 8. Lancement local du backend

Il est également possible de lancer le backend sans Docker.

Créer et activer un environnement virtuel :

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

Installer les dépendances :

```powershell
pip install -r requirements.txt
```

Créer le fichier `.env` :

```powershell
Copy-Item .env.example .env
```

Se placer dans le backend :

```powershell
cd backend
```

Appliquer les migrations :

```powershell
python manage.py migrate
```

Initialiser les données de démonstration :

```powershell
python manage.py seed_demo
```

Lancer le serveur Django :

```powershell
python manage.py runserver
```

Accès utiles :

- Administration : http://127.0.0.1:8000/admin/
- API REST : http://127.0.0.1:8000/api/v1/
- GraphQL : http://127.0.0.1:8000/graphql/

La commande `seed_demo` initialise les comptes et les données de démonstration. Consulter son implémentation avant de la relancer sur une base contenant des données à conserver.

## 9. Authentification et comptes de démonstration

Le projet utilise une authentification JWT et des permissions associées aux rôles.

Les comptes de démonstration créés par `seed_demo` comprennent notamment :

| Identifiant | Rôle |
|---|---|
| `farmer_kasserine` | COOP_MEMBER |
| `farmer_sidibouzid` | COOP_MEMBER |
| `farmer_gafsa` | COOP_MEMBER |
| `auditor_gafsa` | REGIONAL_AUDITOR |
| `admin_national` | NATIONAL_ADMIN |
| `agent_mcp` | AGENT_SERVICE |

Mot de passe de démonstration : `demo1234`.

Ces identifiants sont réservés aux environnements de démonstration. Ils doivent être remplacés dans tout environnement réel.

## 10. Simulateur et ingestion gRPC

Le simulateur envoie des mesures de télémétrie au serveur gRPC.

Lancer le serveur :

```powershell
python grpc_service/server.py
```

Dans un autre terminal, lancer le simulateur :

```powershell
python simulator/tunisian_simulator.py
```

Pour tester le rejet de paquets dont la signature est incorrecte :

```powershell
python simulator/tunisian_simulator.py --tamper
```

Le simulateur propose également des options de configuration, notamment :

- `--hours`
- `--seed`
- `--anomaly-hour`
- `--no-anomaly`
- `--host`
- `--dry-run`
- `--tamper`

Le serveur gRPC vérifie notamment la signature HMAC, les informations du nœud, le type de mesure et la protection contre le rejeu. Les mesures sont enregistrées par lots.

## 11. Tests

Depuis le dossier `backend` :

```powershell
python manage.py test
```

Pour exécuter les tests gRPC :

```powershell
python manage.py test tunisovereign_core.tests_grpc -v 2
```

Les rapports des semaines précédentes documentent les résultats suivants :

- Semaine 1 : 52 tests Django réussis.
- Semaine 2 : 132 tests Django réussis.
- Semaine 3 : 166 tests Django réussis.
- Contrat Solidity : 6 tests réussis.

Ces résultats correspondent aux vérifications consignées dans les rapports de semaine. Le nombre de tests doit être actualisé après la dernière exécution complète avant la remise finale.

## 12. Documentation et diagrammes UML

Les diagrammes UML sont disponibles en deux formats :

- PNG haute résolution pour les rapports et présentations.
- SVG pour une consultation avec zoom.

Fichiers :

- `docs/uml-class.png`
- `docs/uml-class.svg`
- `docs/uml-sequence.png`
- `docs/uml-sequence.svg`

Les sources Mermaid sont également disponibles :

- `docs/uml_class.mmd`
- `docs/uml_sequence.mmd`

Autres documents techniques :

- `docs/week1_status.md`
- `docs/week2_status.md`
- `docs/WEEK3_IMPLEMENTATION.md`
- `docs/week4_status.md`
- `docs/comparison_matrices.md`
- `docs/zk_commitment.md`
- `docs/n8n_integration.md`

## 13. Sécurité et limites connues

Quelques limites techniques doivent être prises en compte :

- Le canal gRPC utilise actuellement `insecure_channel` : le transport n'est pas chiffré par TLS ou mTLS.
- La signature HMAC repose sur un secret partagé.
- Le mécanisme blockchain actuel utilise un hash commitment et non une preuve ZK-SNARK.
- Les résultats ML du benchmark proviennent de données synthétiques ; une validation sur des données terrain étiquetées reste nécessaire.
- Les workflows n8n contiennent des nœuds de notification `NoOp` qui peuvent être remplacés par de véritables intégrations de notification.
- Les comptes et mots de passe de démonstration ne sont pas adaptés à un environnement de production.

Les secrets, clés privées et fichiers `.env` ne doivent jamais être publiés dans le dépôt Git.

## 14. État d'avancement

Le développement a été organisé sur quatre semaines :

| Semaine | Principaux travaux |
|---|---|
| Semaine 1 | Modèles Django, authentification, permissions, API REST, GraphQL, gRPC et simulateur |
| Semaine 2 | Intégration ML, tests de bout en bout, CORS, amélioration de Docker Compose |
| Semaine 3 | Protection anti-rejeu, persistance des exécutions de l'agent, intégration blockchain et déploiement automatique du contrat |
| Semaine 4 | Finalisation de l'architecture, documentation, dashboard, workflows, preuves et livrables de présentation |

Les preuves détaillées sont disponibles dans les fichiers de documentation associés. Les éléments de la semaine 4 doivent être confirmés dans le rapport final de livraison.

---

**TuniSovereign-AI — DS2 2026–2027 — ISG Tunis**
