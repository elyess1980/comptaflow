"""Construction du CSV d'export.

Le controle humain est reverifie ici, dans le code : un paquet non approuve
ne produit aucun fichier. L'approbation est relue en base (proposition
statut_validation='approuve' + corrige_par), et l'approbateur attendu vient
du ContexteOutil pose par l'API, jamais du modele.
"""

from __future__ import annotations

import csv
import hashlib
import io
from decimal import Decimal
from typing import Any

from pydantic import ConfigDict, Field

from orchestration.schemas import (
    EcritureProposee,
    LigneEcriture,
    PaquetExport,
    StatutPaquet,
    StrictModel,
)
from tools.definitions.db import base_disponible, connexion_ro
from tools.registry import ContexteOutil, OutilSpec, enregistrer

COLONNES = [
    "piece_id",
    "journal",
    "date_ecriture",
    "compte",
    "libelle",
    "debit",
    "credit",
]


class ErreurExportNonApprouve(Exception):
    """Le paquet n'est pas approuve : rien ne doit sortir."""


class ErreurLotIntrouvable(Exception):
    """Le lot n'existe pas pour le dossier courant."""


class ArgsExport(StrictModel):
    lot_id: str = Field(min_length=1, max_length=64)


class ResultatExport(StrictModel):
    # Le CSV garde ses fins de ligne exactes : pas de suppression d'espaces.
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=False)

    lot_id: str
    contenu: str
    empreinte_sha256: str


def construire_csv(paquet: PaquetExport, approuve_par: str | None) -> tuple[str, str]:
    """Renvoie (contenu_csv, empreinte_sha256). Leve si le paquet n'est pas approuve."""
    if paquet.statut != StatutPaquet.APPROUVE:
        raise ErreurExportNonApprouve(
            f"statut '{paquet.statut.value}' : validation humaine requise avant export"
        )
    if not approuve_par:
        raise ErreurExportNonApprouve("aucun approbateur identifie : export refuse")

    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=COLONNES, lineterminator="\n")
    writer.writeheader()
    for ecriture in paquet.ecritures_auto + paquet.ecritures_a_valider:
        for ligne in ecriture.lignes:
            writer.writerow(
                {
                    "piece_id": ecriture.piece_id,
                    "journal": ecriture.journal,
                    "date_ecriture": ecriture.date_ecriture.isoformat(),
                    "compte": ligne.compte,
                    "libelle": ligne.libelle,
                    "debit": f"{ligne.debit:.2f}",
                    "credit": f"{ligne.credit:.2f}",
                }
            )
    contenu = buffer.getvalue()
    empreinte = hashlib.sha256(contenu.encode("utf-8")).hexdigest()
    return contenu, empreinte


async def charger_paquet_approuve(lot_id: str, client_id: str) -> tuple[PaquetExport, str]:
    """Relit en base un lot approuve du dossier courant.

    Leve ErreurLotIntrouvable si le lot n'existe pas pour ce dossier,
    ErreurExportNonApprouve si l'approbation humaine manque.
    """
    async with connexion_ro() as conn:
        async with conn.cursor() as cur:
            await cur.execute(
                "SELECT 1 FROM lot WHERE lot_id = %s AND client_id = %s",
                (lot_id, client_id),
            )
            if await cur.fetchone() is None:
                raise ErreurLotIntrouvable(f"lot introuvable pour ce dossier : {lot_id}")

            await cur.execute(
                """SELECT proposition_id, piece_id, journal, date_ecriture, code_tva,
                          confidence, justification, source_refs, statut_validation, corrige_par
                   FROM proposition
                   WHERE lot_id = %s
                   ORDER BY proposition_id""",
                (lot_id,),
            )
            propositions = await cur.fetchall()

            actives = [ligne for ligne in propositions if ligne[8] != "refuse"]
            if not actives:
                raise ErreurExportNonApprouve("aucune ecriture a exporter pour ce lot")

            non_approuvees = [ligne for ligne in actives if ligne[8] != "approuve" or not ligne[9]]
            if non_approuvees:
                raise ErreurExportNonApprouve(
                    f"{len(non_approuvees)} ecriture(s) non approuvee(s) : "
                    "validation humaine requise avant export"
                )

            approbateurs = sorted({str(ligne[9]) for ligne in actives})
            if len(approbateurs) != 1:
                raise ErreurExportNonApprouve(
                    "approbateur ambigu : plusieurs auteurs d'approbation"
                )
            approuve_par = approbateurs[0]

            ids = [ligne[0] for ligne in actives]
            await cur.execute(
                """SELECT proposition_id, compte, libelle, debit, credit
                   FROM proposition_ligne
                   WHERE proposition_id = ANY(%s)
                   ORDER BY ligne_id""",
                (ids,),
            )
            lignes_par_prop: dict[int, list[LigneEcriture]] = {}
            for pid, compte, libelle, debit, credit in await cur.fetchall():
                lignes_par_prop.setdefault(pid, []).append(
                    LigneEcriture(
                        compte=compte,
                        libelle=libelle,
                        debit=Decimal(str(debit)),
                        credit=Decimal(str(credit)),
                    )
                )

    ecritures: list[EcritureProposee] = []
    for (
        pid,
        piece_id,
        journal,
        date_ecriture,
        code_tva,
        confidence,
        justification,
        source_refs,
        _statut,
        _corrige_par,
    ) in actives:
        ecritures.append(
            EcritureProposee(
                piece_id=piece_id,
                journal=journal,
                date_ecriture=date_ecriture,
                lignes=lignes_par_prop.get(pid, []),
                code_tva=code_tva or "",
                confidence=float(confidence),
                justification=justification,
                source_refs=list(source_refs or []),
            )
        )

    paquet = PaquetExport(
        lot_id=lot_id,
        ecritures_auto=ecritures,
        statut=StatutPaquet.APPROUVE,
    )
    return paquet, approuve_par


async def _handler(args: ArgsExport, contexte: ContexteOutil) -> ResultatExport:
    if not base_disponible():
        raise ErreurExportNonApprouve("base indisponible : export impossible")
    paquet, approuve_par = await charger_paquet_approuve(args.lot_id, contexte.client_id)
    if contexte.approbateur and contexte.approbateur != approuve_par:
        raise ErreurExportNonApprouve(
            "approbateur du contexte different de l'approbateur enregistre"
        )
    contenu, empreinte = construire_csv(paquet, approuve_par)
    return ResultatExport(lot_id=args.lot_id, contenu=contenu, empreinte_sha256=empreinte)


enregistrer(
    OutilSpec(
        nom="build_export_csv",
        description="Construit le CSV d'un lot approuve. Refuse si l'approbation humaine manque.",
        args_model=ArgsExport,
        handler=_handler,
    )
)
