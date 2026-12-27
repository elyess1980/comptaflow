"""G-06 : Idempotency-Key sur l'upload (double envoi = un seul lot, meme reponse)."""

from __future__ import annotations

from uuid import uuid4

import pytest

from tests.fakes import (
    CSV_DEMO,
    app_de_test,
    cle_user,
    client_pour,
    config_pret,
    uploader,
)
from tools.definitions.db import connexion_ro

pytestmark = pytest.mark.skipif(
    not config_pret(), reason="base de dev ou cles API absentes"
)


async def _compter_lots(lot_id: str) -> int:
    async with connexion_ro() as conn:
        async with conn.cursor() as cur:
            await cur.execute("SELECT count(*) FROM lot WHERE lot_id = %s", (lot_id,))
            return int((await cur.fetchone())[0])


async def test_double_envoi_meme_cle_un_seul_lot() -> None:
    app = app_de_test()
    cle_idem = f"idem-{uuid4().hex[:16]}"
    async with client_pour(app) as client:
        premier = await uploader(client, cle_user(), idem=cle_idem)
        second = await uploader(client, cle_user(), idem=cle_idem)

    assert premier.status_code == 201
    assert second.status_code == 200
    corps1, corps2 = premier.json(), second.json()
    assert corps1["lot_id"] == corps2["lot_id"]
    assert corps2["idempotent"] is True
    assert len(corps1["ecritures"]) == len(corps2["ecritures"]) == 1
    assert await _compter_lots(corps1["lot_id"]) == 1


async def test_cles_differentes_donnent_deux_lots() -> None:
    app = app_de_test()
    async with client_pour(app) as client:
        premier = await uploader(client, cle_user(), idem=f"idem-{uuid4().hex[:16]}")
        second = await uploader(
            client,
            cle_user(),
            idem=f"idem-{uuid4().hex[:16]}",
            fichiers=[("autre.csv", CSV_DEMO, "text/csv")],
        )
    assert premier.status_code == 201 and second.status_code == 201
    assert premier.json()["lot_id"] != second.json()["lot_id"]
