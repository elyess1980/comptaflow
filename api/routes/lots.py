"""Routes des lots : lire, approuver (relecteur seulement), exporter (relecteur seulement).

L'export re-verifie l'approbation en base via build_export_csv : la route ne
fait jamais confiance a l'appelant. Un rejeu de cle d'idempotence renvoie 409.
"""

from __future__ import annotations

import re
from typing import Any

import structlog
from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response

from api.depot import ConflitExport
from api.middleware.auth import Identite, identite_courante, relecteur_courant
from api.pipeline import construire_reponse
from agents.specialists.imputation import EcritureRefusee, valider_ecriture
from api.schemas.request_models import (
    ApprobationReponse,
    ApprobationRequete,
    CorrectionRequete,
    LotReponse,
)
from governance.policies.loader import journaux_autorises
from tools.definitions.build_export_csv import ErreurExportNonApprouve, ErreurLotIntrouvable
from tools.registry import ContexteOutil, appeler

journal = structlog.get_logger("comptaflow.api")
router = APIRouter(tags=["lots"])

FORMAT_IDEMPOTENCE = re.compile(r"^[A-Za-z0-9._-]{8,128}$")


async def _lot_accessible(request: Request, identite: Identite, lot_id: str) -> dict[str, Any]:
    depot = request.app.state.depot
    data = await depot.lire_lot(lot_id)
    if data is None or not await depot.client_autorise(identite.user_id, data["client_id"]):
        # Meme reponse pour un lot absent ou un dossier interdit : pas de fuite.
        raise HTTPException(status_code=404, detail="lot introuvable")
    return data


@router.get("/lots/{lot_id}", response_model=LotReponse)
async def lire_lot_route(
    request: Request,
    lot_id: str,
    identite: Identite = Depends(identite_courante),
) -> LotReponse:
    data = await _lot_accessible(request, identite, lot_id)
    return construire_reponse(data, request.state.correlation_id)


@router.post("/lots/{lot_id}/approve", response_model=ApprobationReponse)
async def approuver_lot_route(
    request: Request,
    lot_id: str,
    corps: ApprobationRequete | None = None,
    identite: Identite = Depends(relecteur_courant),
) -> ApprobationReponse:
    depot = request.app.state.depot
    data = await _lot_accessible(request, identite, lot_id)
    statuts = {e["statut_validation"] for e in data["ecritures"]}

    if not (statuts & {"auto", "a_valider", "approuve"}):
        raise HTTPException(status_code=409, detail="aucune ecriture a approuver")
    if "approuve" in statuts and not (statuts & {"auto", "a_valider"}):
        raise HTTPException(status_code=409, detail="lot deja approuve")

    nb = await depot.approuver_lot(lot_id, identite.user_id)
    if nb == 0:
        raise HTTPException(status_code=409, detail="aucune ecriture a approuver")

    await depot.audit(
        identite.user_id,
        data["client_id"],
        "approbation",
        lot_id,
        {"nb_propositions": nb, "correlation_id": request.state.correlation_id},
    )
    journal.info(
        "approbation",
        lot_id=lot_id,
        user_id=identite.user_id,
        nb_propositions=nb,
    )
    return ApprobationReponse(
        lot_id=lot_id,
        statut="approuve",
        propositions_approuvees=nb,
        approuve_par=identite.user_id,
        correlation_id=request.state.correlation_id,
    )


@router.patch("/lots/{lot_id}/propositions/{piece_id}", response_model=LotReponse)
async def corriger_proposition_route(
    request: Request,
    lot_id: str,
    piece_id: str,
    corps: CorrectionRequete,
    identite: Identite = Depends(identite_courante),
) -> LotReponse:
    """Correction par le comptable (H-10) : lignes remplacees, statut_correction en base."""
    depot = request.app.state.depot
    data = await _lot_accessible(request, identite, lot_id)
    existante = next((e for e in data["ecritures"] if e["piece_id"] == piece_id), None)
    if existante is None:
        raise HTTPException(status_code=404, detail="proposition introuvable pour cette piece")

    contexte = ContexteOutil(
        user_id=identite.user_id, client_id=data["client_id"], role=identite.role
    )
    comptes = await appeler("get_plan_comptable", {"limite": 200}, contexte)
    plan = {str(compte["compte"]) for compte in comptes}
    refs = list(existante.get("source_refs") or []) or [f"piece:{piece_id}"]
    brut = {
        "piece_id": piece_id,
        "journal": corps.journal,
        "date_ecriture": corps.date_ecriture.isoformat(),
        "lignes": [ligne.model_dump() for ligne in corps.lignes],
        "code_tva": corps.code_tva,
        "confidence": float(existante.get("confidence") or 0.0),
        "justification": corps.justification,
        "source_refs": refs,
    }
    try:
        ecriture = valider_ecriture(brut, plan, journaux_autorises())
    except EcritureRefusee as erreur:
        raise HTTPException(status_code=422, detail=f"{erreur.code}: {erreur.message}") from None

    modifiee = await depot.corriger_proposition(lot_id, piece_id, ecriture, identite.user_id)
    if modifiee == 0:
        raise HTTPException(status_code=404, detail="proposition introuvable pour cette piece")

    await depot.audit(
        identite.user_id,
        data["client_id"],
        "correction",
        lot_id,
        {
            "piece_id": piece_id,
            "nb_lignes": len(ecriture.lignes),
            "correlation_id": request.state.correlation_id,
        },
    )
    journal.info(
        "correction",
        lot_id=lot_id,
        piece_id=piece_id,
        user_id=identite.user_id,
        nb_lignes=len(ecriture.lignes),
    )
    return construire_reponse(await depot.lire_lot(lot_id), request.state.correlation_id)


@router.post("/lots/{lot_id}/export")
async def exporter_lot_route(
    request: Request,
    lot_id: str,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    identite: Identite = Depends(relecteur_courant),
) -> Response:
    depot = request.app.state.depot
    if not idempotency_key:
        raise HTTPException(
            status_code=400, detail="en-tete Idempotency-Key obligatoire pour l'export"
        )
    if not FORMAT_IDEMPOTENCE.fullmatch(idempotency_key):
        raise HTTPException(
            status_code=422, detail="Idempotency-Key invalide (8 a 128 caracteres)"
        )

    data = await _lot_accessible(request, identite, lot_id)
    if await depot.export_existe(idempotency_key):
        raise HTTPException(status_code=409, detail="export deja traite pour cette cle")

    contexte = ContexteOutil(
        user_id=identite.user_id,
        client_id=data["client_id"],
        role=identite.role,
        approbateur=identite.user_id,
    )
    try:
        resultat = await appeler("build_export_csv", {"lot_id": lot_id}, contexte)
    except ErreurExportNonApprouve as erreur:
        raise HTTPException(status_code=409, detail=f"export refuse : {erreur}") from None
    except ErreurLotIntrouvable:
        raise HTTPException(status_code=404, detail="lot introuvable") from None

    empreinte = resultat.empreinte_sha256
    try:
        await depot.enregistrer_export(lot_id, idempotency_key, empreinte, identite.user_id)
    except ConflitExport:
        raise HTTPException(status_code=409, detail="export deja enregistre") from None

    await depot.maj_statut_lot(lot_id, "done")
    await depot.audit(
        identite.user_id,
        data["client_id"],
        "export",
        lot_id,
        {
            "empreinte_sha256": empreinte,
            "cle_idempotence": idempotency_key,
            "correlation_id": request.state.correlation_id,
        },
    )
    journal.info("export", lot_id=lot_id, user_id=identite.user_id, empreinte=empreinte[:16])
    entetes = {
        "Content-Disposition": f'attachment; filename="export-{lot_id}.csv"',
        "X-Empreinte-SHA256": empreinte,
    }
    return Response(
        content=resultat.contenu,
        media_type="text/csv; charset=utf-8",
        headers=entetes,
    )
