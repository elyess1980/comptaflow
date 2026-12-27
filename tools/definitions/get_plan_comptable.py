"""Lecture du plan comptable. Aucune ecriture, role SQL en SELECT seulement."""

from __future__ import annotations

from typing import Any

from pydantic import Field

from orchestration.schemas import StrictModel
from tools.definitions.db import connexion_ro
from tools.registry import ContexteOutil, OutilSpec, enregistrer

REQUETE = """
    SELECT compte, libelle, type_compte, code_tva
    FROM plan_comptable
    WHERE (%(recherche)s::text IS NULL
           OR compte LIKE %(motif)s
           OR libelle ILIKE %(motif)s)
    ORDER BY compte
    LIMIT %(limite)s
"""


class ArgsPlanComptable(StrictModel):
    recherche: str | None = Field(default=None, max_length=80)
    limite: int = Field(default=50, ge=1, le=200)


async def lister_comptes(recherche: str | None = None, limite: int = 50) -> list[dict[str, Any]]:
    motif = f"%{recherche.strip()}%" if recherche else "%"
    params = {"recherche": recherche, "motif": motif, "limite": limite}
    async with connexion_ro() as conn:
        async with conn.cursor() as cur:
            await cur.execute(REQUETE, params)
            lignes = await cur.fetchall()
    return [
        {"compte": c, "libelle": lib, "type_compte": t, "code_tva": tva}
        for c, lib, t, tva in lignes
    ]


async def compte_autorise(compte: str) -> bool:
    """Vrai si le compte existe dans le plan comptable."""
    if not compte.isdigit():
        return False
    async with connexion_ro() as conn:
        async with conn.cursor() as cur:
            await cur.execute("SELECT 1 FROM plan_comptable WHERE compte = %s", (compte,))
            return await cur.fetchone() is not None


def _handler(args: ArgsPlanComptable, contexte: ContexteOutil) -> Any:
    from tools.definitions.db import base_disponible

    if not base_disponible():
        raise RuntimeError("plan comptable indisponible : DATABASE_RO_URL absent")
    return lister_comptes(args.recherche, args.limite)


enregistrer(
    OutilSpec(
        nom="get_plan_comptable",
        description="Liste les comptes du plan comptable (filtre optionnel par numero ou libelle).",
        args_model=ArgsPlanComptable,
        handler=_handler,
    )
)
