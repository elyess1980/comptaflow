"""Journal JSON : correlation_id, IDs haches, zero PII.

Tous les logs applicatifs partent en JSON vers logs/api.log.
Deux processeurs protegent les donnees, meme si un appelant se trompe :
- hacher_identifiants : remplace user_id, client_id, lot_id, piece_id, cles par un hachage court ;
- masquer_pii : remplace toute PII encore presente par [MASQUE].

Le middleware `JournalRequetesMiddleware` pose le correlation_id de chaque requete
et journalise la ligne de requete (route modele, jamais l'URL brute).
"""

from __future__ import annotations

import hashlib
import re
import time
from pathlib import Path
from typing import Any
from uuid import uuid4

import structlog
from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from governance.guardrails.safety import PII_PATTERNS

RACINE = Path(__file__).resolve().parents[1]
FICHIER_JOURNAL = RACINE / "logs" / "api.log"

CLES_HACHEES = {
    "user_id",
    "client_id",
    "lot_id",
    "piece_id",
    "approbateur",
    "idempotency_key",
    "cle_api",
    "cle_idempotence",
}
MASQUE = "[MASQUE]"
CORRELATION_VALIDE = re.compile(r"^[A-Za-z0-9._-]{8,64}$")

_ETAT: dict[str, Any] = {"chemin": None, "flux": None}


def hacher_id(valeur: Any) -> str:
    """Hachage court et stable d'un identifiant : un log ne montre jamais l'ID brut."""
    if valeur is None:
        return ""
    digest = hashlib.sha256(str(valeur).encode("utf-8")).hexdigest()[:12]
    return f"h:{digest}"


def hacher_identifiants(
    logger: Any, method_name: str, event_dict: dict[str, Any]
) -> dict[str, Any]:
    for cle in list(event_dict):
        if cle in CLES_HACHEES:
            event_dict[cle] = hacher_id(event_dict[cle])
    return event_dict


def masquer_pii_texte(texte: str) -> str:
    """Remplace e-mail, IBAN, telephone, SIRET, TVA par un marqueur neutre."""
    resultat = texte
    for _kind, _label, motif in PII_PATTERNS:
        resultat = re.sub(motif, MASQUE, resultat)
    return resultat


def _masquer_valeur(valeur: Any) -> Any:
    if isinstance(valeur, str):
        return masquer_pii_texte(valeur)
    if isinstance(valeur, dict):
        return {cle: _masquer_valeur(v) for cle, v in valeur.items()}
    if isinstance(valeur, (list, tuple)):
        return [_masquer_valeur(v) for v in valeur]
    return valeur


def masquer_pii(
    logger: Any, method_name: str, event_dict: dict[str, Any]
) -> dict[str, Any]:
    return {cle: _masquer_valeur(valeur) for cle, valeur in event_dict.items()}


def configurer_journal(fichier: Path | None = None) -> Path:
    """Configure structlog en JSON vers logs/api.log. Reutilise le meme fichier."""
    cible = Path(fichier or FICHIER_JOURNAL)
    cible.parent.mkdir(parents=True, exist_ok=True)

    flux = _ETAT.get("flux")
    if flux is not None and not flux.closed and _ETAT.get("chemin") != str(cible):
        flux.close()
        flux = None
        _ETAT["flux"] = None
    if flux is None or flux.closed:
        flux = open(cible, "a", encoding="utf-8")
        _ETAT["flux"] = flux
        _ETAT["chemin"] = str(cible)

    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            hacher_identifiants,
            masquer_pii,
            structlog.processors.JSONRenderer(ensure_ascii=False),
        ],
        logger_factory=structlog.PrintLoggerFactory(file=flux),
        cache_logger_on_first_use=False,
    )
    return cible


def nouveau_correlation_id() -> str:
    return uuid4().hex


def correlation_depuis_entete(valeur: str | None) -> str:
    """Garde un correlation_id fourni par le client s'il est propre, sinon en cree un."""
    if valeur and CORRELATION_VALIDE.fullmatch(valeur):
        return valeur
    return nouveau_correlation_id()


def route_modele(scope: Scope) -> str:
    """Route sans identifiant brut : /lots/{lot_id} et non /lots/LOT-ABC123."""
    route = scope.get("route")
    chemin = getattr(route, "path", None)
    if chemin:
        return str(chemin)
    brut = str(scope.get("path") or "")
    return re.sub(r"/lots/[^/]+", "/lots/{lot_id}", brut)


class JournalRequetesMiddleware:
    """Middleware ASGI : correlation_id de bout en bout + une ligne JSON par requete."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        journal = structlog.get_logger("comptaflow.api")
        entetes = Headers(scope=scope)
        correlation_id = correlation_depuis_entete(entetes.get("x-correlation-id"))
        scope.setdefault("state", {})["correlation_id"] = correlation_id

        debut = time.perf_counter()
        statut = 500

        async def envoyer(message: Message) -> None:
            nonlocal statut
            if message["type"] == "http.response.start":
                statut = int(message["status"])
                MutableHeaders(scope=message)["X-Correlation-ID"] = correlation_id
            await send(message)

        structlog.contextvars.bind_contextvars(correlation_id=correlation_id)
        try:
            await self.app(scope, receive, envoyer)
        finally:
            journal.info(
                "requete",
                methode=scope.get("method"),
                route=route_modele(scope),
                statut=statut,
                duree_ms=round((time.perf_counter() - debut) * 1000, 1),
            )
            structlog.contextvars.unbind_contextvars("correlation_id")
