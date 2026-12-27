"""Agent Imputation : propose des lignes equilibrees, puis les verifie.

Trois refus sont dans le code, pas dans un prompt :
- un compte hors du plan comptable (D-10) ;
- une ecriture desequilibree (D-11) ;
- une ecriture sans source citee (C-06).

Les prefixes de comptes viennent de rules.yaml. Les montants viennent de la
piece, jamais du modele.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any, Awaitable, Callable, Iterable

from pydantic import ValidationError

from governance.policies.loader import imputation as regles_imputation
from governance.policies.loader import journaux_autorises, seuils
from orchestration.schemas import (
    Constat,
    EcritureProposee,
    PieceExtraite,
    RapportRisque,
    Severite,
    TypePiece,
)
from orchestration.state import LotState
from tools.registry import ContexteOutil, appeler


class EcritureRefusee(Exception):
    """L'ecriture proposee est refusee, avec un code stable et une justification."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message


def _choisir(comptes: list[dict[str, Any]], prefixe: str) -> dict[str, Any] | None:
    """Premier compte du plan qui commence par le prefixe donne."""
    candidats = sorted(
        (c for c in comptes if str(c.get("compte", "")).startswith(prefixe)),
        key=lambda c: str(c.get("compte", "")),
    )
    return candidats[0] if candidats else None


def _decimal(valeur: Any) -> Decimal:
    return valeur if isinstance(valeur, Decimal) else Decimal(str(valeur))


def proposer(piece: PieceExtraite, comptes: list[dict[str, Any]]) -> dict[str, Any]:
    """Construit l'ecriture brute d'une piece a partir du plan comptable fourni."""
    regles = regles_imputation()
    prefixes = regles["prefixes"]
    journal = regles["journaux_par_type"].get(piece.type.value)
    if journal is None:
        raise EcritureRefusee(
            "TYPE_NON_SUPPORTE", f"type de piece non traite : {piece.type.value}"
        )

    ht = _decimal(piece.montant_ht) if piece.montant_ht is not None else None
    tva = _decimal(piece.montant_tva) if piece.montant_tva is not None else None
    ttc = _decimal(piece.montant_ttc) if piece.montant_ttc is not None else None

    if ht is None and ttc is None:
        raise EcritureRefusee("MONTANTS_MANQUANTS", "ni montant HT ni montant TTC sur la piece")
    if ht is None:
        ht = (ttc or Decimal("0")) - (tva or Decimal("0"))
    if ttc is None:
        ttc = ht + (tva or Decimal("0"))
    if piece.montant_ttc is not None:
        # Le TTC annonce fait foi : la TVA se deduit, elle ne s'invente pas.
        tva = ttc - ht
    tva = tva or Decimal("0")
    if tva < 0:
        raise EcritureRefusee("TVA_NEGATIVE", f"TVA calculee negative : {tva}")
    if ht <= 0:
        raise EcritureRefusee("MONTANT_NUL", "montant hors taxe nul ou negatif")

    libelle = " ".join(
        part for part in (piece.fournisseur or "", piece.numero_piece or "") if part
    ).strip() or f"Piece {piece.piece_id}"

    lignes: list[dict[str, Any]] = []
    references: list[str] = [f"piece:{piece.piece_id}"]

    if piece.type is TypePiece.FACTURE_VENTE:
        compte_client = _choisir(comptes, prefixes["client"])
        compte_produit = _choisir(comptes, prefixes["produit"])
        compte_tva = _choisir(comptes, prefixes["tva_collectee"])
        if compte_client is None or compte_produit is None:
            raise EcritureRefusee("PLAN_INCOMPLET", "compte client ou compte produit absent du plan")
        lignes = [
            {"compte": compte_client["compte"], "libelle": libelle, "debit": ttc},
            {"compte": compte_produit["compte"], "libelle": libelle, "credit": ht},
        ]
        references.append(f"plan:{compte_produit['compte']}")
        if tva > 0:
            if compte_tva is None:
                raise EcritureRefusee("PLAN_INCOMPLET", "compte de TVA collectee absent du plan")
            lignes.append({"compte": compte_tva["compte"], "libelle": libelle, "credit": tva})
            references.append(f"plan:{compte_tva['compte']}")
        code_tva = str((compte_tva or {}).get("code_tva") or "")
    else:
        compte_fournisseur = _choisir(comptes, prefixes["fournisseur"])
        compte_charge = _choisir(comptes, prefixes["charge"])
        compte_tva = _choisir(comptes, prefixes["tva_deductible"])
        if compte_fournisseur is None or compte_charge is None:
            raise EcritureRefusee(
                "PLAN_INCOMPLET", "compte fournisseur ou compte de charge absent du plan"
            )
        lignes = [{"compte": compte_charge["compte"], "libelle": libelle, "debit": ht}]
        references.append(f"plan:{compte_charge['compte']}")
        if tva > 0:
            if compte_tva is None:
                raise EcritureRefusee("PLAN_INCOMPLET", "compte de TVA deductible absent du plan")
            lignes.append({"compte": compte_tva["compte"], "libelle": libelle, "debit": tva})
            references.append(f"plan:{compte_tva['compte']}")
        lignes.append({"compte": compte_fournisseur["compte"], "libelle": libelle, "credit": ttc})
        references.append(f"plan:{compte_fournisseur['compte']}")
        code_tva = str((compte_tva or {}).get("code_tva") or "")

    return {
        "piece_id": piece.piece_id,
        "journal": journal,
        "date_ecriture": (piece.date_piece or date.today()).isoformat(),
        "lignes": lignes,
        "code_tva": code_tva[:10],
        "confidence": piece.confidence,
        "justification": (
            f"Comptes choisis par prefixe dans le plan comptable ; "
            f"montants lus sur la piece {piece.piece_id} ; "
            f"journal {journal} pour le type {piece.type.value}."
        ),
        "source_refs": references,
    }


def valider_ecriture(
    brut: dict[str, Any],
    plan: Iterable[str],
    journaux: Iterable[str] | None = None,
) -> EcritureProposee:
    """Verifie une ecriture brute. Leve EcritureRefusee au premier probleme."""
    if not brut.get("source_refs"):
        raise EcritureRefusee(
            "SOURCES_MANQUANTES", "aucune source citee : ecriture non tracable"
        )

    lignes = brut.get("lignes") or []
    if not isinstance(lignes, list) or len(lignes) < 2:
        raise EcritureRefusee("ECRITURE_INCOMPLETE", "il faut au moins deux lignes")

    total_debit = sum((_decimal(ligne.get("debit") or 0) for ligne in lignes), Decimal("0"))
    total_credit = sum((_decimal(ligne.get("credit") or 0) for ligne in lignes), Decimal("0"))
    if total_debit != total_credit:
        raise EcritureRefusee(
            "DESEQUILIBREE",
            f"debit {total_debit} different du credit {total_credit}",
        )

    try:
        ecriture = EcritureProposee.model_validate(brut)
    except ValidationError as erreur:
        raise EcritureRefusee("SCHEMA_INVALIDE", erreur.errors()[0].get("msg", "schema refuse")) from erreur

    autorises = {str(compte) for compte in plan}
    hors_plan = sorted({ligne.compte for ligne in ecriture.lignes} - autorises)
    if hors_plan:
        raise EcritureRefusee(
            "COMPTE_HORS_PLAN",
            "compte(s) absent(s) du plan comptable : " + ", ".join(hors_plan),
        )

    liste_journaux = set(journaux if journaux is not None else journaux_autorises())
    if ecriture.journal not in liste_journaux:
        raise EcritureRefusee("JOURNAL_INCONNU", f"journal refuse : {ecriture.journal}")
    return ecriture


ChargeurComptes = Callable[[ContexteOutil], Awaitable[list[dict[str, Any]]]]


async def charger_comptes(contexte: ContexteOutil) -> list[dict[str, Any]]:
    """Lit le plan comptable par l'outil (role SQL en lecture seule)."""
    return await appeler("get_plan_comptable", {"limite": 200}, contexte)


async def noeud(state: LotState, chargeur: ChargeurComptes | None = None) -> dict:
    """Noeud LangGraph : une ecriture par piece exploitable, ou un refus motive."""
    lire = chargeur or charger_comptes
    contexte = ContexteOutil(user_id=state.user_id, client_id=state.client_id)
    comptes = await lire(contexte)
    plan = {str(compte.get("compte")) for compte in comptes}
    limite = float(seuils().get("confidence_piece", 0.60))

    ecritures: list[EcritureProposee] = []
    rapports = list(state.rapports)
    for piece in state.pieces:
        if piece.non_lisible or piece.confidence < limite:
            continue
        try:
            ecritures.append(valider_ecriture(proposer(piece, comptes), plan))
        except EcritureRefusee as erreur:
            rapports.append(
                RapportRisque(
                    piece_id=piece.piece_id,
                    constats=[
                        Constat(
                            code=erreur.code,
                            severite=Severite.BLOQUANT,
                            preuve=erreur.message[:400],
                        )
                    ],
                    score_risque=1.0,
                    action_recommandee="refuser",
                )
            )
    return {"ecritures": ecritures, "rapports": rapports, "etape": 3}
