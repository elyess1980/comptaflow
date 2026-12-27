"""Detection de doublons : meme fournisseur, meme montant, ecart de date borne.

La fenetre et l'ecart viennent de rules.yaml, pas du modele.
"""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from typing import Any, Iterable, Sequence

from pydantic import Field

from governance.policies.loader import seuils
from orchestration.schemas import Montant, StrictModel
from tools.definitions.db import connexion_ro
from tools.registry import ContexteOutil, OutilSpec, enregistrer


class Candidat(StrictModel):
    """Une ecriture deja en base, en lecture seule."""

    ecriture_id: int
    date_ecriture: date
    fournisseur: str | None = None
    libelle: str = ""
    montant: Montant
    compte: str


class Doublon(StrictModel):
    ecriture_id: int
    date_ecriture: date
    libelle: str
    montant: Decimal
    ecart_jours: int
    ecart_centimes: int
    preuve: str


class ArgsDoublons(StrictModel):
    fournisseur: str = Field(min_length=1, max_length=120)
    date_piece: date
    montant_ttc: Montant
    fenetre_jours: int = Field(default=3, ge=0, le=30)
    ecart_centimes: int = Field(default=0, ge=0, le=500)


def _normaliser(nom: str | None) -> str:
    return " ".join((nom or "").casefold().split())


def chercher_doublons(
    fournisseur: str,
    date_piece: date,
    montant_ttc: Decimal,
    historique: Iterable[Candidat],
    fenetre_jours: int = 3,
    ecart_centimes: int = 0,
) -> list[Doublon]:
    """Renvoie les ecritures suspectes, avec la preuve chiffree de chaque match."""
    cible_fournisseur = _normaliser(fournisseur)
    cible_centimes = int((montant_ttc * 100).to_integral_value())
    trouves: list[Doublon] = []
    for item in historique:
        if _normaliser(item.fournisseur) != cible_fournisseur:
            continue
        ecart_jours = abs((item.date_ecriture - date_piece).days)
        if ecart_jours > fenetre_jours:
            continue
        ecart = abs(int((item.montant * 100).to_integral_value()) - cible_centimes)
        if ecart > ecart_centimes:
            continue
        trouves.append(
            Doublon(
                ecriture_id=item.ecriture_id,
                date_ecriture=item.date_ecriture,
                libelle=item.libelle,
                montant=item.montant,
                ecart_jours=ecart_jours,
                ecart_centimes=ecart,
                preuve=(
                    f"meme fournisseur '{fournisseur}', ecart de date {ecart_jours} j "
                    f"(fenetre {fenetre_jours} j), ecart de montant {ecart} centime(s)"
                ),
            )
        )
    return sorted(trouves, key=lambda d: (d.ecart_jours, d.ecart_centimes))


async def _charger_candidats(
    client_id: str, fournisseur: str, date_piece: date, fenetre_jours: int
) -> Sequence[Candidat]:
    debut = date_piece - timedelta(days=fenetre_jours)
    fin = date_piece + timedelta(days=fenetre_jours)
    requete = """
        SELECT ecriture_id, date_ecriture, fournisseur, libelle,
               GREATEST(debit, credit) AS montant, compte
        FROM ecriture_historique
        WHERE client_id = %s
          AND date_ecriture BETWEEN %s AND %s
          AND lower(coalesce(fournisseur, '')) = lower(%s)
    """
    async with connexion_ro() as conn:
        async with conn.cursor() as cur:
            await cur.execute(requete, (client_id, debut, fin, fournisseur))
            lignes = await cur.fetchall()
    return [
        Candidat(
            ecriture_id=int(eid),
            date_ecriture=d,
            fournisseur=f,
            libelle=lib or "",
            montant=Decimal(str(m)),
            compte=c,
        )
        for eid, d, f, lib, m, c in lignes
    ]


def _handler(args: ArgsDoublons, contexte: ContexteOutil) -> Any:
    import asyncio

    from tools.definitions.db import base_disponible

    if not base_disponible():
        raise RuntimeError("doublons indisponibles : DATABASE_RO_URL absent")

    async def _run() -> list[dict[str, Any]]:
        candidats = await _charger_candidats(
            contexte.client_id, args.fournisseur, args.date_piece, args.fenetre_jours
        )
        return [
            d.model_dump(mode="json")
            for d in chercher_doublons(
                args.fournisseur,
                args.date_piece,
                args.montant_ttc,
                candidats,
                args.fenetre_jours,
                args.ecart_centimes,
            )
        ]

    return _run()


enregistrer(
    OutilSpec(
        nom="find_doublons",
        description="Cherche dans le dossier courant une ecriture proche (meme fournisseur, meme montant, +/- quelques jours).",
        args_model=ArgsDoublons,
        handler=_handler,
    )
)
