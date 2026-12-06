# Intégration n8n

Deux flux, dans un seul workflow importable : `workflows/tunisovereign_n8n_realtime_workflow.json`.

| Flux | Sens | Déclencheur | Adresse n8n |
| :--- | :--- | :--- | :--- |
| A : alertes | Django vers n8n | Anomalie CRITICAL créée, reçu ZK ancré | `/webhook/tunisovereign-events` |
| B : message Darja | n8n vers Django | Un message reçu par n8n | `/webhook/darja-in` |

## Configuration (fichier `.env`)

| Variable | Rôle |
| :--- | :--- |
| `N8N_WEBHOOK_URL` | Adresse du flux A, par exemple `http://localhost:5678/webhook/tunisovereign-events`. Vide : aucun envoi |
| `N8N_WEBHOOK_SECRET` | Optionnel. Envoyé dans l'en-tête `X-Tunisovereign-Secret` |

L'envoi se fait dans un thread, avec un délai de 3 secondes : **si n8n est éteint ou lent, l'ingestion n'est jamais bloquée** (l'échec est seulement journalisé).

## Événements envoyés par Django

Enveloppe : `{"event": "...", "sent_at": "...", "data": {...}}`.

- `critical_anomaly` : `anomaly_id, node_code, governorate, severity, anomaly_type, score, forecasted_deficit_24h, detected_at`
- `anchored_receipt` : `receipt_id, execution_id, thread_id, node_code, governorate, approved_units, max_quota, tx_hash, zk_commitment_hash, block_number, network, is_verified_on_chain, simulated`

Un reçu `simulated = true` n'a jamais été envoyé à la blockchain (Anvil éteint) ; n8n peut le filtrer.

## Importer et tester

1. `docker compose up -d n8n-boundary`, puis ouvrir `http://localhost:5678`.
2. Workflows, **Import from File**, choisir le fichier JSON, puis **Activer** le workflow (les adresses `/webhook/...` ne répondent que s'il est actif).
3. Dans le nœud `Config` (flux B) : régler `base_url` (Django vu depuis Docker : `http://host.docker.internal:8000`) et le compte de service.
4. Flux A : mettre `N8N_WEBHOOK_URL` dans `.env`, relancer Django, puis créer une anomalie CRITICAL (gRPC, simulateur ou `POST /api/v1/anomalies/`). L'exécution apparaît dans n8n.
5. Flux B :

```powershell
$body = @{ text = "Ya khouya fi Kasserine el sonda habtet urgent"; node_code = "KAS-SBEITLA-PLOT-04" } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri http://localhost:5678/webhook/darja-in -ContentType "application/json" -Body $body
```

La réponse est celle de `/api/v1/darja-intent/` (statut, trace, reçu).

## Limites

- Les nœuds `Notify_Operator` et `Notify_Auditor` sont des points d'accroche (`NoOp`) : remplacer par Telegram, WhatsApp ou Email.
- Le compte de service du nœud `Config` (`agent_mcp`) utilise le mot de passe de démonstration de `seed_demo` : à changer hors démonstration.
