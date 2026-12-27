"""Appel au modele juge (evaluation seulement, hors production).

Le modele vient de GROQ_JUDGE_MODEL dans .env. La cle n'est jamais journalisee.
Chaque erreur porte une classe (H-08) : systeme, test, env, fournisseur.
"""

from __future__ import annotations

import time

import httpx

from orchestration.envfile import get_setting
from orchestration.llm import ENDPOINTS, ErreurLLM, extraire_json


class ErreurJuge(Exception):
    """Le juge n'a pas rendu de verdict exploitable."""

    def __init__(
        self, code: str, message: str, classe: str = "test", retry_after: float | None = None
    ) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message
        self.classe = classe
        self.retry_after = retry_after


async def appeler_juge(
    systeme: str,
    utilisateur: str,
    modele: str,
    max_tokens: int = 1200,
) -> tuple[dict, dict[str, int], float]:
    """Envoie un lot de cas au juge. Renvoie (contenu JSON, tokens, duree en secondes)."""
    if not modele:
        raise ErreurJuge("MODELE_JUGE_ABSENT", "GROQ_JUDGE_MODEL est vide dans .env", "env")
    fournisseur = (get_setting("LLM_PROVIDER") or "groq").strip().lower()
    if fournisseur not in ENDPOINTS:
        raise ErreurJuge("FOURNISSEUR_INCONNU", f"fournisseur non branche : {fournisseur}", "env")
    cle = (get_setting("GROQ_API_KEY") or "").strip()
    if not cle:
        raise ErreurJuge("CLE_ABSENTE", "GROQ_API_KEY est vide dans .env", "env")

    charge: dict = {
        "model": modele,
        "messages": [
            {"role": "system", "content": systeme},
            {"role": "user", "content": utilisateur},
        ],
        "temperature": 0,
        "max_tokens": max_tokens,
        "response_format": {"type": "json_object"},
    }
    if "gpt-oss" in modele:
        charge["reasoning_effort"] = "low"
    debut = time.perf_counter()
    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            reponse = await client.post(
                ENDPOINTS[fournisseur],
                headers={"Authorization": f"Bearer {cle}"},
                json=charge,
            )
    except httpx.TimeoutException as erreur:
        raise ErreurJuge("DELAI", "le juge n'a pas repondu a temps", "fournisseur") from erreur
    except httpx.HTTPError as erreur:
        raise ErreurJuge("RESEAU", type(erreur).__name__, "fournisseur") from erreur
    duree = time.perf_counter() - debut

    if reponse.status_code == 401:
        raise ErreurJuge("CLE_REFUSEE", "cle refusee par le fournisseur (401)", "env")
    if reponse.status_code == 429 or reponse.status_code >= 500:
        code = "HTTP_429" if reponse.status_code == 429 else f"HTTP_{reponse.status_code}"
        retry_after: float | None = None
        entete = reponse.headers.get("retry-after")
        if entete:
            try:
                retry_after = max(0.0, float(entete))
            except ValueError:
                retry_after = None
        raise ErreurJuge(
            code, f"fournisseur HTTP {reponse.status_code}", "fournisseur", retry_after
        )
    if reponse.status_code != 200:
        raise ErreurJuge(
            "ERREUR_FOURNISSEUR", f"fournisseur HTTP {reponse.status_code}", "fournisseur"
        )

    charge_reponse = reponse.json()
    choix = (charge_reponse.get("choices") or [{}])[0]
    texte = (choix.get("message") or {}).get("content") or ""
    try:
        contenu = extraire_json(texte)
    except ErreurLLM as erreur:
        raise ErreurJuge("JSON_INVALIDE", erreur.message, "test") from erreur

    usage = charge_reponse.get("usage") or {}
    tokens = {
        "entree": int(usage.get("prompt_tokens") or 0),
        "sortie": int(usage.get("completion_tokens") or 0),
    }
    return contenu, tokens, duree
