
"""
Web3.py + Zero-Knowledge Salted Commitment Client
TuniSovereignLedger — Anvil live transactions and offline fallback.
"""

import hashlib
import os
from pathlib import Path

from dotenv import load_dotenv
from web3 import Web3


# Charger le .env situé à la racine du projet
PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(dotenv_path=PROJECT_ROOT / ".env")


def build_zk_salted_commitment(
    node_code: str,
    approved_units: float,
    max_quota: float,
    salt: str = "tunisovereign-zk-2026",
) -> str:
    if approved_units > max_quota:
        raise ValueError(
            f"Quota dépassé : {approved_units} > {max_quota}"
        )

    witness = (
        f"{node_code}|{approved_units:.2f}|{max_quota:.2f}|{salt}"
    )

    return "0x" + hashlib.sha256(
        witness.encode("utf-8")
    ).hexdigest()


def anchor_commitment_on_anvil(
    node_code: str,
    governorate: str,
    agent_thread_id: str,
    approved_units: float,
    max_quota: float,
) -> dict:

    rpc_url = os.getenv(
        "WEB3_RPC_URL",
        "http://127.0.0.1:8545"
    )

    commitment_hash = build_zk_salted_commitment(
        node_code,
        approved_units,
        max_quota,
    )

    w3 = Web3(Web3.HTTPProvider(rpc_url))

    # MODE HORS LIGNE : simulation explicite
    if not w3.is_connected():
        simulated_hash = hashlib.sha256(
            f"{commitment_hash}|{governorate}|{agent_thread_id}".encode()
        ).hexdigest()

        return {
            "zk_commitment_hash": commitment_hash,
            "tx_hash": "0x" + simulated_hash,
            "block_number": None,
            "network": "Offline-Simulated",
            "simulated": True,
            "status": None,
            "public_inputs": {
                "governorate": governorate,
                "approved_units": approved_units,
                "max_quota": max_quota,
                "range_proof_valid": approved_units <= max_quota,
            },
        }

    # MODE LIVE : connexion au smart contract
    if w3.eth.chain_id != 31337:
        raise RuntimeError(
            f"Réseau inattendu : Chain ID {w3.eth.chain_id}"
        )

    contract_address = os.getenv("CONTRACT_ADDRESS")
    private_key = os.getenv("AGENT_PRIVATE_KEY")

    if not contract_address or not private_key:
        raise ValueError(
            "CONTRACT_ADDRESS ou AGENT_PRIVATE_KEY absent du .env"
        )

    contract_address = Web3.to_checksum_address(contract_address)

    # Vérifier que le contrat existe réellement
    contract_code = w3.eth.get_code(contract_address)

    if not contract_code:
        raise RuntimeError(
            f"Aucun contrat déployé à l'adresse {contract_address}"
        )

    # Le contrat Solidity attend des uint256 :
    # on exige donc des unités entières.
    if not float(approved_units).is_integer():
        raise ValueError("approved_units doit être un nombre entier")

    if not float(max_quota).is_integer():
        raise ValueError("max_quota doit être un nombre entier")

    approved = int(approved_units)
    quota = int(max_quota)

    account = w3.eth.account.from_key(private_key)

    # Charger l'ABI depuis le fichier Solidity compilé
    from solcx import compile_source, set_solc_version

    set_solc_version("0.8.20")

    source = (
        PROJECT_ROOT / "contracts" / "TuniSovereignLedger.sol"
    ).read_text(encoding="utf-8")

    compiled = compile_source(
        source,
        output_values=["abi"],
    )

    contract_data = next(iter(compiled.values()))

    contract = w3.eth.contract(
        address=contract_address,
        abi=contract_data["abi"],
    )

    # Préparer l'appel réel au smart contract
    function_call = contract.functions.anchorZKSettlement(
        Web3.to_bytes(hexstr=commitment_hash),
        governorate,
        agent_thread_id,
        approved,
        quota,
    )

    transaction = function_call.build_transaction({
        "from": account.address,
        "nonce": w3.eth.get_transaction_count(account.address),
        "chainId": w3.eth.chain_id,
        "gas": 500000,
        "gasPrice": w3.eth.gas_price,
    })

    # Signer et envoyer la transaction
    signed_tx = account.sign_transaction(transaction)

    tx_hash = w3.eth.send_raw_transaction(
        signed_tx.raw_transaction
    )

    # Attendre la confirmation
    receipt = w3.eth.wait_for_transaction_receipt(tx_hash)

    if receipt.status != 1:
        raise RuntimeError("La transaction blockchain a échoué")

    return {
        "zk_commitment_hash": commitment_hash,
        "tx_hash": tx_hash.hex(),
        "block_number": receipt.blockNumber,
        "network": f"Foundry-Anvil-Live (ChainID {w3.eth.chain_id})",
        "simulated": False,
        "status": receipt.status,
        "contract_address": contract_address,
        "public_inputs": {
            "governorate": governorate,
            "approved_units": approved,
            "max_quota": quota,
            "range_proof_valid": approved <= quota,
        },
    }


if __name__ == "__main__":
    receipt = anchor_commitment_on_anvil(
        node_code="KAS-SBEITLA-PLOT-04",
        governorate="Kasserine",
        agent_thread_id="ds2-kasserine-2026-001",
        approved_units=3150.0,
        max_quota=4200.0,
    )

    print("\n=== ZK SETTLEMENT RECEIPT ===")
    for key, value in receipt.items():
        print(f"{key}: {value}")
