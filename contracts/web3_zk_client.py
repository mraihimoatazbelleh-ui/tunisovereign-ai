
"""
Web3.py + HMAC-based commitment client.
TuniSovereignLedger — Anvil live transactions and offline fallback.


Contributeurs du projet :
- Mraihi Moataz Belleh
- Zouaghi Nour El Houda
- Bouali Oussema
- Labidi Oumaima
"""

import hashlib
import hmac
import os
from pathlib import Path

from dotenv import load_dotenv
from web3 import Web3


PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(dotenv_path=PROJECT_ROOT / ".env")


def derive_commitment_salt(agent_thread_id: str) -> str:
    """Derive a deterministic, thread-specific salt using HMAC-SHA256."""
    secret = os.getenv("ZK_COMMITMENT_SECRET")

    if not secret:
        raise ValueError("ZK_COMMITMENT_SECRET absent du .env")

    if not agent_thread_id:
        raise ValueError("agent_thread_id ne peut pas être vide")

    return hmac.new(
        secret.encode("utf-8"),
        agent_thread_id.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def build_zk_salted_commitment(
    node_code: str,
    approved_units: float,
    max_quota: float,
    agent_thread_id: str,
) -> str:
    if approved_units > max_quota:
        raise ValueError(
            f"Quota dépassé : {approved_units} > {max_quota}"
        )

    salt = derive_commitment_salt(agent_thread_id)

    witness = (
        f"{node_code}|{approved_units:.2f}|{max_quota:.2f}|{salt}"
    )

    return "0x" + hashlib.sha256(
        witness.encode("utf-8")
    ).hexdigest()


def verify_zk_commitment(
    commitment_hash: str,
    node_code: str,
    approved_units: float,
    max_quota: float,
    agent_thread_id: str,
) -> bool:
    """Verify a commitment by recomputing its expected hash."""
    try:
        expected_hash = build_zk_salted_commitment(
            node_code,
            approved_units,
            max_quota,
            agent_thread_id,
        )
        return hmac.compare_digest(
            commitment_hash.lower(),
            expected_hash.lower(),
        )
    except (ValueError, TypeError, AttributeError):
        return False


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
        agent_thread_id,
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

    contract_code = w3.eth.get_code(contract_address)

    if not contract_code:
        raise RuntimeError(
            f"Aucun contrat déployé à l'adresse {contract_address}"
        )

    if not float(approved_units).is_integer():
        raise ValueError("approved_units doit être un nombre entier")

    if not float(max_quota).is_integer():
        raise ValueError("max_quota doit être un nombre entier")

    approved = int(approved_units)
    quota = int(max_quota)

    account = w3.eth.account.from_key(private_key)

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

    # IDEMPOTENT BLOCKCHAIN SETTLEMENT
    # Reutilise le reglement existant si ce thread a deja ete ancre.
    commitment_bytes = Web3.to_bytes(hexstr=commitment_hash)
    existing_settlement = contract.functions.settlements(
        commitment_bytes
    ).call()

    if existing_settlement[5] != 0:
        existing_events = contract.events.SettlementAnchored().get_logs(
            from_block=0,
            argument_filters={"zkCommitmentHash": commitment_bytes},
        )

        if not existing_events:
            raise RuntimeError(
                "Engagement deja present, mais evenement blockchain introuvable."
            )

        existing_event = existing_events[-1]

        return {
            "zk_commitment_hash": commitment_hash,
            "tx_hash": existing_event["transactionHash"].hex(),
            "block_number": existing_event["blockNumber"],
            "network": f"Foundry-Anvil-Live (ChainID {w3.eth.chain_id})",
            "simulated": False,
            "status": 1,
            "contract_address": contract_address,
            "idempotent_reuse": True,
            "public_inputs": {
                "governorate": governorate,
                "approved_units": approved,
                "max_quota": quota,
                "range_proof_valid": approved <= quota,
            },
        }

    function_call = contract.functions.anchorZKSettlement(
        commitment_bytes,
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

    signed_tx = account.sign_transaction(transaction)

    tx_hash = w3.eth.send_raw_transaction(
        signed_tx.raw_transaction
    )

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
