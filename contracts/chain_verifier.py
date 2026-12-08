"""Verification on-chain d'un recu ZK.

Relit le reglement dans le contrat TuniSovereignLedger (mapping public `settlements`)
avec Web3.py et le compare au recu enregistre en base. N'envoie AUCUNE transaction.


Contributeurs du projet :
- Mraihi Moataz Belleh
- Zouaghi Nour El Houda
- Bouali Oussema
- Labidi Oumaima
"""
import os
from pathlib import Path

from dotenv import load_dotenv
from web3 import Web3

PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(dotenv_path=PROJECT_ROOT / ".env")

DEFAULT_RPC_URL = "http://127.0.0.1:8545"

# ABI minimale du getter public `settlements(bytes32)` : evite de recompiler le contrat.
SETTLEMENTS_ABI = [{
    "type": "function",
    "name": "settlements",
    "stateMutability": "view",
    "inputs": [{"name": "", "type": "bytes32"}],
    "outputs": [
        {"name": "zkCommitmentHash", "type": "bytes32"},
        {"name": "governorate", "type": "string"},
        {"name": "agentThreadId", "type": "string"},
        {"name": "allocatedUnits", "type": "uint256"},
        {"name": "maxQuotaUnits", "type": "uint256"},
        {"name": "timestamp", "type": "uint256"},
        {"name": "verifierAgent", "type": "address"},
    ],
}]


def _result(status, reason, **extra):
    result = {
        "verified": status == "VERIFIED",
        "status": status,   # VERIFIED, MISMATCH, NOT_FOUND, OFFLINE, NOT_CONFIGURED, INVALID_INPUT, ERROR
        "reason": reason,
        "on_chain": None,
        "block_number": None,
        "tx_status": None,
        "contract_address": None,
        "checks": [],
    }
    result.update(extra)
    return result


def _same_number(a, b):
    try:
        return int(float(a)) == int(float(b))
    except (TypeError, ValueError):
        return False


def verify_settlement_on_chain(zk_commitment_hash, tx_hash=None, expected=None,
                               w3=None, contract_address=None):
    """Relit le reglement ancre pour `zk_commitment_hash` et le compare au recu.

    expected : dict optionnel {"governorate", "approved_units", "max_quota"} (le recu).
    w3 et contract_address : injectables pour les tests ; sinon lus depuis le .env.
    """
    try:
        commitment = Web3.to_bytes(hexstr=str(zk_commitment_hash).strip())
    except Exception:
        return _result("INVALID_INPUT", "Hash d'engagement invalide.")
    if len(commitment) != 32:
        return _result("INVALID_INPUT", "Un hash d'engagement fait 32 octets (64 caracteres hexadecimaux).")

    if w3 is None:
        w3 = Web3(Web3.HTTPProvider(os.getenv("WEB3_RPC_URL", DEFAULT_RPC_URL),
                                    request_kwargs={"timeout": 5}))
    try:
        connected = w3.is_connected()
    except Exception:
        connected = False
    if not connected:
        return _result("OFFLINE", "Blockchain hors ligne : Anvil n'est pas joignable.")

    address = contract_address or os.getenv("CONTRACT_ADDRESS")
    if not address:
        return _result("NOT_CONFIGURED", "CONTRACT_ADDRESS est absent du fichier .env.")
    try:
        address = Web3.to_checksum_address(address)
    except Exception:
        return _result("NOT_CONFIGURED", "CONTRACT_ADDRESS n'est pas une adresse valide.")

    try:
        if not w3.eth.get_code(address):
            return _result("NOT_CONFIGURED",
                           "Aucun contrat a cette adresse (Anvil redemarre ? "
                           "relancer contracts/deploy_contract.py --force).",
                           contract_address=address)
        contract = w3.eth.contract(address=address, abi=SETTLEMENTS_ABI)
        stored = contract.functions.settlements(commitment).call()
    except Exception as exc:
        return _result("ERROR", f"Lecture du contrat impossible : {exc}", contract_address=address)

    if stored[5] == 0:  # timestamp 0 : rien d'ancre pour ce hash
        return _result("NOT_FOUND",
                       "Aucun reglement ancre pour cet engagement (recu simule, ou autre contrat).",
                       contract_address=address)

    on_chain = {
        "commitment": "0x" + bytes(stored[0]).hex(),
        "governorate": stored[1],
        "agent_thread_id": stored[2],
        "allocated_units": int(stored[3]),
        "max_quota_units": int(stored[4]),
        "timestamp": int(stored[5]),
        "verifier_agent": stored[6],
    }
    checks = [
        {"name": "Engagement relu = engagement du recu",
         "ok": on_chain["commitment"] == "0x" + commitment.hex()},
        {"name": "Montant approuve <= quota (valeurs du contrat)",
         "ok": on_chain["allocated_units"] <= on_chain["max_quota_units"]},
    ]
    if expected:
        if expected.get("governorate") is not None:
            checks.append({"name": "Gouvernorat identique au recu",
                           "ok": expected["governorate"] == on_chain["governorate"]})
        if expected.get("approved_units") is not None:
            checks.append({"name": "Montant approuve identique au recu",
                           "ok": _same_number(expected["approved_units"], on_chain["allocated_units"])})
        if expected.get("max_quota") is not None:
            checks.append({"name": "Quota identique au recu",
                           "ok": _same_number(expected["max_quota"], on_chain["max_quota_units"])})

    block_number = tx_status = None
    if tx_hash:
        try:
            tx = w3.eth.get_transaction_receipt(tx_hash)
            tx_status, block_number = tx["status"], tx["blockNumber"]
            checks.append({"name": "Transaction reussie (statut 1)", "ok": tx_status == 1})
        except Exception:
            checks.append({"name": "Transaction retrouvee sur la chaine", "ok": False})

    failed = [c["name"] for c in checks if not c["ok"]]
    status = "VERIFIED" if not failed else "MISMATCH"
    reason = ("Reglement relu dans le contrat : toutes les verifications sont reussies."
              if not failed else "Verification echouee : " + " ; ".join(failed) + ".")
    return _result(status, reason, on_chain=on_chain, checks=checks, block_number=block_number,
                   tx_status=tx_status, contract_address=address)
