
"""Documentation du module TuniSovereign-AI.

Contributeurs du projet :
- Mraihi Moataz Belleh
- Zouaghi Nour El Houda
- Bouali Oussema
- Labidi Oumaima
"""

import os
import uuid
from pathlib import Path

import pytest
from dotenv import load_dotenv
from web3 import Web3
from solcx import compile_source, set_solc_version

from contracts.web3_zk_client import (
    build_zk_salted_commitment,
    verify_zk_commitment,
)


PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(PROJECT_ROOT / ".env")


def test_commitment_is_deterministic():
    first = build_zk_salted_commitment(
        "NODE-01", 100, 200, "thread-001"
    )
    second = build_zk_salted_commitment(
        "NODE-01", 100, 200, "thread-001"
    )
    assert first == second


def test_different_threads_produce_different_commitments():
    first = build_zk_salted_commitment(
        "NODE-01", 100, 200, "thread-001"
    )
    second = build_zk_salted_commitment(
        "NODE-01", 100, 200, "thread-002"
    )
    assert first != second


def test_commitment_verification():
    commitment = build_zk_salted_commitment(
        "NODE-01", 100, 200, "thread-001"
    )

    assert verify_zk_commitment(
        commitment, "NODE-01", 100, 200, "thread-001"
    )
    assert not verify_zk_commitment(
        commitment, "NODE-01", 100, 200, "thread-002"
    )


def test_quota_overflow_rejected_before_transaction():
    with pytest.raises(ValueError):
        build_zk_salted_commitment(
            "NODE-01", 250, 200, "thread-overflow"
        )


@pytest.fixture
def anvil_contract():
    rpc = os.getenv("WEB3_RPC_URL", "http://127.0.0.1:8545")
    w3 = Web3(Web3.HTTPProvider(rpc))

    if not w3.is_connected():
        pytest.skip("Anvil non disponible")

    if w3.eth.chain_id != 31337:
        pytest.skip("Le rÃƒÂ©seau connectÃƒÂ© n'est pas Anvil")

    address = os.getenv("CONTRACT_ADDRESS")
    private_key = os.getenv("AGENT_PRIVATE_KEY")

    if not address or not private_key:
        pytest.skip("Configuration Anvil absente du .env")

    account = w3.eth.account.from_key(private_key)
    address = Web3.to_checksum_address(address)

    if not w3.eth.get_code(address):
        pytest.skip("Smart contract non dÃƒÂ©ployÃƒÂ©")

    set_solc_version("0.8.20")
    source = (
        PROJECT_ROOT / "contracts" / "TuniSovereignLedger.sol"
    ).read_text(encoding="utf-8")

    compiled = compile_source(source, output_values=["abi"])
    abi = next(iter(compiled.values()))["abi"]

    contract = w3.eth.contract(address=address, abi=abi)

    return w3, account, contract


def send_settlement(w3, account, contract, commitment, approved, quota):
    tx = contract.functions.anchorZKSettlement(
        Web3.to_bytes(hexstr=commitment),
        "Kasserine",
        "pytest-thread",
        approved,
        quota,
    ).build_transaction({
        "from": account.address,
        "nonce": w3.eth.get_transaction_count(account.address),
        "chainId": w3.eth.chain_id,
        "gas": 500000,
        "gasPrice": w3.eth.gas_price,
    })

    signed = account.sign_transaction(tx)
    tx_hash = w3.eth.send_raw_transaction(signed.raw_transaction)

    return w3.eth.wait_for_transaction_receipt(tx_hash)


def test_smart_contract_rejects_quota_overflow(anvil_contract):
    w3, account, contract = anvil_contract

    thread_id = f"pytest-quota-{uuid.uuid4().hex}"
    commitment = "0x" + uuid.uuid4().hex + uuid.uuid4().hex

    with pytest.raises(Exception):
        contract.functions.anchorZKSettlement(
            Web3.to_bytes(hexstr=commitment),
            "Kasserine",
            thread_id,
            250,
            200,
        ).call({"from": account.address})


def test_smart_contract_rejects_replay(anvil_contract):
    w3, account, contract = anvil_contract

    thread_id = f"pytest-replay-{uuid.uuid4().hex}"
    commitment = build_zk_salted_commitment(
        "NODE-REPLAY", 100, 200, thread_id
    )

    receipt = send_settlement(
        w3, account, contract, commitment, 100, 200
    )
    assert receipt.status == 1

    with pytest.raises(Exception):
        contract.functions.anchorZKSettlement(
            Web3.to_bytes(hexstr=commitment),
            "Kasserine",
            thread_id,
            100,
            200,
        ).call({"from": account.address})
