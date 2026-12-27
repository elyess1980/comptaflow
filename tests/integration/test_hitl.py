"""Test d'integration de la validation humaine (F-02, F-04).

Le graphe doit s'arreter avant approval_gate, garder son etat, puis reprendre
apres une approbation posee par le code. Aucun appel au modele, aucune base :
les services sont remplaces par des faux.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

from langgraph.checkpoint.memory import MemorySaver

from orchestration.graph import Services, build_graph
from orchestration.schemas import PaquetExport, PieceExtraite, StatutPaquet
from orchestration.state import LotState
from tools.definitions.build_export_csv import construire_csv

PLAN = [
    {"compte": "401000", "libelle": "Fournisseurs", "type_compte": "passif", "code_tva": ""},
    {"compte": "606000", "libelle": "Achats non stockes", "type_compte": "charge", "code_tva": ""},
    {"compte": "445660", "libelle": "TVA deductible", "type_compte": "actif", "code_tva": "TVA20"},
]


async def faux_comptes(contexte: Any) -> list[dict[str, Any]]:
    return PLAN


async def faux_doublons(piece: PieceExtraite, contexte: Any) -> list[dict[str, Any]]:
    return []


def nouveau_lot() -> LotState:
    return LotState(
        lot_id="LOT-HITL-1",
        user_id="USR-DEMO-COMPTA",
        client_id="CLI-DEMO-1",
        pieces=[
            PieceExtraite(
                piece_id="P-001",
                type="facture_achat",
                fournisseur="Fournisseur Demo",
                date_piece=date(2026, 12, 10),
                montant_ht=Decimal("100.00"),
                montant_tva=Decimal("20.00"),
                montant_ttc=Decimal("120.00"),
                numero_piece="F-2026-014",
                confidence=0.95,
            )
        ],
    )


def champ(etat: Any, nom: str) -> Any:
    return etat[nom] if isinstance(etat, dict) else getattr(etat, nom)


def graphe_de_test() -> Any:
    return build_graph(
        checkpointer=MemorySaver(),
        services=Services(comptes=faux_comptes, doublons=faux_doublons),
    )


async def test_F02_le_graphe_s_arrete_avant_l_approbation() -> None:
    graphe = graphe_de_test()
    config = {"configurable": {"thread_id": "LOT-HITL-1"}}
    await graphe.ainvoke(nouveau_lot().model_dump(), config)

    instantane = await graphe.aget_state(config)
    assert instantane.next == ("approval_gate",)
    assert champ(instantane.values, "paquet") is None
    assert len(champ(instantane.values, "ecritures")) == 1


async def test_F04_reprise_apres_approbation_produit_le_paquet() -> None:
    graphe = graphe_de_test()
    config = {"configurable": {"thread_id": "LOT-HITL-2"}}
    await graphe.ainvoke(nouveau_lot().model_dump(), config)
    await graphe.aupdate_state(
        config,
        {"approuve_par": "USR-DEMO-CHEF", "approuve_role": "reviewer"},
        as_node="audit_risque",
    )
    final = await graphe.ainvoke(None, config)

    paquet = PaquetExport.model_validate(champ(final, "paquet"))
    assert paquet.statut is StatutPaquet.APPROUVE
    assert len(paquet.ecritures_auto) == 1
    assert champ(final, "resultat").status == "ok"

    contenu, empreinte = construire_csv(paquet, champ(final, "approuve_par"))
    assert contenu.startswith("piece_id,journal")
    assert len(empreinte) == 64


async def test_approbation_avec_un_role_sans_droit_reste_en_attente() -> None:
    graphe = graphe_de_test()
    config = {"configurable": {"thread_id": "LOT-HITL-3"}}
    await graphe.ainvoke(nouveau_lot().model_dump(), config)
    await graphe.aupdate_state(
        config,
        {"approuve_par": "USR-DEMO-COMPTA", "approuve_role": "comptable"},
        as_node="audit_risque",
    )
    final = await graphe.ainvoke(None, config)

    paquet = PaquetExport.model_validate(champ(final, "paquet"))
    assert paquet.statut is StatutPaquet.BROUILLON
    assert champ(final, "resultat").status == "en_attente_validation"
