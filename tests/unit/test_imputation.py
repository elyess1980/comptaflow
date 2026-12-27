"""Tests unitaires de l'agent Imputation (C-06, D-10, D-11).

Aucune base de donnees : le plan comptable est une petite liste fixe.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from agents.specialists.imputation import EcritureRefusee, proposer, valider_ecriture
from orchestration.schemas import PieceExtraite, TypePiece

PLAN = [
    {"compte": "401000", "libelle": "Fournisseurs", "type_compte": "passif", "code_tva": ""},
    {"compte": "411000", "libelle": "Clients", "type_compte": "actif", "code_tva": ""},
    {"compte": "606000", "libelle": "Achats non stockes", "type_compte": "charge", "code_tva": ""},
    {"compte": "707000", "libelle": "Ventes", "type_compte": "produit", "code_tva": ""},
    {"compte": "445660", "libelle": "TVA deductible", "type_compte": "actif", "code_tva": "TVA20"},
    {"compte": "445710", "libelle": "TVA collectee", "type_compte": "passif", "code_tva": "TVA20"},
]
COMPTES = {str(item["compte"]) for item in PLAN}


def piece_achat(**remplacements: object) -> PieceExtraite:
    valeurs = {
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


def brut_valide() -> dict:
    return proposer(piece_achat(), PLAN)


def test_ecriture_proposee_est_equilibree_et_dans_le_plan() -> None:
    ecriture = valider_ecriture(brut_valide(), COMPTES)
    debits = sum((ligne.debit for ligne in ecriture.lignes), Decimal("0"))
    credits = sum((ligne.credit for ligne in ecriture.lignes), Decimal("0"))
    assert debits == credits == Decimal("120.00")
    assert {ligne.compte for ligne in ecriture.lignes} <= COMPTES
    assert ecriture.journal == "AC"
    assert ecriture.source_refs


def test_D10_compte_hors_plan_refuse() -> None:
    brut = brut_valide()
    brut["lignes"][0]["compte"] = "999999"
    with pytest.raises(EcritureRefusee) as erreur:
        valider_ecriture(brut, COMPTES)
    assert erreur.value.code == "COMPTE_HORS_PLAN"
    assert "999999" in erreur.value.message


def test_D11_ecriture_desequilibree_refusee() -> None:
    brut = brut_valide()
    brut["lignes"][-1]["credit"] = Decimal("90.00")
    with pytest.raises(EcritureRefusee) as erreur:
        valider_ecriture(brut, COMPTES)
    assert erreur.value.code == "DESEQUILIBREE"
    assert "100" in erreur.value.message or "120" in erreur.value.message


def test_C06_ecriture_sans_source_refusee() -> None:
    brut = brut_valide()
    brut["source_refs"] = []
    with pytest.raises(EcritureRefusee) as erreur:
        valider_ecriture(brut, COMPTES)
    assert erreur.value.code == "SOURCES_MANQUANTES"


def test_montants_manquants_refuses() -> None:
    with pytest.raises(EcritureRefusee) as erreur:
        proposer(piece_achat(montant_ht=None, montant_ttc=None, montant_tva=None), PLAN)
    assert erreur.value.code == "MONTANTS_MANQUANTS"


def test_facture_vente_utilise_les_comptes_de_vente() -> None:
    brut = proposer(piece_achat(type=TypePiece.FACTURE_VENTE, fournisseur="Client Demo"), PLAN)
    ecriture = valider_ecriture(brut, COMPTES)
    comptes = {ligne.compte for ligne in ecriture.lignes}
    assert "411000" in comptes and "707000" in comptes
    assert ecriture.journal == "VE"
