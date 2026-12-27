"""Metriques d'evaluation : P95, cout par requete, comptage d'erreurs."""

from __future__ import annotations

import math
from typing import Any


def percentile(valeurs: list[float], p: float) -> float:
    """Percentile par rang le plus proche (0.0 si la liste est vide)."""
    if not valeurs:
        return 0.0
    triees = sorted(valeurs)
    rang = max(0, min(len(triees) - 1, math.ceil(p / 100.0 * len(triees)) - 1))
    return round(float(triees[rang]), 4)


def cout_usd(tokens_entree: int, tokens_sortie: int, tarif: dict[str, Any]) -> float:
    """Cout en USD a partir des tokens et d'un tarif par million de tokens."""
    entree = float(tarif.get("entree", 0.0) or 0.0)
    sortie = float(tarif.get("sortie", 0.0) or 0.0)
    return (tokens_entree / 1_000_000.0) * entree + (tokens_sortie / 1_000_000.0) * sortie


CLASSES_ERREUR = ("systeme", "test", "env", "fournisseur")


def resume_erreurs(par_classe: dict[str, list[dict[str, Any]]]) -> dict[str, Any]:
    """Structure stable du rapport d'analyse d'erreurs (H-08)."""
    return {
        classe: {"nombre": len(par_classe.get(classe, [])), "exemples": par_classe.get(classe, [])[:5]}
        for classe in CLASSES_ERREUR
    }
