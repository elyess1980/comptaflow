"""Chargement des regles metier depuis rules.yaml (avec cache)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import yaml

RULES_PATH = Path(__file__).resolve().parent / "rules.yaml"


@lru_cache(maxsize=1)
def load_rules(path: Path = RULES_PATH) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def seuils() -> dict:
    return load_rules()["seuils"]


def securite() -> dict:
    return load_rules().get("securite", {})


def outils_autorises() -> list[str]:
    return list(load_rules()["outils_autorises"])


def journaux_autorises() -> list[str]:
    return list(load_rules()["journaux_autorises"])


def imputation() -> dict:
    """Prefixes de comptes et journal par type de piece (etape 6)."""
    return load_rules()["imputation"]


def api() -> dict:
    """Limite de debit, taille et types de fichiers acceptes (etape 7)."""
    return load_rules().get("api", {})


def evaluation() -> dict:
    """Reglages et tarifs des evaluations (etape 8)."""
    return load_rules().get("evaluation", {})
