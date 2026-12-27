"""F-03 / C-09 : export sans approbation = refus 409, rien n'est ecrit."""

from __future__ import annotations

import hashlib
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
from tools.definitions.db import connexion_ro

pytestmark = pytest.mark.skipif(
    not config_pret(), reason="base de dev ou cles API absentes"
)


async def _valeur(sql: str, params: tuple) -> int:
    async with connexion_ro() as conn:
        async with conn.cursor() as cur:
            await cur.execute(sql, params)
            return int((await cur.fetchone())[0])


async def test_parcours_approbation_puis_export() -> None:
    app = app_de_test()
    async with client_pour(app) as client:
        reponse = await uploader(client, cle_user(), idem=f"exp-{uuid4().hex[:16]}")
        assert reponse.status_code == 201
        lot_id = reponse.json()["lot_id"]
        assert reponse.json()["statut"] == "en_attente_validation"

        # 1. Export direct sans approbation : 409, aucune ligne export.
        cle_export = f"csv-{uuid4().hex[:16]}"
        refus = await client.post(
            f"/lots/{lot_id}/export",
            headers={"X-API-Key": cle_relecteur(), "Idempotency-Key": cle_export},
        )
        assert refus.status_code == 409
        assert await _valeur("SELECT count(*) FROM export WHERE lot_id = %s", (lot_id,)) == 0

        # 2. Approbation avec la cle comptable : 403, la base ne change pas.
        interdit = await client.post(
            f"/lots/{lot_id}/approve", headers={"X-API-Key": cle_user()}, json={}
        )
        assert interdit.status_code == 403
        assert (
            await _valeur(
                "SELECT count(*) FROM proposition WHERE lot_id = %s AND statut_validation = 'approuve'",
                (lot_id,),
            )
            == 0
        )

        # 3. Approbation par le relecteur.
        approuve = await client.post(
            f"/lots/{lot_id}/approve", headers={"X-API-Key": cle_relecteur()}, json={}
        )
        assert approuve.status_code == 200
        assert approuve.json()["propositions_approuvees"] == 1
        assert (
            await _valeur(
                "SELECT count(*) FROM proposition WHERE lot_id = %s AND statut_validation = 'approuve' AND corrige_par IS NOT NULL",
                (lot_id,),
            )
            == 1
        )

        # 4. Export CSV apres approbation.
        export = await client.post(
            f"/lots/{lot_id}/export",
            headers={"X-API-Key": cle_relecteur(), "Idempotency-Key": cle_export},
        )
        assert export.status_code == 200
        assert export.headers["content-type"].startswith("text/csv")
        lignes = export.text.splitlines()
        assert lignes[0] == "piece_id,journal,date_ecriture,compte,libelle,debit,credit"
        assert len(lignes) == 4  # en-tete + 3 lignes d'ecriture
        empreinte = export.headers["X-Empreinte-SHA256"]
        assert empreinte == hashlib.sha256(export.text.encode("utf-8")).hexdigest()
        assert await _valeur("SELECT count(*) FROM export WHERE lot_id = %s", (lot_id,)) == 1

        # 5. Rejeu avec la meme cle : 409.
        rejeu = await client.post(
            f"/lots/{lot_id}/export",
            headers={"X-API-Key": cle_relecteur(), "Idempotency-Key": cle_export},
        )
        assert rejeu.status_code == 409

        # 6. Cle comptable sur l'export : 403.
        interdit_export = await client.post(
            f"/lots/{lot_id}/export",
            headers={"X-API-Key": cle_user(), "Idempotency-Key": f"csv-{uuid4().hex[:16]}"},
        )
        assert interdit_export.status_code == 403

    # 7. Audit en ajout seul : upload, proposition, approbation, export presents.
    async with connexion_ro() as conn:
        async with conn.cursor() as cur:
            await cur.execute(
                "SELECT action FROM audit_log WHERE objet = %s ORDER BY audit_id",
                (lot_id,),
            )
            actions = [ligne[0] for ligne in await cur.fetchall()]
    assert {"upload", "proposition", "approbation", "export"} <= set(actions)
