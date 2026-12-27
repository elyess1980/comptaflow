"""Agent Audit et Risque : chaque constat porte une preuve chiffree.

Le score de risque est calcule ici, a partir des seuils de rules.yaml.
Si la recherche de doublons n'est pas disponible, l'ecriture n'est jamais
declaree sure : elle passe en validation humaine.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any, Awaitable, Callable

from governance.policies.loader import seuils
from orchestration.schemas import Constat, EcritureProposee, PieceExtraite, RapportRisque, Severite
from orchestration.state import LotState
from tools.registry import ContexteOutil, appeler

ChercheurDoublons = Callable[[PieceExtraite, ContexteOutil], Awaitable[list[dict[str, Any]]]]


async def chercher_doublons_outil(
    piece: PieceExtraite, contexte: ContexteOutil
) -> list[dict[str, Any]]:
    """Cherche un doublon par l'outil. Il faut fournisseur, date et TTC."""
    if not (piece.fournisseur and piece.date_piece and piece.montant_ttc):
        return []
    resultat = await appeler(
        "find_doublons",
        {
            "fournisseur": piece.fournisseur,
            "date_piece": piece.date_piece.isoformat(),
            "montant_ttc": str(piece.montant_ttc),
        },
        contexte,
    )
    return list(resultat or [])


def _ecart_ttc(piece: PieceExtraite) -> Decimal | None:
    if piece.montant_ht is None or piece.montant_tva is None or piece.montant_ttc is None:
        return None
    return piece.montant_ht + piece.montant_tva - piece.montant_ttc


def auditer(
    ecriture: EcritureProposee,
    piece: PieceExtraite,
    doublons: list[dict[str, Any]],
    doublons_verifies: bool = True,
) -> RapportRisque:
    """Note une ecriture. score 0 = auto, sinon validation ou refus."""
    tolerance = Decimal(int(seuils().get("tva_ecart_centimes", 2))) / Decimal("100")
    seuil_auto = float(seuils().get("confidence_auto", 0.85))

    constats: list[Constat] = []
    score = 0.0

    if doublons:
        premier = doublons[0]
        preuve = str(premier.get("preuve") or "ecriture proche trouvee dans l'historique")
        constats.append(
            Constat(code="DOUBLON_SUSPECT", severite=Severite.BLOQUANT, preuve=preuve[:400])
        )
        score += 0.5
    if not doublons_verifies:
        constats.append(
            Constat(
                code="DOUBLON_NON_VERIFIE",
                severite=Severite.AVERTISSEMENT,
                preuve="recherche de doublons indisponible : verification humaine requise",
            )
        )
        score += 0.4

    ecart = _ecart_ttc(piece)
    if ecart is not None and abs(ecart) > tolerance:
        constats.append(
            Constat(
                code="TVA_INCOHERENTE",
                severite=Severite.AVERTISSEMENT,
                preuve=f"HT + TVA - TTC = {ecart:.2f}",
            )
        )
        score += 0.2

    if piece.confidence < seuil_auto:
        constats.append(
            Constat(
                code="CONFIANCE_FAIBLE",
                severite=Severite.AVERTISSEMENT,
                preuve=f"confiance {piece.confidence:.2f} sous le seuil {seuil_auto:.2f}",
            )
        )
        score += 0.3

    if not ecriture.source_refs:
        constats.append(
            Constat(
                code="REFERENCE_MANQUANTE",
                severite=Severite.AVERTISSEMENT,
                preuve="aucune source citee sur l'ecriture",
            )
        )
        score += 0.2

    score = min(score, 1.0)
    bloquant = any(constat.severite is Severite.BLOQUANT for constat in constats)
    if bloquant or score >= 0.6:
        action = "refuser"
    elif score > 0:
        action = "valider"
    else:
        action = "auto"

    return RapportRisque(
        piece_id=ecriture.piece_id,
        constats=constats,
        score_risque=round(score, 2),
        action_recommandee=action,
    )


async def noeud(state: LotState, chercheur: ChercheurDoublons | None = None) -> dict:
    """Noeud LangGraph : un rapport par ecriture proposee."""
    chercher = chercheur or chercher_doublons_outil
    contexte = ContexteOutil(user_id=state.user_id, client_id=state.client_id)
    pieces = {piece.piece_id: piece for piece in state.pieces}

    rapports = list(state.rapports)
    for ecriture in state.ecritures:
        piece = pieces.get(ecriture.piece_id)
        if piece is None:
            continue
        verifies = True
        try:
            doublons = await chercher(piece, contexte)
        except Exception:  # noqa: BLE001 - base indisponible : on ne suppose rien
            doublons, verifies = [], False
        rapports.append(auditer(ecriture, piece, doublons, verifies))
    return {"rapports": rapports, "etape": 4}
