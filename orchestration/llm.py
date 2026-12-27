"""Appel au modele : JSON strict, temperature 0, reessais bornes et bascule sur le modele de secours.

Trois choix, tous dans le code et pas dans un prompt :
1. La cle ne sort jamais d'ici et n'est jamais journalisee.
2. Une erreur HTTP est lue avant de decider (master prompt V11.4, sections 9 et 21) :
   - 429 limite par minute (RPM/TPM) : pause avec backoff + jitter, reessai borne ;
   - 429 quota journalier (TPD) : arret immediat, ErreurLLM QUOTA_JOURNALIER ;
   - 429 facturation ou credit : arret immediat, ErreurLLM FACTURATION ;
   - 5xx ou delai depasse : reessai borne avec backoff + jitter, puis modele de secours.
3. La reponse doit etre un objet JSON, sinon ErreurLLM.

Chaque appel reussi journalise `prompt_version` et `model_version` : on sait
toujours quelle version de prompt a parle a quel modele (E-07).
"""

from __future__ import annotations

import asyncio
import json
import random
import re
from dataclasses import dataclass

import httpx
import structlog

from governance.policies.loader import seuils
from orchestration.envfile import get_setting

ENDPOINTS = {"groq": "https://api.groq.com/openai/v1/chat/completions"}
CODES_SECOURS = {500, 502, 503, 504}
MOTS_FACTURATION = (
    "billing",
    "payment",
    "facturation",
    "paiement",
    "insufficient",
    "credit balance",
    "upgrade your plan",
    "solde",
)
MOTS_QUOTA_JOUR = ("per day", "tpd", "daily", "par jour", "journalier")
MOTS_MINUTE = ("per minute", "rpm", "tpm", "minute", "par minute", "try again in")

journal = structlog.get_logger("comptaflow.modele")


class ErreurLLM(Exception):
    """Le modele n'a pas repondu correctement : l'appelant decide du repli."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message


@dataclass(frozen=True)
class Reponse:
    """Reponse JSON valide, avec le modele qui a repondu."""

    contenu: dict
    modele: str
    secours: bool = False


def fournisseur() -> str:
    return (get_setting("LLM_PROVIDER") or "groq").strip().lower()


def modeles() -> tuple[str, str]:
    """(modele principal, modele de secours), lus dans .env."""
    provider = fournisseur()
    if provider != "groq":
        raise ErreurLLM("FOURNISSEUR_INCONNU", f"fournisseur non branche : {provider}")
    principal = (get_setting("GROQ_PRIMARY_MODEL") or "").strip()
    secours = (get_setting("GROQ_FALLBACK_MODEL") or "").strip()
    if not principal:
        raise ErreurLLM("MODELE_ABSENT", "GROQ_PRIMARY_MODEL est vide dans .env")
    return principal, secours


def _cle() -> str:
    cle = (get_setting("GROQ_API_KEY") or "").strip()
    if not cle:
        raise ErreurLLM("CLE_ABSENTE", "GROQ_API_KEY est vide dans .env")
    return cle


def extraire_json(texte: str) -> dict:
    """Lit un objet JSON, meme entoure de balises Markdown."""
    propre = re.sub(r"```[a-zA-Z]*\n?", "", texte).strip()
    try:
        charge = json.loads(propre)
    except json.JSONDecodeError:
        debut, fin = propre.find("{"), propre.rfind("}")
        if debut == -1 or fin <= debut:
            raise ErreurLLM("JSON_INVALIDE", "aucun objet JSON dans la reponse") from None
        try:
            charge = json.loads(propre[debut : fin + 1])
        except json.JSONDecodeError as erreur:
            raise ErreurLLM("JSON_INVALIDE", "objet JSON illisible") from erreur
    if not isinstance(charge, dict):
        raise ErreurLLM("JSON_INVALIDE", "la reponse n'est pas un objet")
    return charge


def _message_erreur(reponse: object) -> str:
    """Lit le message d'erreur du fournisseur sans jamais lever d'exception."""
    try:
        charge = reponse.json()  # type: ignore[attr-defined]
    except Exception:  # noqa: BLE001 - corps illisible : message vide
        return ""
    if isinstance(charge, dict):
        erreur = charge.get("error")
        if isinstance(erreur, dict):
            return str(erreur.get("message") or "")
        return str(charge.get("message") or "")
    return ""


def classer_429(message: str) -> str:
    """Classe un HTTP 429 d'apres le message du fournisseur.

    Renvoie : facturation, quota_journalier, limite_minute ou inconnu.
    """
    texte = (message or "").lower()
    if any(mot in texte for mot in MOTS_FACTURATION):
        return "facturation"
    if any(mot in texte for mot in MOTS_QUOTA_JOUR):
        return "quota_journalier"
    if any(mot in texte for mot in MOTS_MINUTE):
        return "limite_minute"
    return "inconnu"


def _retry_after(reponse: object) -> float | None:
    entetes = getattr(reponse, "headers", None) or {}
    valeur = entetes.get("retry-after") if hasattr(entetes, "get") else None
    if not valeur:
        return None
    try:
        return max(0.0, float(valeur))
    except (TypeError, ValueError):
        return None


async def _pause(pause_base: float, tentative: int, retry_after: float | None) -> None:
    """Pause avant un nouvel essai : backoff exponentiel + jitter, plafonne a 65 s."""
    attente = pause_base * (2**tentative)
    if retry_after is not None:
        attente = max(attente, retry_after)
    attente = min(attente, 65.0) + random.uniform(0.0, 0.5)
    await asyncio.sleep(attente)


async def demander_json(
    systeme: str,
    utilisateur: str,
    max_tokens: int | None = None,
    prompt_version: str = "inconnu",
) -> Reponse:
    """Demande une reponse JSON au modele principal, puis au modele de secours."""
    provider = fournisseur()
    if provider not in ENDPOINTS:
        raise ErreurLLM("FOURNISSEUR_INCONNU", f"fournisseur non branche : {provider}")

    cle = _cle()
    principal, secours = modeles()
    reglages = seuils()
    budget = int(reglages.get("tokens_max_par_piece", 6000))
    limite_tokens = min(max_tokens or 800, budget)
    delai = float(reglages.get("timeout_secondes", 60))
    tentatives = max(1, int(reglages.get("tentatives_modele", 2)))
    pause_base = max(0.0, float(reglages.get("pause_backoff_secondes", 1.0)))

    charge = {
        "messages": [
            {"role": "system", "content": systeme},
            {"role": "user", "content": utilisateur},
        ],
        "temperature": 0,
        "max_tokens": limite_tokens,
        "response_format": {"type": "json_object"},
    }
    entetes = {"Authorization": f"Bearer {cle}"}

    derniere = "aucun modele essaye"
    for rang, modele in enumerate([m for m in (principal, secours) if m]):
        corps = dict(charge, model=modele)
        for tentative in range(tentatives):
            try:
                async with httpx.AsyncClient(timeout=delai) as client:
                    reponse = await client.post(
                        ENDPOINTS[provider], headers=entetes, json=corps
                    )
            except httpx.TimeoutException:
                derniere = f"{modele} : delai depasse"
                if tentative < tentatives - 1:
                    await _pause(pause_base, tentative, None)
                continue

            if reponse.status_code == 401:
                raise ErreurLLM("CLE_REFUSEE", f"{provider} a refuse la cle (401)")

            if reponse.status_code == 429:
                classe = classer_429(_message_erreur(reponse))
                if classe == "facturation":
                    raise ErreurLLM(
                        "FACTURATION",
                        f"{provider} : probleme de facturation ou de credit (429)",
                    )
                if classe == "quota_journalier":
                    raise ErreurLLM(
                        "QUOTA_JOURNALIER",
                        f"{provider} : quota journalier epuise (429), lot arrete",
                    )
                derniere = f"{modele} : HTTP 429 ({classe})"
                journal.warning(
                    "modele_limite", modele=modele, classe=classe, tentative=tentative + 1
                )
                if tentative < tentatives - 1:
                    await _pause(pause_base, tentative, _retry_after(reponse))
                continue

            if reponse.status_code in CODES_SECOURS:
                derniere = f"{modele} : HTTP {reponse.status_code}"
                journal.warning(
                    "modele_indisponible",
                    modele=modele,
                    statut=reponse.status_code,
                    tentative=tentative + 1,
                )
                if tentative < tentatives - 1:
                    await _pause(pause_base, tentative, None)
                continue

            if reponse.status_code != 200:
                raise ErreurLLM(
                    "ERREUR_FOURNISSEUR", f"{modele} a repondu HTTP {reponse.status_code}"
                )

            charge_reponse = reponse.json()
            choix = (charge_reponse.get("choices") or [{}])[0]
            texte = (choix.get("message") or {}).get("content") or ""
            modele_reel = str(charge_reponse.get("model") or modele)
            usage = charge_reponse.get("usage") or {}
            journal.info(
                "appel_modele",
                prompt_version=prompt_version,
                model_version=modele_reel,
                secours=rang > 0,
                tokens_entree=int(usage.get("prompt_tokens") or 0),
                tokens_sortie=int(usage.get("completion_tokens") or 0),
            )
            return Reponse(
                contenu=extraire_json(texte),
                modele=modele_reel,
                secours=rang > 0,
            )

    raise ErreurLLM("INDISPONIBLE", derniere)
