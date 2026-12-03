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
