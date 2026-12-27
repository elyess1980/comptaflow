"""I-01 / I-02 : webhooks signes HMAC-SHA256 et rejeu bloque par Idempotency-Key."""

from __future__ import annotations

import hashlib
import json
from uuid import uuid4

import pytest

from api.routes.webhooks import signer
from orchestration.envfile import get_setting
from tests.fakes import app_de_test, client_pour, config_pret
from tools.definitions.db import connexion_ro

SECRET = (get_setting("WEBHOOK_SECRET") or "").strip()
pytestmark = pytest.mark.skipif(
    not config_pret() or not SECRET,
    reason="base de dev, cles API ou WEBHOOK_SECRET absents",
)


def _charge(piece_id: str) -> dict:
    return {
        "evenement": "piece.deposee",
        "client_id": "CLI-DEMO-1",
        "piece": {
            "piece_id": piece_id,
            "type": "facture_achat",
            "fournisseur": "Fournisseur Fictif Webhook",
            "date_piece": "2026-11-20",
            "devise": "EUR",
            "montant_ht": "100.00",
            "montant_tva": "20.00",
            "montant_ttc": "120.00",
            "taux_tva": None,
            "numero_piece": "WH-001",
            "confidence": 0.95,
            "champs_manquants": [],
            "non_lisible": False,
        },
    }


def _lot_attendu(cle_idem: str, client_id: str = "CLI-DEMO-1") -> str:
    return "LOT-W" + hashlib.sha256(
        f"{client_id}:{cle_idem}".encode("utf-8")
    ).hexdigest()[:11].upper()


async def _compter(sql: str, params: tuple) -> int:
    async with connexion_ro() as conn:
        async with conn.cursor() as cur:
            await cur.execute(sql, params)
            return int((await cur.fetchone())[0])


async def test_I01_signature_invalide_401_rien_en_base() -> None:
    app = app_de_test()
    cle_idem = f"wh-{uuid4().hex[:16]}"
    corps = json.dumps(_charge("P-WH-INVALIDE")).encode("utf-8")
    lot_id = _lot_attendu(cle_idem)

    async with client_pour(app) as client:
        sans_signature = await client.post(
            "/webhooks/evenements", headers={"Idempotency-Key": cle_idem}, content=corps
        )
        fausse_signature = await client.post(
            "/webhooks/evenements",
            headers={"Idempotency-Key": cle_idem, "X-Webhook-Signature": "sha256=" + "0" * 64},
            content=corps,
        )
        autre_secret = await client.post(
            "/webhooks/evenements",
            headers={
                "Idempotency-Key": cle_idem,
                "X-Webhook-Signature": signer("un-autre-secret-de-test", corps),
            },
            content=corps,
        )

    assert sans_signature.status_code == 401
    assert fausse_signature.status_code == 401
    assert autre_secret.status_code == 401
    assert await _compter(
        "SELECT count(*) FROM webhook_event WHERE idempotency_key = %s", (cle_idem,)
    ) == 0
    assert await _compter("SELECT count(*) FROM lot WHERE lot_id = %s", (lot_id,)) == 0


async def test_I01_corps_invalide_ou_cle_absente_refuses() -> None:
    app = app_de_test()
    cle_idem = f"wh-{uuid4().hex[:16]}"
    corps_invalide = b"ceci n'est pas du JSON"
    entetes_invalide = {
        "Idempotency-Key": cle_idem,
        "X-Webhook-Signature": signer(SECRET, corps_invalide),
    }
    corps = json.dumps(_charge("P-WH-SANS-CLE")).encode("utf-8")
    async with client_pour(app) as client:
        sans_cle = await client.post(
            "/webhooks/evenements",
            headers={"X-Webhook-Signature": signer(SECRET, corps)},
            content=corps,
        )
        json_casse = await client.post(
            "/webhooks/evenements", headers=entetes_invalide, content=corps_invalide
        )
    assert sans_cle.status_code == 400
    assert json_casse.status_code == 422


async def test_I02_rejeu_meme_cle_traite_une_seule_fois() -> None:
    app = app_de_test()
    cle_idem = f"wh-{uuid4().hex[:16]}"
    corps = json.dumps(_charge(f"P-WH-{cle_idem[-6:]}")).encode("utf-8")
    entetes = {
        "Idempotency-Key": cle_idem,
        "X-Webhook-Signature": signer(SECRET, corps),
    }

    async with client_pour(app) as client:
        premier = await client.post("/webhooks/evenements", headers=entetes, content=corps)
        second = await client.post("/webhooks/evenements", headers=entetes, content=corps)

    assert premier.status_code == 200
    c1 = premier.json()
    assert c1["recu"] is True and c1["rejoue"] is False
    assert c1["statut"] == "en_attente_validation"
    assert c1["lot_id"] == _lot_attendu(cle_idem)

    assert second.status_code == 200
    c2 = second.json()
    assert c2["rejoue"] is True
    assert c2["lot_id"] == c1["lot_id"]

    lot_id = c1["lot_id"]
    assert await _compter("SELECT count(*) FROM lot WHERE lot_id = %s", (lot_id,)) == 1
    assert await _compter("SELECT count(*) FROM proposition WHERE lot_id = %s", (lot_id,)) == 1
    assert await _compter(
        "SELECT count(*) FROM webhook_event WHERE idempotency_key = %s", (cle_idem,)
    ) == 1
    assert await _compter(
        "SELECT count(*) FROM audit_log WHERE objet = %s AND action = 'webhook'", (lot_id,)
    ) == 1
