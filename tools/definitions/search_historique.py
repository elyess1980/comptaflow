"""Recherche dans l'historique d'imputation : texte + trigramme, pas de vecteurs.

Le client_id vient toujours du contexte, jamais d'un argument du modele.
"""

from __future__ import annotations

from typing import Any

from pydantic import Field

from governance.policies.loader import seuils
from orchestration.schemas import StrictModel
from tools.definitions.db import connexion_ro
from tools.registry import ContexteOutil, OutilSpec, enregistrer

REQUETE = """
    SELECT ecriture_id, date_ecriture, journal, fournisseur, libelle,
           compte, debit, credit, code_tva,
           GREATEST(similarity(libelle, %(texte)s),
                    similarity(coalesce(fournisseur, ''), %(texte)s)) AS score
    FROM ecriture_historique
    WHERE client_id = %(client_id)s
      AND (libelle ILIKE %(motif)s
           OR coalesce(fournisseur, '') ILIKE %(motif)s
           OR similarity(libelle, %(texte)s) > 0.2
           OR similarity(coalesce(fournisseur, ''), %(texte)s) > 0.2)
    ORDER BY score DESC, date_ecriture DESC
    LIMIT %(limite)s
"""


class ArgsHistorique(StrictModel):
    texte: str = Field(min_length=1, max_length=200)
    limite: int = Field(default=5, ge=1, le=20)


async def rechercher_historique(
    client_id: str, texte: str, limite: int | None = None
) -> list[dict[str, Any]]:
    if not client_id:
        raise ValueError("client_id obligatoire")
    maxi = int(seuils().get("max_historique_extraits", 5))
    params = {
        "client_id": client_id,
        "texte": texte.strip(),
        "motif": f"%{texte.strip()}%",
        "limite": min(limite or maxi, maxi),
    }
    async with connexion_ro() as conn:
        async with conn.cursor() as cur:
            await cur.execute(REQUETE, params)
            lignes = await cur.fetchall()
    return [
        {
            "ecriture_id": int(eid),
            "date_ecriture": d.isoformat(),
            "journal": j,
            "fournisseur": f,
            "libelle": lib,
            "compte": c,
            "debit": str(debit),
            "credit": str(credit),
            "code_tva": tva,
            "score": float(score),
        }
        for eid, d, j, f, lib, c, debit, credit, tva, score in lignes
    ]


def _handler(args: ArgsHistorique, contexte: ContexteOutil) -> Any:
    from tools.definitions.db import base_disponible

    if not base_disponible():
        raise RuntimeError("historique indisponible : DATABASE_RO_URL absent")
    return rechercher_historique(contexte.client_id, args.texte, args.limite)


enregistrer(
    OutilSpec(
        nom="search_historique",
        description="Cherche des ecritures passees du dossier courant par texte (fournisseur ou libelle).",
        args_model=ArgsHistorique,
        handler=_handler,
    )
)
