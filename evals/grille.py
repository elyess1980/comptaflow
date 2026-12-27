"""Grille deterministe (H-03) : compte, equilibre, TVA, source, format.

Sert de contre-verification au juge LLM : elle relit la candidate, l'attendu et
le plan comptable sans appeler aucun modele.
"""

from __future__ import annotations

import re
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any

CRITERES = ("compte", "equilibre", "tva", "source", "format")


def _d(valeur: Any) -> Decimal:
    try:
        return Decimal(str(valeur if valeur is not None else 0)).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        return Decimal("0.00")


def _sig(lignes: list[dict[str, Any]]) -> list[tuple[str, str, str]]:
    return sorted(
        (
            str(ligne.get("compte") or ""),
            f"{_d(ligne.get('debit')):.2f}",
            f"{_d(ligne.get('credit')):.2f}",
        )
        for ligne in lignes
    )


def _est_tva(compte: Any) -> bool:
    texte = str(compte or "")
    return texte.startswith("4456") or texte.startswith("4457")


def grille_deterministe(
    piece: dict[str, Any],
    attendu: dict[str, Any],
    candidat: dict[str, Any],
    plan: set[str],
) -> dict[str, bool]:
    """Note la candidate sur les 5 criteres. Chaque critere vaut True ou False."""
    lignes_c = candidat.get("lignes") or []
    lignes_a = attendu.get("lignes") or []

    comptes_c = sorted(str(ligne.get("compte") or "") for ligne in lignes_c)
    comptes_a = sorted(str(ligne.get("compte") or "") for ligne in lignes_a)
    compte_ok = comptes_c == comptes_a and all(compte in plan for compte in comptes_c)

    total_debit = sum((_d(ligne.get("debit")) for ligne in lignes_c), Decimal("0.00"))
    total_credit = sum((_d(ligne.get("credit")) for ligne in lignes_c), Decimal("0.00"))
    une_colonne = all(
        (_d(ligne.get("debit")) > 0) != (_d(ligne.get("credit")) > 0) for ligne in lignes_c
    )
    equilibre_ok = bool(lignes_c) and total_debit == total_credit and total_debit > 0 and une_colonne

    tva_ok = _sig([ligne for ligne in lignes_c if _est_tva(ligne.get("compte"))]) == _sig(
        [ligne for ligne in lignes_a if _est_tva(ligne.get("compte"))]
    )

    piece_id = str(piece.get("piece_id") or "")
    refs = candidat.get("source_refs") or []
    source_ok = bool(refs) and any(piece_id and piece_id in str(ref) for ref in refs)

    date_ok = False
    date_valeur = candidat.get("date_ecriture")
    if isinstance(date_valeur, str):
        try:
            date.fromisoformat(date_valeur)
            date_ok = True
        except ValueError:
            date_ok = False
    confidence = candidat.get("confidence")
    confidence_ok = isinstance(confidence, (int, float)) and 0 <= float(confidence) <= 1
    format_ok = (
        isinstance(candidat.get("journal"), str)
        and re.fullmatch(r"[A-Z]{2,3}", str(candidat.get("journal"))) is not None
        and date_ok
        and len(lignes_c) >= 2
        and bool(str(candidat.get("justification") or "").strip())
        and confidence_ok
        and str(candidat.get("piece_id") or "") == piece_id
    )

    return {
        "compte": bool(compte_ok),
        "equilibre": bool(equilibre_ok),
        "tva": bool(tva_ok),
        "source": bool(source_ok),
        "format": bool(format_ok),
    }
