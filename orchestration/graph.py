"""Graphe LangGraph : superviseur, 4 specialistes, porte d'approbation humaine.

Le graphe s'arrete toujours avant `approval_gate` : aucune ecriture ne part
sans un humain. La reprise se fait avec le meme thread_id, apres avoir pose
`approuve_par` et `approuve_role` dans l'etat.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Awaitable, Callable

from langgraph.graph import END, START, StateGraph

from agents.specialists import audit_risque, collecte_tri, imputation, validation_export
from orchestration.checkpointer import get_checkpointer
from orchestration.schemas import AgentName
from orchestration.state import LotState
from orchestration.supervisor import noeud_superviseur

ChargeurComptes = Callable[[Any], Awaitable[list[dict[str, Any]]]]
ChercheurDoublons = Callable[[Any, Any], Awaitable[list[dict[str, Any]]]]


@dataclass(frozen=True)
class Services:
    """Dependances externes des noeuds, remplacables dans les tests."""

    comptes: ChargeurComptes = imputation.charger_comptes
    doublons: ChercheurDoublons = audit_risque.chercher_doublons_outil


def routeur(state: LotState) -> str:
    """Lit la decision du superviseur. Sans decision, on prend la chaine complete."""
    if state.decision is None:
        return AgentName.COLLECTE_TRI.value
    return state.decision.next_agent.value


def noeud_approbation(state: LotState) -> dict:
    """Porte humaine : elle ne produit rien, elle constate qui a approuve."""
    return {"etape": 5}


def build_graph(checkpointer: Any | None = None, services: Services | None = None) -> Any:
    """Compile le graphe. L'interruption avant l'export est obligatoire."""
    dependances = services or Services()

    async def noeud_imputation(state: LotState) -> dict:
        return await imputation.noeud(state, chargeur=dependances.comptes)

    async def noeud_audit(state: LotState) -> dict:
        return await audit_risque.noeud(state, chercheur=dependances.doublons)

    graphe = StateGraph(LotState)
    graphe.add_node("supervisor", noeud_superviseur)
    graphe.add_node("collecte_tri", collecte_tri.noeud)
    graphe.add_node("imputation", noeud_imputation)
    graphe.add_node("audit_risque", noeud_audit)
    graphe.add_node("approval_gate", noeud_approbation)
    graphe.add_node("validation_export", validation_export.noeud)

    graphe.add_edge(START, "supervisor")
    graphe.add_conditional_edges(
        "supervisor",
        routeur,
        {
            AgentName.COLLECTE_TRI.value: "collecte_tri",
            AgentName.IMPUTATION.value: "imputation",
            AgentName.AUDIT_RISQUE.value: "audit_risque",
            AgentName.VALIDATION_EXPORT.value: "approval_gate",
            AgentName.FINISH.value: END,
        },
    )
    graphe.add_edge("collecte_tri", "imputation")
    graphe.add_edge("imputation", "audit_risque")
    graphe.add_edge("audit_risque", "approval_gate")
    graphe.add_edge("approval_gate", "validation_export")
    graphe.add_edge("validation_export", END)

    return graphe.compile(
        checkpointer=checkpointer or get_checkpointer(),
        interrupt_before=["approval_gate"],
    )
