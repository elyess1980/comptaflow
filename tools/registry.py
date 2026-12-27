"""Registre d'outils : liste blanche, arguments stricts, identifiants injectes.

Trois regles de securite vivent ici et pas dans un prompt :
1. Seuls les noms de rules.yaml (outils_autorises) peuvent etre appeles.
2. Les arguments sont valides par un modele Pydantic strict : un champ en trop
   est refuse, donc le LLM ne peut pas fournir user_id ni client_id.
3. user_id / client_id / approbateur viennent du ContexteOutil, c'est-a-dire du
   code appelant, jamais du modele.
"""

from __future__ import annotations

import inspect
from dataclasses import dataclass
from typing import Any, Awaitable, Callable

from pydantic import BaseModel, ValidationError

from governance.guardrails.safety import verifier_outil
from governance.policies.loader import outils_autorises


class ErreurOutilInconnu(Exception):
    """Le nom n'existe pas dans le registre (meme s'il est autorise)."""


class ErreurArgumentsInvalides(Exception):
    """Les arguments ne respectent pas le modele strict de l'outil."""


@dataclass(frozen=True)
class ContexteOutil:
    """Identite de l'appel, fixee par le code, hors de portee du modele."""

    user_id: str
    client_id: str
    role: str = "comptable"
    approbateur: str | None = None


Handler = Callable[[BaseModel, ContexteOutil], Any | Awaitable[Any]]


@dataclass(frozen=True)
class OutilSpec:
    nom: str
    description: str
    args_model: type[BaseModel]
    handler: Handler

    def schema(self) -> dict[str, Any]:
        """Schema JSON des arguments, sans identifiant d'appel."""
        return {
            "name": self.nom,
            "description": self.description,
            "parameters": self.args_model.model_json_schema(),
        }


_REGISTRE: dict[str, OutilSpec] = {}
_CHARGE = False


def enregistrer(spec: OutilSpec) -> None:
    if spec.nom not in outils_autorises():
        raise ValueError(f"outil non declare dans rules.yaml : {spec.nom}")
    _REGISTRE[spec.nom] = spec


def _charger_definitions() -> None:
    """Importe les modules d'outils une seule fois (ils s'enregistrent)."""
    global _CHARGE
    if _CHARGE:
        return
    from tools.definitions import (  # noqa: F401
        build_export_csv,
        find_doublons,
        get_plan_comptable,
        parse_piece,
        search_historique,
    )

    _CHARGE = True


def lister_outils() -> list[str]:
    _charger_definitions()
    return sorted(_REGISTRE)


def schemas_pour_llm() -> list[dict[str, Any]]:
    _charger_definitions()
    return [_REGISTRE[nom].schema() for nom in sorted(_REGISTRE)]


async def appeler(nom: str, arguments: dict[str, Any] | None, contexte: ContexteOutil) -> Any:
    """Verifie la liste blanche, valide les arguments, appelle l'outil."""
    _charger_definitions()
    verifier_outil(nom, outils_autorises())

    spec = _REGISTRE.get(nom)
    if spec is None:
        raise ErreurOutilInconnu(f"outil absent du registre : {nom}")

    try:
        args = spec.args_model.model_validate(arguments or {})
    except ValidationError as erreur:
        raise ErreurArgumentsInvalides(str(erreur)) from erreur

    resultat = spec.handler(args, contexte)
    if inspect.isawaitable(resultat):
        return await resultat
    return resultat
