"""Boucle d'outils bornee.

Trois limites viennent de rules.yaml, pas du modele :
- max_etapes_boucle : nombre d'appels d'outils ;
- tokens_max_par_piece / tokens_max_par_lot : budget de tokens (orchestration/budget.py) ;
- timeout_secondes : duree maximale.

Chaque appel passe par tools.registry : liste blanche, arguments stricts,
identifiants injectes par le code.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Any, Awaitable, Callable

from governance.policies.loader import seuils
from orchestration.budget import BudgetTokens, ErreurBudget
from orchestration.schemas import StrictModel
from tools.registry import ContexteOutil, appeler


class ErreurBoucle(Exception):
    """La boucle s'arrete : etapes, tokens ou duree depasses."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message


class AppelOutil(StrictModel):
    """Un appel demande par le planificateur."""

    outil: str
    arguments: dict[str, Any] = {}
    tokens: int = 0


class ResultatBoucle(StrictModel):
    """Ce que la boucle a fait, dans l'ordre."""

    appels: list[dict[str, Any]] = []
    termine: bool = False
    tokens: int = 0


Planificateur = Callable[[int, list[dict[str, Any]]], Awaitable[AppelOutil | None]]


async def executer_boucle(
    planificateur: Planificateur,
    contexte: ContexteOutil,
    max_etapes: int | None = None,
    budget: BudgetTokens | None = None,
) -> ResultatBoucle:
    """Appelle le planificateur, execute ses outils, s'arrete a la limite.

    `budget` peut etre partage entre plusieurs pieces d'un meme lot : appeler
    `budget.nouvelle_piece()` entre deux pieces.
    """
    limite = max_etapes or int(seuils().get("max_etapes_boucle", 6))
    delai = float(seuils().get("timeout_secondes", 60))
    compteur = budget or BudgetTokens()

    appels: list[dict[str, Any]] = []
    tokens = 0

    async def _tourner() -> ResultatBoucle:
        nonlocal tokens
        for etape in range(limite):
            demande = await planificateur(etape, appels)
            if demande is None:
                return ResultatBoucle(appels=appels, termine=True, tokens=tokens)
            if len(appels) >= limite:
                raise ErreurBoucle(
                    "BOUCLE_NON_BORNEE",
                    f"limite de {limite} etapes atteinte sans conclusion",
                )
            try:
                compteur.ajouter(demande.tokens)
            except ErreurBudget as erreur:
                raise ErreurBoucle(erreur.code, erreur.message) from erreur
            tokens += max(0, demande.tokens)
            resultat = await appeler(demande.outil, demande.arguments, contexte)
            appels.append(
                {"outil": demande.outil, "arguments": demande.arguments, "resultat": resultat}
            )
        raise ErreurBoucle(
            "BOUCLE_NON_BORNEE",
            f"limite de {limite} etapes atteinte sans conclusion",
        )

    try:
        return await asyncio.wait_for(_tourner(), timeout=delai)
    except asyncio.TimeoutError as erreur:
        raise ErreurBoucle(
            "TIMEOUT", f"la boucle a depasse {int(delai)} secondes"
        ) from erreur
