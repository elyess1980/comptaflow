"""G-07 : validation des fichiers deposes (type, taille, vide, client_id)."""

from __future__ import annotations

import pytest

from tests.fakes import CSV_DEMO, app_de_test, cle_user, client_pour, uploader


class DepotFidele:
    async def sante(self) -> bool:
        return True

    async def client_autorise(self, user_id: str, client_id: str) -> bool:
        return client_id == "CLI-DEMO-1"

    async def lire_lot(self, lot_id: str) -> None:
        return None


pytestmark = pytest.mark.skipif(not cle_user(), reason="USER_KEY absent de .env")


def _app() -> object:
    return app_de_test(depot=DepotFidele())


async def test_extension_exe_refusee_422() -> None:
    async with client_pour(_app()) as client:
        reponse = await uploader(
            client,
            cle_user(),
            fichiers=[("programme.exe", b"MZ\x90\x00", "application/octet-stream")],
        )
    assert reponse.status_code == 422
    assert "type de fichier refuse" in reponse.text


async def test_fichier_trop_gros_refuse_413(monkeypatch) -> None:
    from api.routes import pieces

    monkeypatch.setattr(
        pieces,
        "regles_api",
        lambda: {
            "taille_max_upload_octets": 100,
            "extensions_autorisees": [".csv"],
        },
    )
    gros = b"a" * 101
    async with client_pour(_app()) as client:
        reponse = await uploader(
            client, cle_user(), fichiers=[("gros.csv", gros, "text/csv")]
        )
    assert reponse.status_code == 413


async def test_fichier_vide_refuse_422() -> None:
    async with client_pour(_app()) as client:
        reponse = await uploader(
            client, cle_user(), fichiers=[("vide.csv", b"", "text/csv")]
        )
    assert reponse.status_code == 422


async def test_client_id_invalide_refuse_422() -> None:
    async with client_pour(_app()) as client:
        reponse = await uploader(client, cle_user(), client_id="CLI DEMO;DROP")
    assert reponse.status_code == 422


async def test_idempotency_key_invalide_refusee_422() -> None:
    async with client_pour(_app()) as client:
        reponse = await uploader(
            client, cle_user(), idem="x", fichiers=[("facture.csv", CSV_DEMO, "text/csv")]
        )
    assert reponse.status_code == 422
