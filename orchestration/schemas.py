"""Schemas metier stricts (Pydantic v2, extra="forbid").

Toute sortie d'agent passe par un de ces modeles. Un champ en trop est
refuse, pour que le LLM ne puisse pas ajouter d'identifiant ou de montant.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from enum import Enum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Montant = Annotated[Decimal, Field(ge=0, max_digits=12, decimal_places=2)]


class StrictModel(BaseModel):
    """Base de tous les schemas : aucun champ inconnu n'est accepte."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class TypePiece(str, Enum):
    FACTURE_ACHAT = "facture_achat"
    FACTURE_VENTE = "facture_vente"
    RELEVE_BANCAIRE = "releve_bancaire"
    NOTE_FRAIS = "note_frais"


class Severite(str, Enum):
    INFO = "info"
    AVERTISSEMENT = "avertissement"
    BLOQUANT = "bloquant"


class AgentName(str, Enum):
    COLLECTE_TRI = "collecte_tri"
    IMPUTATION = "imputation"
    AUDIT_RISQUE = "audit_risque"
    VALIDATION_EXPORT = "validation_export"
    FINISH = "FINISH"


class StatutPaquet(str, Enum):
    BROUILLON = "brouillon"
    EN_ATTENTE_VALIDATION = "en_attente_validation"
    APPROUVE = "approuve"
    EXPORTE = "exporte"


class PieceExtraite(StrictModel):
    """Sortie de l'agent Collecte et Tri."""

    piece_id: str = Field(min_length=1, max_length=64)
    type: TypePiece
    fournisseur: str | None = Field(default=None, max_length=120)
    date_piece: date | None = None
    devise: str = Field(default="EUR", pattern=r"^[A-Z]{3}$")
    montant_ht: Montant | None = None
    montant_tva: Montant | None = None
    montant_ttc: Montant | None = None
    taux_tva: Decimal | None = Field(default=None, ge=0, le=100)
    numero_piece: str | None = Field(default=None, max_length=64)
    confidence: float = Field(ge=0, le=1)
    champs_manquants: list[str] = Field(default_factory=list)
    non_lisible: bool = False


class LigneEcriture(StrictModel):
    """Une ligne d'ecriture : un debit OU un credit, jamais les deux."""

    compte: str = Field(pattern=r"^\d{3,8}$")
    libelle: str = Field(min_length=1, max_length=120)
    debit: Montant = Decimal("0")
    credit: Montant = Decimal("0")

    @model_validator(mode="after")
    def une_seule_colonne(self) -> "LigneEcriture":
        if (self.debit > 0) == (self.credit > 0):
            raise ValueError("une ligne porte un debit OU un credit, pas les deux ni aucun")
        return self


class EcritureProposee(StrictModel):
    """Sortie de l'agent Imputation."""

    piece_id: str = Field(min_length=1, max_length=64)
    journal: str = Field(pattern=r"^[A-Z]{2,3}$")
    date_ecriture: date
    lignes: list[LigneEcriture] = Field(min_length=2)
    code_tva: str = Field(default="", pattern=r"^[A-Z0-9_]{0,10}$")
    confidence: float = Field(ge=0, le=1)
    justification: str = Field(min_length=1, max_length=800)
    source_refs: list[str] = Field(min_length=1)

    @model_validator(mode="after")
    def ecriture_equilibree(self) -> "EcritureProposee":
        total_debit = sum((ligne.debit for ligne in self.lignes), Decimal("0"))
        total_credit = sum((ligne.credit for ligne in self.lignes), Decimal("0"))
        if total_debit != total_credit:
            raise ValueError(f"ecriture desequilibree : debit {total_debit} != credit {total_credit}")
        return self


class Constat(StrictModel):
    code: str = Field(pattern=r"^[A-Z_]{3,32}$")
    severite: Severite
    preuve: str = Field(min_length=1, max_length=400)


class RapportRisque(StrictModel):
    """Sortie de l'agent Audit et Risque."""

    piece_id: str = Field(min_length=1, max_length=64)
    constats: list[Constat] = Field(default_factory=list)
    score_risque: float = Field(ge=0, le=1)
    action_recommandee: Literal["auto", "valider", "refuser"]


class PaquetExport(StrictModel):
    """Sortie de l'agent Validation et Export."""

    lot_id: str = Field(min_length=1, max_length=64)
    ecritures_auto: list[EcritureProposee] = Field(default_factory=list)
    ecritures_a_valider: list[EcritureProposee] = Field(default_factory=list)
    rapports: list[RapportRisque] = Field(default_factory=list)
    statut: StatutPaquet = StatutPaquet.BROUILLON
    empreinte_sha256: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}$")


class SupervisorDecision(StrictModel):
    """Sortie du superviseur : routage seulement, aucune reponse metier."""

    intent: str = Field(min_length=1, max_length=64)
    next_agent: AgentName
    reason: str = Field(min_length=1, max_length=300)
