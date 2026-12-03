import argparse
import os
import re
from pathlib import Path

from dotenv import load_dotenv
from solcx import compile_source, set_solc_version
from web3 import Web3


ROOT = Path(__file__).resolve().parents[1]
ENV_FILE = ROOT / ".env"
CONTRACT_FILE = ROOT / "contracts" / "TuniSovereignLedger.sol"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--force",
        action="store_true",
        help="Redéployer même si un contrat existe déjà",
    )
    args = parser.parse_args()

    load_dotenv(dotenv_path=ENV_FILE, override=True)

    rpc_url = os.getenv("WEB3_RPC_URL", "http://127.0.0.1:8545")
    private_key = os.getenv("AGENT_PRIVATE_KEY")

    if not private_key:
        raise RuntimeError("AGENT_PRIVATE_KEY absent du fichier .env")

    w3 = Web3(Web3.HTTPProvider(rpc_url))

    if not w3.is_connected():
        raise RuntimeError("Impossible de se connecter au réseau blockchain")

    if w3.eth.chain_id != 31337:
        raise RuntimeError("Ce script est prévu pour Anvil (Chain ID 31337)")

    account = w3.eth.account.from_key(private_key)
    print("Compte deployeur :", account.address)
    print("Chain ID :", w3.eth.chain_id)

    # Éviter un déploiement inutile si le contrat existe déjà
    current_address = os.getenv("CONTRACT_ADDRESS")

    if current_address and Web3.is_address(current_address):
        checksum_address = Web3.to_checksum_address(current_address)

        if w3.eth.get_code(checksum_address) and not args.force:
            print("\nContrat déjà déployé :", checksum_address)
            print("Aucun nouveau déploiement effectué.")
            print("Utiliser --force pour redéployer.")
            return

    # Compiler le contrat
    set_solc_version("0.8.20")
    source = CONTRACT_FILE.read_text(encoding="utf-8")

    compiled = compile_source(
        source,
        output_values=["abi", "bin"],
    )

    contract_data = next(iter(compiled.values()))

    Contract = w3.eth.contract(
        abi=contract_data["abi"],
        bytecode=contract_data["bin"],
    )

    # Construire et envoyer la transaction
    transaction = Contract.constructor().build_transaction({
        "from": account.address,
        "nonce": w3.eth.get_transaction_count(account.address),
        "chainId": w3.eth.chain_id,
        "gas": 3_000_000,
        "gasPrice": w3.eth.gas_price,
    })

    signed = account.sign_transaction(transaction)
    tx_hash = w3.eth.send_raw_transaction(signed.raw_transaction)

    print("Transaction envoyée :", tx_hash.hex())

    receipt = w3.eth.wait_for_transaction_receipt(tx_hash)

    if receipt.status != 1:
        raise RuntimeError("Échec du déploiement du contrat")

    address = receipt.contractAddress

    if not w3.eth.get_code(address):
        raise RuntimeError("Aucun bytecode trouvé à l'adresse déployée")

    # Mettre à jour CONTRACT_ADDRESS dans .env
    env_text = ENV_FILE.read_text(encoding="utf-8")

    if re.search(r"(?m)^CONTRACT_ADDRESS=", env_text):
        env_text = re.sub(
            r"(?m)^CONTRACT_ADDRESS=.*$",
            f"CONTRACT_ADDRESS={address}",
            env_text,
        )
    else:
        env_text += f"\nCONTRACT_ADDRESS={address}\n"

    ENV_FILE.write_text(env_text, encoding="utf-8")

    print("\n=== DEPLOIEMENT REUSSI ===")
    print("Adresse :", address)
    print("Transaction :", tx_hash.hex())
    print("Bloc :", receipt.blockNumber)
    print("Gas utilisé :", receipt.gasUsed)
    print("Statut :", receipt.status)
    print(".env mis à jour.")


if __name__ == "__main__":
    main()
