"""Deroulement d'un lot : fichiers -> extraction -> graphe -> base -> reponse.

Une piece en erreur ne bloque pas les autres (D-13) : elle est enregistree avec
le statut `failed`, puis le lot continue avec les pieces exploitables.

`traiter_lot` est partage par le depot de fichiers (upload) et par le webhook
signe (etape 9) : meme chaine, memes audits, meme isolation.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import structlog

from agents.specialists.validation_export import construire_paquet
from api.schemas.request_models import LotReponse
from orchestration.schemas import PieceExtraite, TypePiece
from orchestration.state import LotState
from tools.definitions.parse_piece import RACINE_PIECES
from tools.registry import ContexteOutil, appeler

journal = structlog.get_logger("comptaflow.api")


def nom_fichier_propre(nom_original: str, suffixe: str) -> str:
    """Nom de stockage neutre : pas de chemin, pas de caractere special."""
    base = Path(nom_original or "").stem
    base = re.sub(r"[^A-Za-z0-9_-]+", "_", base).strip("_")[:60] or "piece"
    return f"{base}{suffixe}"


def construire_reponse(
    data: dict[str, Any], correlation_id: str, idempotent: bool = False
) -> LotReponse:
    """Transforme les lignes lues en base en reponse API stricte."""
    return LotReponse(
        lot_id=data["lot_id"],
        client_id=data["client_id"],
        statut=data["statut"],
        pieces=data["pieces"],
        ecritures=data["ecritures"],
        constats=data["constats"],
        correlation_id=correlation_id,
        idempotent=idempotent,
    )


async def traiter_lot(
    depot: Any,
    graphe: Any,
    user_id: str,
    role: str,
    client_id: str,
    lot_id: str,
    pieces_ok: list[PieceExtraite],
    echecs: int,
    nb_fichiers: int,
    correlation_id: str,
    origine: str = "upload",
) -> dict[str, Any]:
    """Execute la chaine sur les pieces deja enregistrees, puis enregistre le resultat."""
    journal.info(
        "lot_demarre",
        lot_id=lot_id,
        client_id=client_id,
        user_id=user_id,
        nb_fichiers=nb_fichiers,
        origine=origine,
    )

    ecritures = []
    rapports = []
    if pieces_ok:
        etat_initial = LotState(
            lot_id=lot_id,
            user_id=user_id,
            client_id=client_id,
            pieces=pieces_ok,
            correlation_id=correlation_id,
        )
        config = {"configurable": {"thread_id": f"{lot_id}:{correlation_id}"}}
        try:
            resultat = await graphe.ainvoke(etat_initial.model_dump(), config)
            etat = LotState.model_validate(resultat)
        except Exception as erreur:  # noqa: BLE001 - on marque le lot en echec puis on remonte
            journal.error(
                "lot_echec",
                lot_id=lot_id,
                erreur=type(erreur).__name__,
                correlation_id=correlation_id,
            )
            await depot.maj_statut_lot(lot_id, "failed")
            await depot.audit(
                user_id,
                client_id,
                "erreur",
                lot_id,
                {"etape": "graphe", "erreur": type(erreur).__name__, "correlation_id": correlation_id},
            )
            raise
        ecritures = list(etat.ecritures)
        rapports = list(etat.rapports)

    paquet = construire_paquet(lot_id, ecritures, rapports)
    en_attente = {e.piece_id for e in paquet.ecritures_auto + paquet.ecritures_a_valider}
    statuts: dict[str, str] = {}
    for ecriture in ecritures:
        if ecriture.piece_id in en_attente:
            actions = {r.action_recommandee for r in rapports if r.piece_id == ecriture.piece_id}
            statuts[ecriture.piece_id] = "auto" if "valider" not in actions and actions else "a_valider"
        else:
            statuts[ecriture.piece_id] = "refuse"

    await depot.enregistrer_propositions(lot_id, client_id, ecritures, statuts, rapports)

    nb_a_valider = len(en_attente)
    if not pieces_ok and echecs:
        statut_lot = "failed"
    elif nb_a_valider:
        statut_lot = "en_attente_validation"
    else:
        statut_lot = "done"
    await depot.maj_statut_lot(lot_id, statut_lot)

    if nb_a_valider:
        await depot.audit(
            user_id,
            client_id,
            "proposition",
            lot_id,
            {
                "nb_ecritures": len(ecritures),
                "nb_a_valider": nb_a_valider,
                "correlation_id": correlation_id,
            },
        )
    await depot.audit(
        user_id,
        client_id,
        origine,
        lot_id,
        {
            "nb_fichiers": nb_fichiers,
            "nb_echecs": echecs,
            "statut": statut_lot,
            "correlation_id": correlation_id,
        },
    )
    journal.info(
        "lot_termine",
        lot_id=lot_id,
        statut=statut_lot,
        nb_pieces=len(pieces_ok),
        nb_echecs=echecs,
        nb_ecritures=len(ecritures),
        nb_a_valider=nb_a_valider,
        correlation_id=correlation_id,
    )
    return await depot.lire_lot(lot_id)


async def executer_lot(
    depot: Any,
    graphe: Any,
    identite: Any,
    client_id: str,
    fichiers: list[tuple[str, str, bytes]],
    lot_id: str,
    correlation_id: str,
) -> dict[str, Any]:
    """Traite un lot depose par fichiers et renvoie ses donnees relues en base."""
    contexte = ContexteOutil(user_id=identite.user_id, client_id=client_id, role=identite.role)
    await depot.creer_lot(lot_id, client_id, identite.user_id)

    dossier = RACINE_PIECES / lot_id
    dossier.mkdir(parents=True, exist_ok=True)

    pieces_ok: list[PieceExtraite] = []
    echecs = 0
    for index, (nom_original, suffixe, octets) in enumerate(fichiers, start=1):
        piece_id = f"P-{lot_id}-{index:02d}"
        nom = nom_fichier_propre(nom_original, suffixe)
        chemin = dossier / f"{index:02d}_{nom}"
        chemin.write_bytes(octets)
        try:
            piece = await appeler(
                "parse_piece",
                {"chemin": str(chemin), "piece_id": piece_id},
                contexte,
            )
            pieces_ok.append(piece)
            await depot.enregistrer_piece(lot_id, client_id, piece, nom, "extraite")
        except Exception as erreur:  # noqa: BLE001 - piece cassee : les autres continuent
            echecs += 1
            journal.warning(
                "piece_echec",
                lot_id=lot_id,
                piece_id=piece_id,
                erreur=type(erreur).__name__,
            )
            piece_vide = PieceExtraite(
                piece_id=piece_id,
                type=TypePiece.FACTURE_ACHAT,
                confidence=0.0,
                non_lisible=True,
                champs_manquants=["texte"],
            )
            await depot.enregistrer_piece(lot_id, client_id, piece_vide, nom, "failed")

    return await traiter_lot(
        depot,
        graphe,
        identite.user_id,
        identite.role,
        client_id,
        lot_id,
        pieces_ok,
        echecs,
        len(fichiers),
        correlation_id,
        origine="upload",
    )
