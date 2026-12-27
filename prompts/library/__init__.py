"""Bibliotheque de prompts versionnes.

Aucun prompt n'est ecrit dans le code des agents : ils viennent tous d'ici.
Chaque module expose PROMPT_VERSION et SYSTEM_PROMPT.
"""

from __future__ import annotations

from prompts.library import (
    audit_risque_prompt,
    collecte_tri_prompt,
    imputation_prompt,
    juge_eval_prompt,
    supervisor_prompt,
    validation_export_prompt,
)

PROMPTS = {
    "supervisor": supervisor_prompt,
    "collecte_tri": collecte_tri_prompt,
    "imputation": imputation_prompt,
    "audit_risque": audit_risque_prompt,
    "validation_export": validation_export_prompt,
    "juge_eval": juge_eval_prompt,
}

__all__ = ["PROMPTS", "charger", "version"]


def charger(nom: str) -> str:
    """Renvoie le texte du prompt demande."""
    if nom not in PROMPTS:
        raise KeyError(f"prompt inconnu : {nom}")
    return PROMPTS[nom].SYSTEM_PROMPT


def version(nom: str) -> str:
    """Renvoie la version du prompt demande (tracee avec le modele)."""
    if nom not in PROMPTS:
        raise KeyError(f"prompt inconnu : {nom}")
    return PROMPTS[nom].PROMPT_VERSION
