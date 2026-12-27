"""D-13 : une piece cassee ne bloque pas le lot, statut `failed` sur cette piece."""

from __future__ import annotations

from uuid import uuid4

import pytest

from tests.fakes import (
    CSV_DEMO,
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


async def test_lot_avec_une_piece_cassee_termine_quand_meme() -> None:
    app = app_de_test()
    fichiers = [
        ("facture-demo.csv", CSV_DEMO, "text/csv"),
        ("casse.pdf", b"ceci n'est pas un PDF valide", "application/pdf"),
    ]
    async with client_pour(app) as client:
        reponse = await uploader(
            client,
            cle_user(),
            idem=f"lot-{uuid4().hex[:16]}",
            fichiers=fichiers,
        )
    assert reponse.status_code == 201
    corps = reponse.json()
    statuts_pieces = {piece["piece_id"]: piece["statut"] for piece in corps["pieces"]}
    assert sorted(statuts_pieces.values()) == ["extraite", "failed"]
    assert len(corps["ecritures"]) == 1
    assert corps["statut"] == "en_attente_validation"


async def test_lire_lot_et_isolation_des_dossiers() -> None:
    app = app_de_test()
    async with client_pour(app) as client:
        # Le relecteur depose sur CLI-DEMO-2 (dossier autorise pour lui seul).
        depot = await uploader(
            client,
            cle_relecteur(),
            client_id="CLI-DEMO-2",
            idem=f"lot-{uuid4().hex[:16]}",
            fichiers=[("facture-demo.csv", CSV_DEMO, "text/csv")],
        )
        assert depot.status_code == 201
        lot_id = depot.json()["lot_id"]

        lu = await client.get(f"/lots/{lot_id}", headers={"X-API-Key": cle_relecteur()})
        assert lu.status_code == 200
        assert lu.json()["lot_id"] == lot_id
        assert lu.json()["client_id"] == "CLI-DEMO-2"

        # Le comptable n'a pas acces a ce dossier : 404, pas de fuite.
        interdit = await client.get(f"/lots/{lot_id}", headers={"X-API-Key": cle_user()})
        assert interdit.status_code == 404
