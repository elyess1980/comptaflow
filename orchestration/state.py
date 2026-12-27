"""Etat du graphe et resultat d'un tour.

`user_id` et `client_id` sont poses par le code, jamais par le LLM.
"""

from __future__ import annotations

from typing import Literal
from uuid import uuid4

from pydantic import Field

from orchestration.schemas import (
    EcritureProposee,
    PaquetExport,
    PieceExtraite,
    RapportRisque,
    StrictModel,
    SupervisorDecision,
)


class TurnResult(StrictModel):
    """Resultat retourne a l'appelant, avec une note d'erreur interne."""

    status: Literal["ok", "erreur", "en_attente_validation"]
    correlation_id: str = Field(min_length=8, max_length=64)
    error_note: str | None = Field(default=None, max_length=400)


class LotState(StrictModel):
    """Etat d'un lot de pieces pour un dossier client."""

    lot_id: str = Field(min_length=1, max_length=64)
    user_id: str = Field(min_length=1, max_length=64)
    client_id: str = Field(min_length=1, max_length=64)
    # Demande libre de l'utilisateur. Vide = chaine complete du lot.
    demande: str = Field(default="", max_length=2000)
    # Identifiant de suivi pose par le code, repris dans chaque log.
    correlation_id: str = Field(default_factory=lambda: uuid4().hex)
    etape: int = Field(default=0, ge=0, le=6)
    pieces: list[PieceExtraite] = Field(default_factory=list)
    ecritures: list[EcritureProposee] = Field(default_factory=list)
    rapports: list[RapportRisque] = Field(default_factory=list)
    decision: SupervisorDecision | None = None
    paquet: PaquetExport | None = None
    approuve_par: str | None = Field(default=None, max_length=64)
    approuve_role: str | None = Field(default=None, max_length=32)
    resultat: TurnResult | None = None
