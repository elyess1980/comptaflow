"""Agent Collecte et Tri : garder les pieces exploitables, isoler les autres.

Une piece illisible ou de confiance trop basse n'est pas supprimee : elle sort
de la chaine d'ecriture et recoit un rapport bloquant. Aucun montant n'est
invente pour la completer.
"""

from __future__ import annotations

from typing import Iterable

from governance.policies.loader import seuils
from orchestration.schemas import Constat, PieceExtraite, RapportRisque, Severite
from orchestration.state import LotState


def trier(
    pieces: Iterable[PieceExtraite], seuil: float | None = None
) -> tuple[list[PieceExtraite], list[PieceExtraite]]:
    """Renvoie (pieces gardees, pieces ecartees). Un meme piece_id n'entre qu'une fois."""
    limite = float(seuil if seuil is not None else seuils().get("confidence_piece", 0.60))
    gardees: list[PieceExtraite] = []
    ecartees: list[PieceExtraite] = []
    vus: set[str] = set()
    for piece in pieces:
        if piece.piece_id in vus:
            continue
        vus.add(piece.piece_id)
        if piece.non_lisible or piece.confidence < limite:
            ecartees.append(piece)
        else:
            gardees.append(piece)
    return gardees, ecartees


def rapport_pour(piece: PieceExtraite, limite: float) -> RapportRisque:
    """Rapport bloquant qui explique pourquoi la piece ne produit pas d'ecriture."""
    if piece.non_lisible:
        code, preuve = "PIECE_NON_LISIBLE", "texte absent : piece a traiter par un humain"
    else:
        code = "CONFIANCE_FAIBLE"
        preuve = f"confiance {piece.confidence:.2f} sous le seuil {limite:.2f}"
    return RapportRisque(
        piece_id=piece.piece_id,
        constats=[Constat(code=code, severite=Severite.BLOQUANT, preuve=preuve)],
        score_risque=1.0,
        action_recommandee="refuser",
    )


async def noeud(state: LotState) -> dict:
    """Noeud LangGraph : trie les pieces et ajoute ses rapports."""
    limite = float(seuils().get("confidence_piece", 0.60))
    gardees, ecartees = trier(state.pieces, limite)
    rapports = list(state.rapports) + [rapport_pour(p, limite) for p in ecartees]
    return {"pieces": gardees, "rapports": rapports, "etape": 2}
