"""Lecture minimale du fichier .env, sans journaliser les valeurs.

On ne veut pas qu'un secret parte dans un log. Ce module renvoie un dict
de chaines brutes, utilise seulement par les scripts de controle.
"""

from __future__ import annotations

import os
from pathlib import Path

ENV_FILE = Path(__file__).resolve().parents[1] / ".env"


def parse_env_file(path: Path = ENV_FILE) -> dict[str, str]:
    """Lit un fichier .env simple : CLE=valeur, # pour les commentaires."""
    values: dict[str, str] = {}
    if not path.exists():
        return values
    for raw in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def get_setting(name: str, default: str | None = None) -> str | None:
    """Cherche d'abord dans l'environnement, puis dans .env."""
    from_env = os.environ.get(name)
    if from_env:
        return from_env
    return parse_env_file().get(name) or default
