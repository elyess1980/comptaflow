"""Tests du superviseur (F-01, E-02, B-09).

Le repli par mots-cles est teste hors ligne. Le modele est teste par
scripts/check_supervisor.py, qui appelle vraiment l'API.
"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from orchestration.schemas import AgentName, SupervisorDecision
from orchestration.supervisor import router_par_mots, version_prompt
from prompts.library import PROMPTS, charger

CAS: tuple[tuple[str, AgentName], ...] = (
    ("Depose ces trois factures dans le dossier du client.", AgentName.COLLECTE_TRI),
    ("Impute la facture F-2026-014 sur le bon compte.", AgentName.IMPUTATION),
    ("Verifie les risques et les doublons du lot L-2026-001.", AgentName.AUDIT_RISQUE),
    ("Prepare l'export CSV et fais valider le lot.", AgentName.VALIDATION_EXPORT),
    ("Bonjour, comment fonctionne l'outil ?", AgentName.FINISH),
)


@pytest.mark.parametrize(("demande", "attendu"), CAS)
def test_repli_route_les_5_intentions(demande: str, attendu: AgentName) -> None:
    decision = router_par_mots(demande)
    assert decision.next_agent is attendu
    assert decision.reason


def test_E02_sortie_du_superviseur_est_un_routage_seulement() -> None:
    decision = router_par_mots("Impute la facture F-2026-014.")
    assert set(decision.model_dump()) == {"intent", "next_agent", "reason"}
    # Aucun montant, aucun compte, aucune ecriture dans la sortie.
    assert not any(caractere.isdigit() for caractere in decision.reason)


def test_B09_champ_inconnu_refuse() -> None:
    with pytest.raises(ValidationError):
        SupervisorDecision.model_validate(
            {
                "intent": "audit",
                "next_agent": "audit_risque",
                "reason": "un seul agent",
                "ecritures": [],
            }
        )
    with pytest.raises(ValidationError):
        SupervisorDecision.model_validate(
            {"intent": "audit", "next_agent": "agent_inconnu", "reason": "hors liste"}
        )


def test_prompts_versionnes_et_enveloppes() -> None:
    assert version_prompt().startswith("supervisor-")
    for nom in PROMPTS:
        texte = charger(nom)
        assert "<prompt version=" in texte
        assert "</prompt>" in texte


def test_decision_par_defaut_prend_la_chaine_complete() -> None:
    from orchestration.supervisor import decision_par_defaut

    assert decision_par_defaut().next_agent is AgentName.COLLECTE_TRI
