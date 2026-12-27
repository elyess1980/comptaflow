"""G-04 : table des codes HTTP (400/401/403/404/409/422/429/500) sur la vraie base."""

from __future__ import annotations

from uuid import uuid4

import pytest

from tests.fakes import (
    app_de_test,
    cle_relecteur,
    cle_user,
    client_pour,
    config_pret,
    uploader,
)

pytestmark = pytest.mark.skipif(
    not config_pret(), reason="base de dev ou cles API absentes"
)


async def test_400_export_sans_idempotency_key() -> None:
    app = app_de_test()
    async with client_pour(app) as client:
        reponse = await client.post(
            "/lots/LOT-ABSENT/export", headers={"X-API-Key": cle_relecteur()}
        )
    assert reponse.status_code == 400


async def test_401_sans_cle_et_mauvaise_cle() -> None:
    app = app_de_test()
    async with client_pour(app) as client:
        sans = await client.get("/lots/LOT-ABSENT")
        mauvaise = await client.get(
            "/lots/LOT-ABSENT", headers={"X-API-Key": "mauvaise-cle"}
        )
    assert sans.status_code == 401
    assert mauvaise.status_code == 401


async def test_403_role_insuffisant_et_dossier_interdit() -> None:
    app = app_de_test()
    async with client_pour(app) as client:
        approbation = await client.post(
            "/lots/LOT-ABSENT/approve", headers={"X-API-Key": cle_user()}, json={}
        )
        depot_interdit = await uploader(client, cle_user(), client_id="CLI-DEMO-2")
    assert approbation.status_code == 403
    assert depot_interdit.status_code == 403


async def test_404_lot_inconnu() -> None:
    app = app_de_test()
    async with client_pour(app) as client:
        reponse = await client.get(
            "/lots/LOT-INEXISTANT-XYZ", headers={"X-API-Key": cle_user()}
        )
    assert reponse.status_code == 404


async def test_409_export_sans_approbation() -> None:
    app = app_de_test()
    async with client_pour(app) as client:
        lot = (
            await uploader(
                client, cle_user(), idem=f"st-{uuid4().hex[:16]}"
            )
        ).json()["lot_id"]
        reponse = await client.post(
            f"/lots/{lot}/export",
            headers={
                "X-API-Key": cle_relecteur(),
                "Idempotency-Key": f"exp-{uuid4().hex[:16]}",
            },
        )
    assert reponse.status_code == 409


async def test_422_fichier_refuse_et_champ_inconnu() -> None:
    app = app_de_test()
    async with client_pour(app) as client:
        fichier = await uploader(
            client, cle_user(), fichiers=[("script.exe", b"MZ", "application/octet-stream")]
        )
        champ = await client.post(
            "/lots/LOT-ABSENT/approve",
            headers={"X-API-Key": cle_relecteur()},
            json={"champ_inconnu": 1},
        )
    assert fichier.status_code == 422
    assert champ.status_code == 422


async def test_429_limite_de_debit() -> None:
    app = app_de_test(limite_debit=2)
    entetes = {"X-API-Key": cle_user()}
    async with client_pour(app) as client:
        codes = [
            (await client.get("/lots/LOT-ABSENT", headers=entetes)).status_code
            for _ in range(3)
        ]
    assert codes == [404, 404, 429]


async def test_500_message_neutre_avec_correlation_id() -> None:
    app = app_de_test()

    async def panne(lot_id: str) -> None:
        raise RuntimeError("secret interne a ne pas exposer")

    app.state.depot.lire_lot = panne  # type: ignore[method-assign]
    async with client_pour(app) as client:
        reponse = await client.get(
            "/lots/LOT-ABSENT",
            headers={"X-API-Key": cle_user(), "X-Correlation-ID": "corr-test-500"},
        )
    assert reponse.status_code == 500
    corps = reponse.json()
    assert corps["detail"] == "erreur interne"
    assert corps["correlation_id"] == "corr-test-500"
    assert "secret interne" not in reponse.text
