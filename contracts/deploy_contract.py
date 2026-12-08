"""Documentation du module TuniSovereign-AI.

Contributeurs du projet :
- Mraihi Moataz Belleh
- Zouaghi Nour El Houda
- Bouali Oussema
- Labidi Oumaima
"""

import argparse
import os
import re
import time
from pathlib import Path

from dotenv import load_dotenv
from solcx import compile_source, get_installed_solc_versions, install_solc, set_solc_version
from web3 import Web3


ROOT = Path(__file__).resolve().parents[1]
ENV_FILE = ROOT / ".env"
CONTRACT_FILE = ROOT / "contracts" / "TuniSovereignLedger.sol"
SOLC_VERSION = "0.8.20"


def connect_to_anvil(rpc_url: str, timeout: int = 90) -> Web3:
    w3 = Web3(Web3.HTTPProvider(rpc_url, request_kwargs={"timeout": 5}))
    deadline = time.monotonic() + timeout

    while time.monotonic() < deadline:
        try:
            if w3.is_connected() and w3.eth.chain_id == 31337:
                return w3
        except Exception:
            pass

        print("En attente d'Anvil...", flush=True)
        time.sleep(2)

    raise RuntimeError(f"Anvil indisponible sur {rpc_url} après {timeout} secondes")


def ensure_solc():
    installed = {str(version) for version in get_installed_solc_versions()}

    if SOLC_VERSION not in installed:
        print(f"Installation de Solidity {SOLC_VERSION}...", flush=True)
        install_solc(SOLC_VERSION)

    set_solc_version(SOLC_VERSION)


def save_address(address: str, address_file: str | None):
    if address_file:
        destination = Path(address_file)
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(f"CONTRACT_ADDRESS={address}\n", encoding="utf-8")
        print(f"Adresse écrite dans {destination}", flush=True)
        return

    env_text = ENV_FILE.read_text(encoding="utf-8") if ENV_FILE.exists() else ""

    if re.search(r"(?m)^CONTRACT_ADDRESS=", env_text):
        env_text = re.sub(
            r"(?m)^CONTRACT_ADDRESS=.*$",
            f"CONTRACT_ADDRESS={address}",
            env_text,
        )
    else:
        env_text += f"\nCONTRACT_ADDRESS={address}\n"

    ENV_FILE.write_text(env_text, encoding="utf-8")
    print(".env mis à jour.", flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--address-file", default=None)
    args = parser.parse_args()

    load_dotenv(dotenv_path=ENV_FILE, override=False)

    rpc_url = os.getenv("WEB3_RPC_URL", "http://127.0.0.1:8545")
    private_key = os.getenv("AGENT_PRIVATE_KEY")

    if not private_key:
        raise RuntimeError("AGENT_PRIVATE_KEY absent de l'environnement")

    w3 = connect_to_anvil(rpc_url)
    account = w3.eth.account.from_key(private_key)

    print("Compte deployeur :", account.address, flush=True)
    print("Chain ID :", w3.eth.chain_id, flush=True)

    current_address = os.getenv("CONTRACT_ADDRESS")

    if current_address and Web3.is_address(current_address):
        checksum_address = Web3.to_checksum_address(current_address)

        if w3.eth.get_code(checksum_address) and not args.force:
            print("Contrat déjà déployé :", checksum_address, flush=True)
            save_address(checksum_address, args.address_file)
            return

    ensure_solc()
    source = CONTRACT_FILE.read_text(encoding="utf-8")

    compiled = compile_source(source, output_values=["abi", "bin"])
    contract_data = next(iter(compiled.values()))

    contract_factory = w3.eth.contract(
        abi=contract_data["abi"],
        bytecode=contract_data["bin"],
    )

    transaction = contract_factory.constructor().build_transaction({
        "from": account.address,
        "nonce": w3.eth.get_transaction_count(account.address),
        "chainId": w3.eth.chain_id,
        "gas": 3_000_000,
        "gasPrice": w3.eth.gas_price,
    })

    signed = account.sign_transaction(transaction)
    tx_hash = w3.eth.send_raw_transaction(signed.raw_transaction)
    print("Transaction envoyée :", tx_hash.hex(), flush=True)

    receipt = w3.eth.wait_for_transaction_receipt(tx_hash)

    if receipt.status != 1 or not receipt.contractAddress:
        raise RuntimeError("Échec du déploiement du contrat")

    address = Web3.to_checksum_address(receipt.contractAddress)

    if not w3.eth.get_code(address):
        raise RuntimeError("Aucun bytecode trouvé à l'adresse déployée")

    save_address(address, args.address_file)

    print("\n=== DEPLOIEMENT REUSSI ===", flush=True)
    print("Adresse :", address, flush=True)
    print("Transaction :", tx_hash.hex(), flush=True)
    print("Bloc :", receipt.blockNumber, flush=True)
    print("Gas utilisé :", receipt.gasUsed, flush=True)


if __name__ == "__main__":
    main()
