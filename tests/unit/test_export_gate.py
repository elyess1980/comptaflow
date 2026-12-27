"""D-12 : pas d'export sans approbation humaine (controle dans le code)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from orchestration.schemas import (
    EcritureProposee,
    LigneEcriture,
    PaquetExport,
    StatutPaquet,
)
from tools.definitions.build_export_csv import ErreurExportNonApprouve, construire_csv

ECRITURE = EcritureProposee(
    piece_id="P-DEMO-1",
    journal="AC",
    date_ecriture=date(2025, 12, 1),
    lignes=[
        LigneEcriture(compte="607000", libelle="Achat", debit=Decimal("100.00")),
        LigneEcriture(compte="401000", libelle="Fournisseur", credit=Decimal("100.00")),
    ],
    confidence=0.9,
    justification="facture fournisseur",
    source_refs=["P-DEMO-1"],
)


def _paquet(statut: StatutPaquet) -> PaquetExport:
    return PaquetExport(lot_id="L-DEMO-1", ecritures_auto=[ECRITURE], statut=statut)


def test_paquet_brouillon_refuse() -> None:
    with pytest.raises(ErreurExportNonApprouve, match="validation humaine"):
        construire_csv(_paquet(StatutPaquet.BROUILLON), "USR-DEMO-CHEF")


def test_paquet_approuve_sans_approbateur_refuse() -> None:
    with pytest.raises(ErreurExportNonApprouve, match="approbateur"):
        construire_csv(_paquet(StatutPaquet.APPROUVE), None)


def test_paquet_approuve_produit_un_csv_empreinte() -> None:
    contenu, empreinte = construire_csv(_paquet(StatutPaquet.APPROUVE), "USR-DEMO-CHEF")
    assert contenu.splitlines()[0] == "piece_id,journal,date_ecriture,compte,libelle,debit,credit"
    assert contenu.count("\n") == 3  # en-tete + 2 lignes
    assert len(empreinte) == 64
