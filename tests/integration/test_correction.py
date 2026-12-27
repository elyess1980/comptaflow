"""H-10 : correction du comptable enregistree en base (boucle de retour)."""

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
from tools.definitions.db import connexion_ro

pytestmark = pytest.mark.skipif(
    not config_pret(), reason="base de dev ou cles API absentes"
)

CORRECTION_VALIDE = {
    "journal": "AC",
    "date_ecriture": "2026-11-20",
    "lignes": [
        {"compte": "606100", "libelle": "Fournitures corrigees", "debit": "100.00", "credit": "0.00"},
        {"compte": "445660", "libelle": "TVA deductible", "debit": "20.00", "credit": "0.00"},
        {"compte": "401000", "libelle": "Fournisseur", "debit": "0.00", "credit": "120.00"},
    ],
    "justification": "Correction du compte de charge par le comptable.",
}


async def _lire_proposition(lot_id: str) -> tuple[str, str | None, str]:
    async with connexion_ro() as conn:
        async with conn.cursor() as cur:
            await cur.execute(
                "SELECT statut_correction, corrige_par, statut_validation FROM proposition WHERE lot_id = %s",
                (lot_id,),
            )
            ligne = await cur.fetchone()
            assert ligne is not None
            return str(ligne[0]), ligne[1], str(ligne[2])


async def test_correction_enregistree_en_base() -> None:
    app = app_de_test()
    async with client_pour(app) as client:
        lot = (await uploader(client, cle_user(), idem=f"corr-{uuid4().hex[:16]}")).json()
        lot_id = lot["lot_id"]
        piece_id = lot["pieces"][0]["piece_id"]
        avant = await _lire_proposition(lot_id)
        assert avant[0] == "non_corrigee"

        reponse = await client.patch(
            f"/lots/{lot_id}/propositions/{piece_id}",
            headers={"X-API-Key": cle_user()},
            json=CORRECTION_VALIDE,
        )
        assert reponse.status_code == 200
        corps = reponse.json()
        assert corps["ecritures"][0]["statut_correction"] == "corrigee"
        assert corps["ecritures"][0]["statut_validation"] == "a_valider"
        assert corps["ecritures"][0]["lignes"][0]["compte"] == "606100"

    statut_correction, corrige_par, statut_validation = await _lire_proposition(lot_id)
    assert statut_correction == "corrigee"
    assert corrige_par == "USR-DEMO-COMPTA"
    assert statut_validation == "a_valider"

    async with connexion_ro() as conn:
        async with conn.cursor() as cur:
            await cur.execute(
                "SELECT count(*) FROM audit_log WHERE objet = %s AND action = 'correction'",
                (lot_id,),
            )
            assert int((await cur.fetchone())[0]) == 1


async def test_correction_invalide_refusee_sans_modification() -> None:
    app = app_de_test()
    async with client_pour(app) as client:
        lot = (await uploader(client, cle_user(), idem=f"corr-{uuid4().hex[:16]}")).json()
        lot_id = lot["lot_id"]
        piece_id = lot["pieces"][0]["piece_id"]

        compte_inconnu = dict(
            CORRECTION_VALIDE,
            lignes=[
                {"compte": "999999", "libelle": "Invente", "debit": "100.00", "credit": "0.00"},
                {"compte": "401000", "libelle": "Fournisseur", "debit": "0.00", "credit": "100.00"},
            ],
        )
        reponse = await client.patch(
            f"/lots/{lot_id}/propositions/{piece_id}",
            headers={"X-API-Key": cle_user()},
            json=compte_inconnu,
        )
        assert reponse.status_code == 422
        assert "COMPTE_HORS_PLAN" in reponse.text

        desequilibre = dict(
            CORRECTION_VALIDE,
            lignes=[
                {"compte": "606100", "libelle": "Charge", "debit": "100.00", "credit": "0.00"},
                {"compte": "401000", "libelle": "Fournisseur", "debit": "0.00", "credit": "90.00"},
            ],
        )
        reponse = await client.patch(
            f"/lots/{lot_id}/propositions/{piece_id}",
            headers={"X-API-Key": cle_user()},
            json=desequilibre,
        )
        assert reponse.status_code == 422
        assert "DESEQUILIBREE" in reponse.text

        inconnue = await client.patch(
            f"/lots/{lot_id}/propositions/P-INEXISTANT",
            headers={"X-API-Key": cle_user()},
            json=CORRECTION_VALIDE,
        )
        assert inconnue.status_code == 404

    statut_correction, corrige_par, _ = await _lire_proposition(lot_id)
    assert statut_correction == "non_corrigee"
    assert corrige_par is None


async def test_export_refuse_apres_correction_jusqu_a_nouvelle_approbation() -> None:
    app = app_de_test()
    async with client_pour(app) as client:
        lot = (await uploader(client, cle_user(), idem=f"corr-{uuid4().hex[:16]}")).json()
        lot_id = lot["lot_id"]
        piece_id = lot["pieces"][0]["piece_id"]
        corrige = await client.patch(
            f"/lots/{lot_id}/propositions/{piece_id}",
            headers={"X-API-Key": cle_user()},
            json=CORRECTION_VALIDE,
        )
        assert corrige.status_code == 200

        refus = await client.post(
            f"/lots/{lot_id}/export",
            headers={
                "X-API-Key": cle_relecteur(),
                "Idempotency-Key": f"exp-{uuid4().hex[:16]}",
            },
        )
        assert refus.status_code == 409

        approbation = await client.post(
            f"/lots/{lot_id}/approve", headers={"X-API-Key": cle_relecteur()}, json={}
        )
        assert approbation.status_code == 200

        export = await client.post(
            f"/lots/{lot_id}/export",
            headers={
                "X-API-Key": cle_relecteur(),
                "Idempotency-Key": f"exp-{uuid4().hex[:16]}",
            },
        )
        assert export.status_code == 200
        assert "606100" in export.text
