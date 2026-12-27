"""G-05 : limite de debit par cle API (unitaire, sans base)."""

from __future__ import annotations

import pytest

from api.middleware.debit import LimiteurDebit
from tests.fakes import app_de_test, cle_user, client_pour, config_pret


class FausseHorloge:
    def __init__(self) -> None:
        self.maintenant = 0.0

    def __call__(self) -> float:
        return self.maintenant


def test_limiteur_autorise_puis_refuse() -> None:
    horloge = FausseHorloge()
    limiteur = LimiteurDebit(limite=3, fenetre_secondes=60.0, horloge=horloge)
    assert [limiteur.autoriser("cle-a") for _ in range(3)] == [True, True, True]
    assert limiteur.autoriser("cle-a") is False
    # Une autre cle n'est pas penalisee.
    assert limiteur.autoriser("cle-b") is True


def test_limiteur_libere_apres_la_fenetre() -> None:
    horloge = FausseHorloge()
    limiteur = LimiteurDebit(limite=2, fenetre_secondes=60.0, horloge=horloge)
    assert limiteur.autoriser("cle-a") is True
    assert limiteur.autoriser("cle-a") is True
    assert limiteur.autoriser("cle-a") is False
    horloge.maintenant = 61.0
    assert limiteur.autoriser("cle-a") is True


class DepotFidele:
    async def sante(self) -> bool:
        return True

    async def client_autorise(self, user_id: str, client_id: str) -> bool:
        return True

    async def lire_lot(self, lot_id: str) -> None:
        return None


@pytest.mark.skipif(not cle_user(), reason="USER_KEY absent de .env")
async def test_API_renvoie_429_au_dela_de_la_limite() -> None:
    app = app_de_test(limite_debit=2, depot=DepotFidele())
    entetes = {"X-API-Key": cle_user()}
    async with client_pour(app) as client:
        code1 = (await client.get("/lots/LOT-ABSENT", headers=entetes)).status_code
        code2 = (await client.get("/lots/LOT-ABSENT", headers=entetes)).status_code
        code3 = (await client.get("/lots/LOT-ABSENT", headers=entetes)).status_code
    assert (code1, code2, code3) == (404, 404, 429)
