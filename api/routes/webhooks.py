"""Webhooks signes HMAC-SHA256 (etape 9).

Chaque appel doit porter :
- X-Webhook-Signature: sha256=<hex> calcule sur le corps brut avec WEBHOOK_SECRET ;
- Idempotency-Key: identifiant unique de l'evenement.

Ordre de controle : secret configure (503 sinon), signature (401, rien n'est lu ni
ecrit en base), Idempotency-Key (400), JSON et schema stricts (422), dossier autorise
(403). Un rejeu de la meme cle ne cree ni lot ni ecriture : il renvoie le lot existant.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import re

import structlog
from fastapi import APIRouter, Header, HTTPException, Request
from pydantic import ValidationError

from api.pipeline import traiter_lot
from api.schemas.request_models import WebhookReponse, WebhookRequete
from orchestration.envfile import get_setting

journal = structlog.get_logger("comptaflow.api")
router = APIRouter(tags=["webhooks"])

FORMAT_SIGNATURE = re.compile(r"^sha256=([0-9a-fA-F]{64})$")
FORMAT_IDEMPOTENCE = re.compile(r"^[A-Za-z0-9._-]{8,128}$")


def signature_valide(secret: str, corps: bytes, entete: str | None) -> bool:
    """Compare en temps constant la signature HMAC-SHA256 du corps brut."""
    if not secret or not entete:
        return False
    trouve = FORMAT_SIGNATURE.fullmatch(entete.strip())
    if trouve is None:
        return False
    attendue = hmac.new(secret.encode("utf-8"), corps, hashlib.sha256).hexdigest()
    return hmac.compare_digest(attendue, trouve.group(1).lower())


def signer(secret: str, corps: bytes) -> str:
    """Calcule l'en-tete attendu (utile aux tests et aux scripts d'integration)."""
    return "sha256=" + hmac.new(secret.encode("utf-8"), corps, hashlib.sha256).hexdigest()


@router.post("/webhooks/evenements", response_model=WebhookReponse)
async def recevoir_evenement(
    request: Request,
    x_webhook_signature: str | None = Header(default=None, alias="X-Webhook-Signature"),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
) -> WebhookReponse:
    secret = (get_setting("WEBHOOK_SECRET") or "").strip()
    if not secret:
        raise HTTPException(status_code=503, detail="webhook non configure")

    corps = await request.body()
    if not signature_valide(secret, corps, x_webhook_signature):
        journal.warning("webhook_signature_refusee")
        raise HTTPException(status_code=401, detail="signature HMAC invalide")

    if not idempotency_key or not FORMAT_IDEMPOTENCE.fullmatch(idempotency_key):
        raise HTTPException(
            status_code=400, detail="Idempotency-Key obligatoire (8 a 128 caracteres)"
        )

    try:
        charge = json.loads(corps.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise HTTPException(status_code=422, detail="corps JSON invalide") from None
    try:
        requete = WebhookRequete.model_validate(charge)
    except ValidationError:
        raise HTTPException(status_code=422, detail="evenement webhook invalide") from None

    depot = request.app.state.depot
    graphe = request.app.state.graphe
    correlation_id = request.state.correlation_id
    user_id = (get_setting("WEBHOOK_USER_ID") or "USR-DEMO-COMPTA").strip()

    if not await depot.client_autorise(user_id, requete.client_id):
        raise HTTPException(status_code=403, detail="dossier non autorise pour le webhook")

    lot_id = "LOT-W" + hashlib.sha256(
        f"{requete.client_id}:{idempotency_key}".encode("utf-8")
    ).hexdigest()[:11].upper()

    insere = await depot.enregistrer_webhook(
        idempotency_key,
        requete.evenement,
        requete.client_id,
        lot_id,
        correlation_id,
    )
    if not insere:
        existant = await depot.lire_webhook(idempotency_key)
        lot_existant = (existant or {}).get("lot_id") or lot_id
        data = await depot.lire_lot(lot_existant)
        journal.info(
            "webhook_rejoue",
            lot_id=lot_existant,
            client_id=requete.client_id,
            evenement=requete.evenement,
        )
        return WebhookReponse(
            recu=True,
            lot_id=lot_existant,
            statut=data["statut"] if data else "inconnu",
            rejoue=True,
            correlation_id=correlation_id,
        )

    await depot.audit(
        user_id,
        requete.client_id,
        "webhook_recu",
        lot_id,
        {"evenement": requete.evenement, "correlation_id": correlation_id},
    )
    await depot.creer_lot(lot_id, requete.client_id, user_id)
    statut_piece = "failed" if requete.piece.non_lisible else "extraite"
    await depot.enregistrer_piece(
        lot_id,
        requete.client_id,
        requete.piece,
        f"webhook-{requete.piece.piece_id}"[:200],
        statut_piece,
    )
    journal.info(
        "webhook_recu",
        lot_id=lot_id,
        client_id=requete.client_id,
        evenement=requete.evenement,
    )
    data = await traiter_lot(
        depot,
        graphe,
        user_id,
        "comptable",
        requete.client_id,
        lot_id,
        [requete.piece],
        0,
        1,
        correlation_id,
        origine="webhook",
    )
    return WebhookReponse(
        recu=True,
        lot_id=lot_id,
        statut=data["statut"],
        rejoue=False,
        correlation_id=correlation_id,
    )
