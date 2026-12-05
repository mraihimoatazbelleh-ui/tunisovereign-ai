# TuniSovereign - Commitment Cryptographique

## 1. Objectif

Le systeme utilise un commitment cryptographique pour enregistrer une allocation sur la blockchain sans stocker directement toutes les donnees internes du traitement.

## 2. Generation du commitment

Le commitment est calcule avec SHA-256 a partir des elements suivants :

- Code du noeud.
- Quantite approuvee.
- Quota maximal.
- Salt derive du thread.

Le salt est genere avec HMAC-SHA256 a partir du `thread_id` et du secret `ZK_COMMITMENT_SECRET`, conserve dans le fichier `.env`.

Un meme thread et les memes donnees produisent le meme commitment.

## 3. Verification

La fonction `verify_zk_commitment()` recalcule le hash et le compare au commitment fourni.

Elle permet de detecter une modification des donnees ou l'utilisation d'un autre thread.

## 4. Controles du smart contract

Le contrat `TuniSovereignLedger.sol` applique deux regles :

- **Controle du quota :** l'allocation doit etre inferieure ou egale au quota maximal.
- **Protection contre le rejeu :** un commitment deja enregistre ne peut pas etre utilise une deuxieme fois.

Les tests Anvil confirment le rejet de ces deux operations interdites.

## 5. Garanties et limites

### Garanties

- Integrite du commitment grace a SHA-256.
- Salt derive par thread grace a HMAC-SHA256.
- Verification de la coherence des donnees.
- Controle du quota directement sur la blockchain.
- Refus des commitments deja enregistres.

### Limites

Cette implementation n'utilise pas de veritable preuve a divulgation nulle de connaissance (ZK-SNARK).

Il s'agit d'un commitment cryptographique base sur un hash sale. Le hash ne constitue pas, a lui seul, une preuve mathematique que l'allocation respecte le quota.

Le controle du quota est effectue directement par le smart contract a partir des valeurs recues.

Le secret HMAC doit rester confidentiel et ne doit jamais etre publie sur GitHub.

## 6. Tests realises

| Test | Resultat |
|---|---|
| Commitment deterministe | PASS |
| Threads differents | PASS |
| Verification du commitment | PASS |
| Depassement du quota cote Python | PASS |
| Depassement du quota sur Anvil | PASS |
| Rejeu du commitment sur Anvil | PASS |

**Resultat : 6 tests reussis sur 6.**

## 7. Différence entre Hash Commitment et ZK-SNARK

Il est important de distinguer un mécanisme de commitment basé sur un hash cryptographique d'une véritable preuve à divulgation nulle de connaissance (Zero-Knowledge Proof).

### 7.1 Hash Commitment

Un hash commitment consiste à calculer une empreinte cryptographique à partir de données, généralement avec un mécanisme de salage.

Dans TuniSovereign :
- Les données comprennent le code du nœud, la quantité approuvée et le quota maximal.
- SHA-256 calcule le commitment.
- Le salt est dérivé du `thread_id` avec HMAC-SHA256 et le secret `ZK_COMMITMENT_SECRET`.
- La fonction `verify_zk_commitment()` recalcule l'empreinte pour vérifier la cohérence des données.

**Objectif :** assurer l'intégrité des données engagées et permettre de détecter une modification.

**Limite :** le hash ne prouve pas mathématiquement que l'allocation respecte le quota. Il ne démontre pas non plus, à lui seul, qu'une propriété est vraie sans révéler les données utilisées.

### 7.2 Preuve ZK-SNARK

Un ZK-SNARK (Zero-Knowledge Succinct Non-Interactive Argument of Knowledge) est un système cryptographique permettant à un prouveur de démontrer qu'une déclaration respecte certaines contraintes, sans révéler les données privées sous-jacentes.

Dans notre cas, une preuve ZK-SNARK pourrait démontrer que :

- La quantité allouée est positive.
- La quantité allouée ne dépasse pas le quota autorisé.
- Les données utilisées respectent les contraintes définies par le circuit cryptographique.

Le vérificateur pourrait valider cette preuve sans connaître les valeurs privées utilisées dans le calcul.

**Objectif :** prouver la validité d'une opération tout en préservant la confidentialité des données.

### 7.3 Tableau comparatif

| Critère | Hash Commitment (implémentation actuelle) | ZK-SNARK |
| :--- | :--- | :--- |
| Principe | Empreinte cryptographique des données | Preuve cryptographique d'une déclaration |
| Technologie | SHA-256 et HMAC-SHA256 | Système de preuve basé sur un circuit cryptographique |
| Vérification | Recalcul et comparaison du hash | Vérification de la preuve avec une clé de vérification |
| Confidentialité | Dépend du salt et de la gestion du secret | Permet de prouver sans révéler les données privées |
| Preuve du respect du quota | Non, pas avec le hash seul | Oui, si la contrainte est intégrée au circuit |
| Complexité | Faible | Plus élevée |
| Utilisation actuelle dans TuniSovereign | Oui | Non |

### 7.4 Conclusion pour TuniSovereign

L'implémentation actuelle de TuniSovereign utilise un mécanisme de commitment basé sur SHA-256 et un salt dérivé par HMAC-SHA256. Le smart contract vérifie séparément la contrainte de quota et empêche le rejeu des commitments.

Il ne s'agit pas d'une implémentation ZK-SNARK.

Une évolution future pourrait intégrer un circuit ZK-SNARK afin de prouver cryptographiquement qu'une allocation respecte les règles du système sans divulguer les valeurs privées correspondantes.

Cette distinction doit être conservée dans toute présentation technique du projet afin de ne pas attribuer à l'implémentation actuelle des garanties cryptographiques qu'elle ne fournit pas.
