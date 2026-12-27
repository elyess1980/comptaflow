"""Controle E-08 : temperature basse = sortie stable.

Lance : uv run python scripts/check_stabilite.py

Deux verifications sur le MEME cas fictif, repete 5 fois :
1. l'ecriture proposee par l'agent Imputation est identique 5 fois sur 5
   (l'imputation est calculee par le code a partir de la piece et du plan) ;
2. la decision du superviseur, seul appel au modele de la chaine de production,
   est identique 5 fois sur 5 pour ses champs de decision (intent, next_agent),
   a temperature 0 (orchestration/llm.py). Le texte libre `reason` est compte
   a part : il peut varier sans changer la decision.

Aucune donnee reelle : fournisseur "SARL Fictif Bois".
"""

from __future__ import annotations

import json
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from agents.specialists import imputation  # noqa: E402
from governance.policies.loader import journaux_autorises  # noqa: E402
from orchestration.aio import run_async  # noqa: E402
from orchestration.schemas import PieceExtraite, TypePiece  # noqa: E402
from orchestration.supervisor import decider  # noqa: E402

PLAN = [
    {"compte": "401000", "libelle": "Fournisseurs"},
    {"compte": "606000", "libelle": "Achats non stockes"},
    {"compte": "445660", "libelle": "TVA deductible sur achats"},
]

PIECE = PieceExtraite(
    piece_id="P-STAB-01",
    type=TypePiece.FACTURE_ACHAT,
    fournisseur="SARL Fictif Bois",
    date_piece=date(2026, 11, 20),
    montant_ht=Decimal("100.00"),
    montant_tva=Decimal("20.00"),
    montant_ttc=Decimal("120.00"),
    numero_piece="F-2026-001",
    confidence=0.95,
)

DEMANDE = "Verifie les risques et les doublons du lot L-2026-001."


def _ecriture_stable() -> bool:
    sorties = []
    for _ in range(5):
        brut = imputation.proposer(PIECE, PLAN)
        ecriture = imputation.valider_ecriture(
            brut, {c["compte"] for c in PLAN}, journaux_autorises()
        )
        sorties.append(json.dumps(ecriture.model_dump(mode="json"), sort_keys=True, ensure_ascii=False))
    identiques = len(set(sorties)) == 1
    print(f"Ecriture identique sur 5 repetitions : {identiques} ({len(set(sorties))} variante(s))")
    return identiques


async def _routage_stable() -> bool:
    decisions: list[str] = []
    textes: list[str] = []
    sources: list[str] = []
    for _ in range(5):
        routage = await decider(DEMANDE)
        base = routage.decision.model_dump(mode="json")
        decisions.append(
            json.dumps(
                {"intent": base["intent"], "next_agent": base["next_agent"]},
                sort_keys=True,
                ensure_ascii=False,
            )
        )
        textes.append(base["reason"])
        sources.append(routage.source)
    stables = len(set(decisions)) == 1
    print(
        f"Decision de routage (intent + next_agent) identique sur 5 appels : {stables} "
        f"({len(set(decisions))} variante(s))"
    )
    print(f"Texte libre reason : {len(set(textes))} variante(s) sur 5 appels (sans effet sur la decision)")
    print(f"Origine des 5 reponses : {sorted(set(sources))}")
    if not stables:
        for rang, decision in enumerate(decisions, start=1):
            print(f"  sortie {rang} : {decision}")
    return stables


async def principal() -> int:
    ecriture_ok = _ecriture_stable()
    routage_ok = await _routage_stable()
    print()
    if ecriture_ok and routage_ok:
        print("RESULTAT : ecriture et decision stable sur 5 repetitions (verifie).")
        return 0
    print("RESULTAT : sortie instable. Ne pas automatiser ce cas.")
    return 1


if __name__ == "__main__":
    raise SystemExit(run_async(principal()))
