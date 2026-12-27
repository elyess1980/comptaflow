"""D-03 : isolation par dossier et lecture seule (base de dev requise)."""

from __future__ import annotations

import pytest

from tools.definitions.db import base_disponible
from tools.definitions.get_plan_comptable import compte_autorise, lister_comptes
from tools.definitions.search_historique import rechercher_historique

pytestmark = pytest.mark.skipif(
    not base_disponible(), reason="DATABASE_RO_URL absent : base de dev non configuree"
)


async def test_historique_filtre_sur_un_seul_dossier() -> None:
    lignes = await rechercher_historique("CLI-DEMO-1", "bois", limite=5)
    assert lignes, "l'historique de demo doit contenir la facture bois"
    assert all("bois" in ligne["libelle"].casefold() or "bois" in (ligne["fournisseur"] or "").casefold() for ligne in lignes)


async def test_dossier_sans_historique_ne_voit_rien() -> None:
    lignes = await rechercher_historique("CLI-INEXISTANT", "bois", limite=5)
    assert lignes == []


async def test_plan_comptable_lu_et_compte_inconnu_refuse() -> None:
    comptes = await lister_comptes()
    assert len(comptes) >= 10
    assert await compte_autorise("607000") is True
    assert await compte_autorise("999999") is False
    assert await compte_autorise("DROP TABLE") is False
