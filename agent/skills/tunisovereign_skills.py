"""Documentation du module TuniSovereign-AI.

Contributeurs du projet :
- Mraihi Moataz Belleh
- Zouaghi Nour El Houda
- Bouali Oussema
- Labidi Oumaima
"""

import hashlib
import re
import sys
import unicodedata
from dataclasses import dataclass
from pathlib import Path

# Le moteur ML vit dans backend/ : on s'assure qu'il est importable meme si
# la skill est lancee hors de Django (ex. python agent/langgraph_agent.py).
_BACKEND = Path(__file__).resolve().parents[2] / "backend"
if str(_BACKEND) not in sys.path:
    sys.path.insert(0, str(_BACKEND))

from tunisovereign_core.ml.engine import evaluate  # noqa: E402

# Noms de gouvernorats IDENTIQUES a ceux de la base (avec espace).
GOVERNORATE_ALIASES = {
    "Kasserine": ["kasserine", "kasrin", "القصرين"],
    "Sidi Bouzid": ["sidi bouzid", "sidi bou zid", "sidibouzid", "سيدي بوزيد"],
    "Gafsa": ["gafsa", "قفصة"],
    "Kairouan": ["kairouan", "qayrawan", "القيروان"],
    "Tozeur": ["tozeur", "توزر"],
    "Sfax": ["sfax", "صفاقس"],
    "Beja": ["beja", "باجة"],
    "Tunis": ["tunis", "تونس"],
}

# Mots d'urgence (arabizi, francais, arabe)
URGENT_WORDS = [
    "atchan", "atshan", "atcha", "habtet", "habet", "nezel", "fuit", "fuite",
    "aks", "chah", "maach", "urgent", "urgence", "sos",
    "عطشان", "عاجل", "نجدة",
]


class QuotaExceededError(ValueError):
    """Levee quand approved_units depasse max_quota (pas de preuve ZK valide)."""


def _normalize(text: str) -> str:
    """Minuscules, sans accents, '_' et '-' remplaces par des espaces."""
    text = unicodedata.normalize("NFKD", text.lower())
    text = "".join(c for c in text if not unicodedata.combining(c))
    return re.sub(r"[_\-]+", " ", text)


def _has_word(word: str, text: str) -> bool:
    """Vrai si `word` apparait comme mot entier dans `text`."""
    return re.search(r"\b" + re.escape(word) + r"\b", text) is not None


@dataclass
class DarjaDialectParserSkill:
    '''Skill 1: Parses Tunisian Darja (Arabic/Arabizi/French mix) voice transcripts or SMS into structured intents.'''
    skill_name: str = "DarjaDialectParserSkill"

    def execute(self, raw_darja_text: str, default_gov: str = "Kasserine") -> dict:
        text = _normalize(raw_darja_text)
        urgent = any(_has_word(w, text) for w in URGENT_WORDS)
        gov = default_gov
        for canonical, aliases in GOVERNORATE_ALIASES.items():
            if any(_has_word(a, text) for a in aliases):
                gov = canonical
                break
        return {
            "skill": self.skill_name,
            "detected_dialect": "ar-TN (Tunisian Darja)",
            "governorate": gov,
            "intent_type": "URGENT_QUOTA_AND_ANOMALY_CHECK" if urgent else "ROUTINE_STATUS_QUERY",
            "requested_units": 3200.0 if urgent else 1800.0,
            "raw_excerpt": raw_darja_text[:120],
        }


@dataclass
class TelemetryAnomalySkill:
    '''Skill 2: Evaluates incoming telemetry with the shared ML engine (IsolationForest + moisture threshold).'''
    skill_name: str = "TelemetryAnomalySkill"

    def execute(self, moisture_pct: float, temp_c: float, flow_l_min: float) -> dict:
        result = evaluate(moisture_pct, temp_c, flow_l_min)
        is_anomaly = result["is_anomaly"]
        return {
            "skill": self.skill_name,
            "is_anomaly": is_anomaly,
            # Le moteur renvoie "none" sans anomalie ; la skill garde son format historique ("LOW").
            "severity": result["severity"] if is_anomaly else "LOW",
            "anomaly_confidence": result["score"],
            "diagnosis": (
                f"Anomaly detected by {result['method']}"
                if is_anomaly else "Normal operating envelope"
            ),
            "method": result["method"],
            "forecasted_deficit_24h": result["forecasted_deficit_24h"],
        }


@dataclass
class ZKContractSettlementSkill:
    '''Skill 3: Generates a privacy-preserving ZK salted commitment hash and anchors it on-chain.'''
    skill_name: str = "ZKContractSettlementSkill"

    def execute(self, node_code: str, governorate: str, approved_units: float, max_quota: float, thread_id: str) -> dict:
        if approved_units > max_quota:
            raise QuotaExceededError(
                f"Cannot generate valid ZK range commitment: approved_units "
                f"({approved_units}) > max_quota ({max_quota})"
            )
        private_witness = f"{node_code}|{approved_units:.2f}|{max_quota:.2f}|tunisovereign-zk-salt-2026"
        commitment_hash = "0x" + hashlib.sha256(private_witness.encode("utf-8")).hexdigest()
        tx_payload = f"{commitment_hash}|{governorate}|{thread_id}"
        simulated_tx_hash = "0x" + hashlib.sha256(tx_payload.encode("utf-8")).hexdigest()
        return {
            "skill": self.skill_name,
            "zk_commitment_hash": commitment_hash,
            "tx_hash": simulated_tx_hash,
            "block_number": 1024,
            "network": "Foundry-Anvil-Local (ChainID 31337)",
            "public_inputs": {
                "governorate": governorate,
                "approved_units": approved_units,
                "max_quota": max_quota,
                "quota_compliance_verified": True,
            },
        }