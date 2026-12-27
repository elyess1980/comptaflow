"""Aides communes aux tests de l'API (pas un fichier de test)."""

from __future__ import annotations

from typing import Any

import httpx

from orchestration.envfile import get_setting

CSV_DEMO = (
    "fournisseur;date;montant_ht;montant_tva;montant_ttc;numero\n"
    "SARL Bois Demo;2026-11-20;100.00;20.00;120.00;F-2026-777\n"
).encode("utf-8")


def cle_user() -> str:
    return (get_setting("USER_KEY") or "").strip()


def cle_relecteur() -> str:
    return (get_setting("REVIEWER_KEY") or "").strip()


def config_pret() -> bool:
    """Vrai si la base et les deux cles sont configurees."""
    from tools.definitions.db import base_disponible

    return bool(base_disponible() and cle_user() and cle_relecteur())


def app_de_test(limite_debit: int | None = None, depot: Any | None = None) -> Any:
    from api.main import creer_app

    return creer_app(depot=depot, limite_debit=limite_debit)


def client_pour(app: Any) -> httpx.AsyncClient:
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    return httpx.AsyncClient(transport=transport, base_url="http://test")


async def uploader(
    client: httpx.AsyncClient,
    cle: str,
    client_id: str = "CLI-DEMO-1",
    idem: str | None = None,
    fichiers: list[tuple[str, bytes, str]] | None = None,
) -> httpx.Response:
    fichiers = fichiers or [("facture-demo.csv", CSV_DEMO, "text/csv")]
    entetes = {"X-API-Key": cle}
    if idem:
        entetes["Idempotency-Key"] = idem
    return await client.post(
        "/pieces/upload",
        headers=entetes,
        data={"client_id": client_id},
        files=[("fichiers", (nom, contenu, type_mime)) for nom, contenu, type_mime in fichiers],
    )
