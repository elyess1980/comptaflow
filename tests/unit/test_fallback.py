"""Tests E-05, M-03 et M-04 : bascule sur le modele de secours, reessais bornes
avec backoff + jitter, et lecture du message sur HTTP 429.

Sur un 429, le message du fournisseur est lu avant d'agir (master prompt V11.4,
sections 9 et 21) : limite par minute -> pause puis nouvel essai ; quota
journalier -> arret immediat QUOTA_JOURNALIER ; facturation -> arret immediat
FACTURATION.

Aucun appel reseau : httpx.AsyncClient est remplace par un faux client.
Les deux modeles viennent de .env via get_setting, lui aussi remplace.
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from orchestration import llm

REPONSE_PRINCIPAL = {
    "model": "modele-principal",
    "choices": [{"message": {"content": json.dumps({"ok": True})}}],
    "usage": {"prompt_tokens": 10, "completion_tokens": 2},
}
REPONSE_SECOURS = {
    "model": "modele-secours",
    "choices": [{"message": {"content": json.dumps({"ok": True})}}],
    "usage": {"prompt_tokens": 11, "completion_tokens": 3},
}


class _Reponse:
    def __init__(
        self, statut: int, charge: dict | None = None, entetes: dict | None = None
    ) -> None:
        self.status_code = statut
        self._charge = charge or {}
        self.headers = entetes or {}

    def json(self) -> dict:
        return self._charge


@pytest.fixture()
def faux_http(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """Remplace le client HTTP, les reglages et la pause.

    appeles = modeles appeles, reponses = file, pauses = durees demandees a asyncio.sleep.
    """
    etat: dict[str, Any] = {"appeles": [], "reponses": [], "pauses": []}

    class _Client:
        def __init__(self, *args: object, **kwargs: object) -> None:
            pass

        async def __aenter__(self) -> "_Client":
            return self

        async def __aexit__(self, *args: object, **kwargs: object) -> bool:
            return False

        async def post(
            self, url: str, headers: dict | None = None, json: dict | None = None
        ) -> _Reponse:
            etat["appeles"].append((json or {}).get("model", ""))
            return etat["reponses"].pop(0)

    async def _dormir(secondes: float) -> None:
        etat["pauses"].append(secondes)

    reglages = {
        "LLM_PROVIDER": "groq",
        "GROQ_API_KEY": "cle-de-test",
        "GROQ_PRIMARY_MODEL": "modele-principal",
        "GROQ_FALLBACK_MODEL": "modele-secours",
    }
    valeurs = {
        "tokens_max_par_piece": 6000,
        "timeout_secondes": 5,
        "tentatives_modele": 2,
        "pause_backoff_secondes": 1.0,
    }
    monkeypatch.setattr(llm, "get_setting", lambda nom, defaut=None: reglages.get(nom, defaut))
    monkeypatch.setattr(llm, "seuils", lambda: valeurs)
    monkeypatch.setattr(llm.asyncio, "sleep", _dormir)
    monkeypatch.setattr(llm.httpx, "AsyncClient", _Client)
    return etat


@pytest.mark.parametrize("statut", [429, 500, 503])
async def test_E05_bascule_sur_le_modele_de_secours(
    faux_http: dict[str, Any], statut: int
) -> None:
    faux_http["reponses"].append(_Reponse(statut))
    faux_http["reponses"].append(_Reponse(statut))
    faux_http["reponses"].append(_Reponse(200, REPONSE_SECOURS))

    reponse = await llm.demander_json("systeme", "utilisateur")

    assert faux_http["appeles"] == ["modele-principal", "modele-principal", "modele-secours"]
    assert faux_http["pauses"] == [pytest.approx(1.0, abs=0.5)]
    assert reponse.secours is True
    assert reponse.modele == "modele-secours"
    assert reponse.contenu == {"ok": True}


async def test_M04_reessai_meme_modele_avant_bascule(faux_http: dict[str, Any]) -> None:
    faux_http["reponses"].append(_Reponse(503))
    faux_http["reponses"].append(_Reponse(200, REPONSE_PRINCIPAL))

    reponse = await llm.demander_json("systeme", "utilisateur")

    assert faux_http["appeles"] == ["modele-principal", "modele-principal"]
    assert faux_http["pauses"] == [pytest.approx(1.0, abs=0.5)]
    assert reponse.secours is False
    assert reponse.modele == "modele-principal"


async def test_M03_429_limite_par_minute_puis_succes(faux_http: dict[str, Any]) -> None:
    corps = {
        "error": {
            "message": (
                "Rate limit reached for model on tokens per minute (TPM): Limit 8000. "
                "Please try again in 0.5s."
            )
        }
    }
    faux_http["reponses"].append(_Reponse(429, corps, {"retry-after": "2"}))
    faux_http["reponses"].append(_Reponse(200, REPONSE_PRINCIPAL))

    reponse = await llm.demander_json("systeme", "utilisateur")

    assert faux_http["appeles"] == ["modele-principal", "modele-principal"]
    assert len(faux_http["pauses"]) == 1
    assert faux_http["pauses"][0] >= 2.0
    assert reponse.secours is False


async def test_M03_429_quota_journalier_arrete_tout(faux_http: dict[str, Any]) -> None:
    corps = {
        "error": {
            "message": (
                "Rate limit reached on tokens per day (TPD): Limit 100000. "
                "Please try again in 20h."
            )
        }
    }
    faux_http["reponses"].append(_Reponse(429, corps))

    with pytest.raises(llm.ErreurLLM) as exc:
        await llm.demander_json("systeme", "utilisateur")

    assert exc.value.code == "QUOTA_JOURNALIER"
    assert faux_http["appeles"] == ["modele-principal"]
    assert faux_http["pauses"] == []


async def test_M03_429_facturation_arrete_tout(faux_http: dict[str, Any]) -> None:
    corps = {
        "error": {
            "message": (
                "Your credit balance is too low to access the API. "
                "Please check your billing."
            )
        }
    }
    faux_http["reponses"].append(_Reponse(429, corps))

    with pytest.raises(llm.ErreurLLM) as exc:
        await llm.demander_json("systeme", "utilisateur")

    assert exc.value.code == "FACTURATION"
    assert faux_http["appeles"] == ["modele-principal"]
    assert faux_http["pauses"] == []


def test_M03_classement_des_messages_429() -> None:
    assert llm.classer_429("Rate limit reached on requests per minute (RPM)") == "limite_minute"
    assert llm.classer_429("Rate limit reached on tokens per day (TPD)") == "quota_journalier"
    assert llm.classer_429("Please check your billing and payment method") == "facturation"
    assert llm.classer_429("message inconnu") == "inconnu"
