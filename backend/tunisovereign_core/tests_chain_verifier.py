"""Tests du verificateur on-chain, avec une fausse blockchain (aucun Anvil requis).

Contributeurs du projet :
- Mraihi Moataz Belleh
- Zouaghi Nour El Houda
- Bouali Oussema
- Labidi Oumaima
"""
import os
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch

from django.test import SimpleTestCase

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from contracts.chain_verifier import verify_settlement_on_chain  # noqa: E402

COMMITMENT = "0x" + "ab" * 32
CONTRACT = "0x5FbDB2315678afecb367f032d93F642f64180aa3"
VERIFIER = "0xf39Fd6e51aad88F6F4ce6aB8827279cffFb92266"
EXPECTED = {"governorate": "Kasserine", "approved_units": 3705.0, "max_quota": 4200.0}


def fake_chain(connected=True, code=b"\x60\x80", stored=None, tx_status=1, tx_found=True):
    """Fausse connexion Web3 : stored = tuple renvoye par settlements()."""
    if stored is None:
        stored = (bytes.fromhex("ab" * 32), "Kasserine", "thread-1", 3705, 4200, 1700000000, VERIFIER)
    w3 = MagicMock()
    w3.is_connected.return_value = connected
    w3.eth.get_code.return_value = code
    w3.eth.contract.return_value.functions.settlements.return_value.call.return_value = stored
    if tx_found:
        w3.eth.get_transaction_receipt.return_value = {"status": tx_status, "blockNumber": 7}
    else:
        w3.eth.get_transaction_receipt.side_effect = Exception("not found")
    return w3


def verify(w3, **kwargs):
    kwargs.setdefault("expected", EXPECTED)
    return verify_settlement_on_chain(COMMITMENT, tx_hash="0x" + "cd" * 32, w3=w3,
                                      contract_address=CONTRACT, **kwargs)


class ChainVerifierTests(SimpleTestCase):
    def test_matching_settlement_is_verified(self):
        result = verify(fake_chain())
        self.assertTrue(result["verified"])
        self.assertEqual(result["status"], "VERIFIED")
        self.assertEqual(result["on_chain"]["allocated_units"], 3705)
        self.assertEqual(result["on_chain"]["max_quota_units"], 4200)
        self.assertEqual(result["block_number"], 7)
        self.assertTrue(all(check["ok"] for check in result["checks"]))

    def test_commitment_never_anchored_is_not_found(self):
        stored = (bytes(32), "", "", 0, 0, 0, VERIFIER)  # valeurs par defaut d'un mapping vide
        result = verify(fake_chain(stored=stored))
        self.assertEqual(result["status"], "NOT_FOUND")
        self.assertFalse(result["verified"])

    def test_different_amount_is_a_mismatch(self):
        stored = (bytes.fromhex("ab" * 32), "Kasserine", "thread-1", 3000, 4200, 1700000000, VERIFIER)
        result = verify(fake_chain(stored=stored))
        self.assertEqual(result["status"], "MISMATCH")
        self.assertIn("Montant approuve identique au recu", result["reason"])

    def test_different_governorate_is_a_mismatch(self):
        result = verify(fake_chain(), expected=dict(EXPECTED, governorate="Gafsa"))
        self.assertEqual(result["status"], "MISMATCH")

    def test_failed_transaction_is_a_mismatch(self):
        result = verify(fake_chain(tx_status=0))
        self.assertEqual(result["status"], "MISMATCH")
        self.assertEqual(result["tx_status"], 0)

    def test_unknown_transaction_is_a_mismatch(self):
        result = verify(fake_chain(tx_found=False))
        self.assertEqual(result["status"], "MISMATCH")

    def test_offline_blockchain(self):
        result = verify(fake_chain(connected=False))
        self.assertEqual(result["status"], "OFFLINE")
        self.assertFalse(result["verified"])

    def test_no_contract_at_address(self):
        result = verify(fake_chain(code=b""))
        self.assertEqual(result["status"], "NOT_CONFIGURED")

    def test_missing_contract_address(self):
        with patch.dict(os.environ):
            os.environ.pop("CONTRACT_ADDRESS", None)
            result = verify_settlement_on_chain(COMMITMENT, w3=fake_chain())
        self.assertEqual(result["status"], "NOT_CONFIGURED")

    def test_invalid_commitment(self):
        for bad in ("not-hex", "0x1234", ""):
            result = verify_settlement_on_chain(bad, w3=fake_chain(), contract_address=CONTRACT)
            self.assertEqual(result["status"], "INVALID_INPUT", bad)

    def test_rpc_error_is_reported_not_raised(self):
        w3 = fake_chain()
        w3.eth.contract.return_value.functions.settlements.return_value.call.side_effect = Exception("rpc down")
        result = verify(w3)
        self.assertEqual(result["status"], "ERROR")
        self.assertIn("rpc down", result["reason"])
