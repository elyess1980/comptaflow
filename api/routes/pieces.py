"""Route de depot des pieces : POST /pieces/upload.

Controles, dans l'ordre : cle API (401), debit (429), dossier autorise (403),
type et taille du fichier (422/413), idempotence (meme cle = meme lot).
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path
from uuid import uuid4

import structlog
from fastapi import APIRouter, Depends, File, Form, Header, HTTPException, Request, Response, UploadFile

from api.middleware.auth import Identite, identite_courante
from api.pipeline import construire_reponse, executer_lot
from api.schemas.request_models import LotReponse
from governance.policies.loader import api as regles_api

journal = structlog.get_logger("comptaflow.api")
router = APIRouter(tags=["pieces"])

FORMAT_CLIENT = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
FORMAT_IDEMPOTENCE = re.compile(r"^[A-Za-z0-9._-]{8,128}$")


@router.post("/pieces/upload", response_model=LotReponse, status_code=201)
async def upload_pieces(
    request: Request,
    response: Response,
    fichiers: list[UploadFile] = File(...),
    client_id: str = Form(...),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    identite: Identite = Depends(identite_courante),
) -> LotReponse:
    depot = request.app.state.depot
    graphe = request.app.state.graphe
    correlation_id = request.state.correlation_id

    client_id = client_id.strip()
    if not FORMAT_CLIENT.fullmatch(client_id):
        raise HTTPException(status_code=422, detail="client_id invalide")
    if idempotency_key is not None and not FORMAT_IDEMPOTENCE.fullmatch(idempotency_key):
        raise HTTPException(
            status_code=422, detail="Idempotency-Key invalide (8 a 128 caracteres)"
        )

    if not await depot.client_autorise(identite.user_id, client_id):
        raise HTTPException(status_code=403, detail="dossier non autorise pour cette cle")

    regles = regles_api()
    taille_max = int(regles.get("taille_max_upload_octets", 10 * 1024 * 1024))
    extensions = {str(e).lower() for e in regles.get("extensions_autorisees", [".pdf", ".csv", ".txt"])}

    contenus: list[tuple[str, str, bytes]] = []
    for fichier in fichiers:
        nom = fichier.filename or ""
        suffixe = Path(nom).suffix.lower()
        if suffixe not in extensions:
            raise HTTPException(
                status_code=422,
                detail=f"type de fichier refuse : {suffixe or 'sans extension'}",
            )
        octets = await fichier.read(taille_max + 1)
        if len(octets) > taille_max:
            raise HTTPException(status_code=413, detail="fichier trop gros")
        if not octets:
            raise HTTPException(status_code=422, detail="fichier vide")
        contenus.append((nom, suffixe, octets))

    if idempotency_key:
        empreinte = hashlib.sha256(
            f"{identite.user_id}:{idempotency_key}".encode("utf-8")
        ).hexdigest()[:12]
        lot_id = f"LOT-{empreinte.upper()}"
    else:
        lot_id = f"LOT-{uuid4().hex[:12].upper()}"

    if idempotency_key:
        existant = await depot.lire_lot(lot_id)
        if existant is not None and existant["user_id"] == identite.user_id:
            journal.info("upload_idempotent", lot_id=lot_id, user_id=identite.user_id)
            response.status_code = 200
            return construire_reponse(existant, correlation_id, idempotent=True)

    data = await executer_lot(
        depot, graphe, identite, client_id, contenus, lot_id, correlation_id
    )
    return construire_reponse(data, correlation_id)
