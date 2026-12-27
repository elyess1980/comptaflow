"""Controle de fidelite (H-04) : montants et comptes viennent de la piece ou du plan.

On ne fait pas confiance au modele ni a la candidate : chaque montant est compare
aux montants de la piece (HT, TVA, TTC ou combinaison directe), et chaque compte
au plan comptable fourni.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any


def _d(valeur: Any) -> Decimal:
    try:
        return Decimal(str(valeur if valeur is not None else 0)).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        return Decimal("0.00")


def montants_autorises(piece: dict[str, Any]) -> set[Decimal]:
    """Montants que la piece autorise : ceux declares et leurs combinaisons directes."""
    ht = _d(piece["montant_ht"]) if piece.get("montant_ht") is not None else None
    tva = _d(piece["montant_tva"]) if piece.get("montant_tva") is not None else None
    ttc = _d(piece["montant_ttc"]) if piece.get("montant_ttc") is not None else None

    autorises: set[Decimal] = {m for m in (ht, tva, ttc) if m is not None}
    if ht is not None and tva is not None:
        autorises.add(ht + tva)
    if ttc is not None and tva is not None:
        autorises.add(ttc - tva)
    if ttc is not None and ht is not None:
        autorises.add(ttc - ht)
    if ttc is not None and tva is None and ht is None:
        autorises.add(ttc)
    return {m for m in autorises if m >= 0}


def verifier_fidelite(
    piece: dict[str, Any], candidat: dict[str, Any], plan: set[str]
) -> list[str]:
    """Renvoie les problemes de fidelite de la candidate. Liste vide = fidele.

    Codes : SOURCE_ABSENTE, COMPTE_HORS_PLAN, MONTANT_INVENTE, DESEQUILIBRE.
    """
    problemes: set[str] = set()
    piece_id = str(piece.get("piece_id") or "")
    refs = candidat.get("source_refs") or []
    if not refs or not any(piece_id and piece_id in str(ref) for ref in refs):
        problemes.add("SOURCE_ABSENTE")

    lignes = candidat.get("lignes") or []
    autorises = montants_autorises(piece)
    total_debit = Decimal("0.00")
    total_credit = Decimal("0.00")
    for ligne in lignes:
        compte = str(ligne.get("compte") or "")
        if compte not in plan:
            problemes.add("COMPTE_HORS_PLAN")
        debit = _d(ligne.get("debit"))
        credit = _d(ligne.get("credit"))
        total_debit += debit
        total_credit += credit
        for montant in (debit, credit):
            if montant > 0 and montant not in autorises:
                problemes.add("MONTANT_INVENTE")
    if total_debit != total_credit:
        problemes.add("DESEQUILIBRE")
    return sorted(problemes)
