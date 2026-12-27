"""D-04 : user_id et client_id viennent du code, jamais des arguments du modele."""

from __future__ import annotations

import asyncio

import pytest

from tools.definitions import search_historique as module_histo
from tools.registry import ContexteOutil, ErreurArgumentsInvalides, appeler

CTX = ContexteOutil(user_id="USR-DEMO-COMPTA", client_id="CLI-DEMO-1")


def test_client_id_dans_les_arguments_refuse() -> None:
    with pytest.raises(ErreurArgumentsInvalides):
        asyncio.run(
            appeler(
                "search_historique",
                {"texte": "bois", "client_id": "CLI-DEMO-2"},
                CTX,
            )
        )


def test_user_id_dans_les_arguments_refuse() -> None:
    with pytest.raises(ErreurArgumentsInvalides):
        asyncio.run(
            appeler("find_doublons", {
                "fournisseur": "SARL Bois Demo",
                "date_piece": "2025-12-01",
                "montant_ttc": "1440.00",
                "user_id": "USR-DEMO-CHEF",
            }, CTX)
        )


def test_le_client_id_utilise_est_celui_du_contexte(monkeypatch: pytest.MonkeyPatch) -> None:
    vus: list[str] = []

    async def faux(client_id: str, texte: str, limite: int | None = None):
        vus.append(client_id)
        return []

    monkeypatch.setattr(module_histo, "rechercher_historique", faux)
    monkeypatch.setattr(module_histo, "base_disponible", lambda: True, raising=False)

    resultat = asyncio.run(appeler("search_historique", {"texte": "bois"}, CTX))
    assert resultat == []
    assert vus == ["CLI-DEMO-1"]
