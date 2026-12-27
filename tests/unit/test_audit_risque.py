"""Tests unitaires de l'agent Audit et Risque (règles R-03, R-08, R-09).

Aucune base de données, aucun appel réseau : les seuils viennent de rules.yaml.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from agents.specialists.audit_risque import auditer
from orchestration.schemas import (
    EcritureProposee,
    LigneEcriture,
    PieceExtraite,
    RapportRisque,
    TypePiece,
)


def piece(**remplacements: object) -> PieceExtraite:
    valeurs: dict[str, object] = {
        "piece_id": "P-001",
        "type": TypePiece.FACTURE_ACHAT,
        "fournisseur": "Fournisseur Demo",
        "date_piece": date(2026, 12, 10),
        "montant_ht": Decimal("100.00"),
        "montant_tva": Decimal("20.00"),
        "montant_ttc": Decimal("120.00"),
        "numero_piece": "F-2026-014",
        "confidence": 0.95,
    }
    valeurs.update(remplacements)
    return PieceExtraite(**valeurs)


def ecriture() -> EcritureProposee:
    return EcritureProposee(
        piece_id="P-001",
        journal="AC",
        date_ecriture=date(2026, 12, 10),
        lignes=[
            LigneEcriture(compte="606000", libelle="Achat", debit=Decimal("100.00")),
            LigneEcriture(compte="445660", libelle="TVA deductible", debit=Decimal("20.00")),
            LigneEcriture(compte="401000", libelle="Fournisseur", credit=Decimal("120.00")),
        ],
        code_tva="TVA20",
        confidence=0.95,
        justification="Achat de test",
        source_refs=["P-001"],
    )


def codes(rapport: RapportRisque) -> set[str]:
    return {constat.code for constat in rapport.constats}


def test_R08_ecart_tva_dans_la_tolerance_aucun_constat() -> None:
    rapport = auditer(ecriture(), piece(montant_ttc=Decimal("120.02")), [])
    assert "TVA_INCOHERENTE" not in codes(rapport)
    assert rapport.action_recommandee == "auto"


def test_R08_ecart_tva_au_dela_de_la_tolerance_signale() -> None:
    rapport = auditer(ecriture(), piece(montant_ttc=Decimal("120.05")), [])
    assert "TVA_INCOHERENTE" in codes(rapport)
    preuve = next(c.preuve for c in rapport.constats if c.code == "TVA_INCOHERENTE")
    assert "-0.05" in preuve
    assert rapport.action_recommandee == "valider"


def test_R03_confiance_faible_demande_validation_humaine() -> None:
    rapport = auditer(ecriture(), piece(confidence=0.50), [])
    assert "CONFIANCE_FAIBLE" in codes(rapport)
    assert rapport.action_recommandee == "valider"


def test_R09_doublon_bloquant_refuse() -> None:
    rapport = auditer(ecriture(), piece(), [{"preuve": "facture F-2026-014 a 2 jours"}])
    assert "DOUBLON_SUSPECT" in codes(rapport)
    assert rapport.action_recommandee == "refuser"
