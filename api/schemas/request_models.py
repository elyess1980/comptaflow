"""Modeles stricts d'entree et de sortie de l'API (champ inconnu refuse)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from pydantic import Field

from typing import Literal

from orchestration.schemas import LigneEcriture, PieceExtraite, StrictModel


class PieceVue(StrictModel):
    piece_id: str
    type: str
    fournisseur: str | None = None
    date_piece: date | None = None
    montant_ht: Decimal | None = None
    montant_tva: Decimal | None = None
    montant_ttc: Decimal | None = None
    confidence: float
    non_lisible: bool
    statut: str


class LigneVue(StrictModel):
    compte: str
    libelle: str
    debit: Decimal
    credit: Decimal


class EcritureVue(StrictModel):
    piece_id: str
    journal: str
    date_ecriture: date
    lignes: list[LigneVue]
    code_tva: str = ""
    confidence: float
    justification: str
    source_refs: list[str]
    statut_validation: str
    statut_correction: str = "non_corrigee"


class ConstatVue(StrictModel):
    piece_id: str
    code: str
    severite: str
    preuve: str


class LotReponse(StrictModel):
    lot_id: str
    client_id: str
    statut: str
    pieces: list[PieceVue]
    ecritures: list[EcritureVue]
    constats: list[ConstatVue]
    correlation_id: str
    idempotent: bool = False


class ApprobationRequete(StrictModel):
    """Corps optionnel de /approve. Tout champ inconnu est refuse (422)."""

    commentaire: str | None = Field(default=None, max_length=400)


class CorrectionRequete(StrictModel):
    """Correction d'une ecriture par le comptable (H-10)."""

    journal: str = Field(pattern=r"^[A-Z]{2,3}$")
    date_ecriture: date
    lignes: list[LigneEcriture] = Field(min_length=2)
    code_tva: str = Field(default="", pattern=r"^[A-Z0-9_]{0,10}$")
    justification: str = Field(min_length=1, max_length=400)


class ApprobationReponse(StrictModel):
    lot_id: str
    statut: str
    propositions_approuvees: int
    approuve_par: str
    correlation_id: str


class SanteReponse(StrictModel):
    status: str
    base: str
    env: str


class WebhookRequete(StrictModel):
    """Evenement webhook signe : une piece deja extraite pour un dossier."""

    evenement: Literal["piece.deposee"]
    client_id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")
    piece: PieceExtraite


class WebhookReponse(StrictModel):
    recu: bool
    lot_id: str
    statut: str
    rejoue: bool
    correlation_id: str
