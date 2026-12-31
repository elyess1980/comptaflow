from __future__ import annotations

import asyncio

import httpx
import pytest

from api.main import creer_app


def test_application_expose_les_routes_metier() -> None:
    paths = creer_app().openapi()["paths"]

    assert {
        "/pieces/upload",
        "/lots/{lot_id}",
        "/lots/{lot_id}/approve",
        "/lots/{lot_id}/propositions/{piece_id}",
        "/lots/{lot_id}/export",
        "/webhooks/evenements",
    } <= paths.keys()


def _preflight(app, origin: str) -> httpx.Response:
    async def request() -> httpx.Response:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            return await client.options(
                "/pieces/upload",
                headers={
                    "Origin": origin,
                    "Access-Control-Request-Method": "POST",
                    "Access-Control-Request-Headers": "x-api-key",
                },
            )

    return asyncio.run(request())


def test_cors_autorise_uniquement_les_origines_configurees(monkeypatch) -> None:
    monkeypatch.setenv("CORS_ORIGINS", "https://app.example.com, http://localhost:5173")
    app = creer_app()

    autorisee = _preflight(app, "https://app.example.com")
    refusee = _preflight(app, "https://untrusted.example")

    assert autorisee.headers["access-control-allow-origin"] == "https://app.example.com"
    assert "access-control-allow-origin" not in refusee.headers


def test_cors_refuse_la_configuration_wildcard(monkeypatch) -> None:
    monkeypatch.setenv("CORS_ORIGINS", "*")

    with pytest.raises(ValueError, match="origines explicites"):
        creer_app()
