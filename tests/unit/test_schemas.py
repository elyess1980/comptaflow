"""Preuves B-04 / B-05 : schemas stricts et coerents."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
from pydantic import ValidationError

from orchestration.schemas import (
    AgentName,
    EcritureProposee,
    LigneEcriture,
    PieceExtraite,
    RapportRisque,
    StrictModel,
    SupervisorDecision,
)
from orchestration.state import LotState, TurnResult


def ecriture_valide(**overrides: object) -> dict:
    base = {
        "piece_id": "p-1",
        "journal": "AC",
        "date_ecriture": date(2026, 1, 15),
        "lignes": [
            {"compte": "607000", "libelle": "Achats", "debit": Decimal("100.00")},
            {"compte": "401000", "libelle": "Fournisseur", "credit": Decimal("100.00")},
        ],
        "code_tva": "TVA20",
        "confidence": 0.92,
        "justification": "Facture fournisseur du 15/01, historique identique",
        "source_refs": ["piece:p-1", "histo:h-12"],
    }
    base.update(overrides)
    return base


def test_champ_inconnu_refuse() -> None:
    with pytest.raises(ValidationError):
        StrictModel.model_validate({"champ_en_trop": 1})


def test_piece_avec_champ_en_trop_refusee() -> None:
    with pytest.raises(ValidationError):
        PieceExtraite.model_validate(
            {
                "piece_id": "p-1",
                "type": "facture_achat",
                "confidence": 0.9,
                "client_id": "triche",
            }
        )


def test_piece_valide_acceptee() -> None:
    piece = PieceExtraite.model_validate(
        {"piece_id": "p-1", "type": "facture_achat", "confidence": 0.9, "montant_ht": "100.00"}
    )
    assert piece.devise == "EUR"
    assert piece.non_lisible is False


def test_ecriture_equilibree_acceptee() -> None:
    ecriture = EcritureProposee.model_validate(ecriture_valide())
    assert len(ecriture.lignes) == 2


def test_ecriture_desequilibree_refusee() -> None:
    lignes = [
        {"compte": "607000", "libelle": "Achats", "debit": Decimal("100.00")},
        {"compte": "401000", "libelle": "Fournisseur", "credit": Decimal("99.00")},
    ]
    with pytest.raises(ValidationError, match="desequilibree"):
        EcritureProposee.model_validate(ecriture_valide(lignes=lignes))


def test_ligne_avec_debit_et_credit_refusee() -> None:
    with pytest.raises(ValidationError):
        LigneEcriture.model_validate(
            {"compte": "607000", "libelle": "x", "debit": "10.00", "credit": "10.00"}
        )


def test_compte_non_numerique_refuse() -> None:
    with pytest.raises(ValidationError):
        LigneEcriture.model_validate({"compte": "6070AB", "libelle": "x", "debit": "10.00"})


def test_ecriture_sans_source_refusee() -> None:
    with pytest.raises(ValidationError):
        EcritureProposee.model_validate(ecriture_valide(source_refs=[]))


def test_superviseur_ne_peut_pas_repondre() -> None:
    decision = SupervisorDecision.model_validate(
        {"intent": "imputer", "next_agent": "imputation", "reason": "piece classée"}
    )
    assert decision.next_agent is AgentName.IMPUTATION
    with pytest.raises(ValidationError):
        SupervisorDecision.model_validate(
            {"intent": "imputer", "next_agent": "reponse_directe", "reason": "x"}
        )


def test_rapport_risque_borne() -> None:
    rapport = RapportRisque.model_validate(
        {"piece_id": "p-1", "score_risque": 0.4, "action_recommandee": "valider"}
    )
    assert rapport.constats == []
    with pytest.raises(ValidationError):
        RapportRisque.model_validate(
            {"piece_id": "p-1", "score_risque": 1.4, "action_recommandee": "valider"}
        )


def test_lot_state_ids_obligatoires() -> None:
    etat = LotState.model_validate({"lot_id": "l-1", "user_id": "u-1", "client_id": "c-1"})
    assert etat.etape == 0
    with pytest.raises(ValidationError):
        LotState.model_validate({"lot_id": "l-1", "user_id": "u-1"})


def test_turn_result_note_erreur_optionnelle() -> None:
    res = TurnResult.model_validate({"status": "erreur", "correlation_id": "corr-12345678"})
    assert res.error_note is None
