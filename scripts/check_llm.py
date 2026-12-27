"""Controle du fournisseur de modele (etape 1).

Lit la liste REELLE des modeles chez le fournisseur. Aucun nom de modele
n'est ecrit a la main dans le projet.

Lance : uv run python scripts/check_llm.py
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import httpx  # noqa: E402

from orchestration.aio import run_async  # noqa: E402
from orchestration.envfile import get_setting  # noqa: E402

TIMEOUT = 20.0

# Adresses lues sur la documentation publique du fournisseur.
ENDPOINTS = {
    "groq": "https://api.groq.com/openai/v1/models",
    "openai": "https://api.openai.com/v1/models",
    "anthropic": "https://api.anthropic.com/v1/models",
    "google": "https://generativelanguage.googleapis.com/v1beta/models",
}

KEY_NAMES = {
    "groq": "GROQ_API_KEY",
    "openai": "LLM_API_KEY",
    "anthropic": "LLM_API_KEY",
    "google": "LLM_API_KEY",
}

MODEL_NAMES = {
    "groq": ("GROQ_PRIMARY_MODEL", "GROQ_FALLBACK_MODEL", "GROQ_JUDGE_MODEL"),
    "openai": ("PRIMARY_MODEL", "FALLBACK_MODEL", "JUDGE_MODEL"),
    "anthropic": ("PRIMARY_MODEL", "FALLBACK_MODEL", "JUDGE_MODEL"),
    "google": ("PRIMARY_MODEL", "FALLBACK_MODEL", "JUDGE_MODEL"),
}


def headers_for(provider: str, key: str) -> dict[str, str]:
    if provider == "anthropic":
        return {"x-api-key": key, "anthropic-version": "2023-06-01"}
    if provider == "google":
        return {"x-goog-api-key": key}
    return {"Authorization": f"Bearer {key}"}


def model_ids(provider: str, payload: dict) -> list[str]:
    if provider == "google":
        names = [item.get("name", "") for item in payload.get("models", [])]
        return sorted(name.split("/")[-1] for name in names if name)
    return sorted(item.get("id", "") for item in payload.get("data", []) if item.get("id"))


async def fetch_models(provider: str, key: str) -> list[str]:
    async with httpx.AsyncClient(timeout=TIMEOUT) as client:
        response = await client.get(ENDPOINTS[provider], headers=headers_for(provider, key))
    if response.status_code == 401:
        raise SystemExit(f"Cle refusee par {provider} (401). Verifie {KEY_NAMES[provider]} dans .env.")
    if response.status_code != 200:
        raise SystemExit(f"{provider} a repondu {response.status_code}. Rien n'est verifie.")
    return model_ids(provider, response.json())


def main() -> int:
    provider = (get_setting("LLM_PROVIDER") or "groq").strip().lower()
    key_name = KEY_NAMES.get(provider, "LLM_API_KEY")
    key = (get_setting(key_name) or get_setting("LLM_API_KEY") or "").strip()

    if provider not in ENDPOINTS:
        print(f"LLM_PROVIDER inconnu : {provider}")
        print(f"Valeurs acceptees : {', '.join(sorted(ENDPOINTS))}.")
        print("RESULTAT : NOT verified (aucun appel reseau effectue).")
        return 2
    if not key:
        print(f"{key_name} est vide dans .env.")
        print("RESULTAT : NOT verified (aucun appel reseau effectue).")
        return 2

    print(f"Fournisseur : {provider}")
    ids = run_async(fetch_models(provider, key))
    print(f"Modeles disponibles : {len(ids)}")
    for model_id in ids[:40]:
        print(f"  - {model_id}")
    if len(ids) > 40:
        print(f"  ... et {len(ids) - 40} autres")

    missing = 0
    for setting_name in MODEL_NAMES[provider]:
        value = (get_setting(setting_name) or "").strip()
        if not value:
            continue
        ok = value in ids
        if not ok:
            missing += 1
        print(f"[{'OK' if ok else 'INTROUVABLE'}] {setting_name} = {value}")

    print()
    if missing:
        print("RESULTAT : liste lue, mais un modele declare n'existe pas. Corrige .env.")
        return 1
    print("RESULTAT : liste des modeles lue par l'API (verifie).")
    return 0


if __name__ == "__main__":
    raise SystemExit(run_async(asyncio.to_thread(main)))
