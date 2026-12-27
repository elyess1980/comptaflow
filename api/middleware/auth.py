"""Authentification par cle API : deux roles separes, fail-closed.

- USER_KEY : comptable. Depose des pieces, lit les lots. Ne peut PAS approuver.
- REVIEWER_KEY : chef de mission. Approuve et exporte.

Une cle absente, vide, trop courte en prod ou inconnue est refusee (401).
Aucune cle n'est journalisee : seule une empreinte courte apparait dans les logs.
"""

from __future__ import annotations

import hmac
from dataclasses import dataclass

from fastapi import Depends, Header, HTTPException, Request

from api.journal import hacher_id
from orchestration.envfile import get_setting

LONGUEUR_MIN_CLE_PROD = 24

# Variable d'environnement -> (role en base, identifiant utilisateur par defaut)
ROLES_CLES: dict[str, tuple[str, str, str]] = {
    "USER_KEY": ("user", "comptable", "USR-DEMO-COMPTA"),
    "REVIEWER_KEY": ("reviewer", "chef_mission", "USR-DEMO-CHEF"),
}


@dataclass(frozen=True)
class Identite:
    """Identite de l'appelant, construite par le code a partir de la cle."""

    user_id: str
    role: str
    cle_role: str

    @property
    def peut_approuver(self) -> bool:
        return self.cle_role == "reviewer"


def _environnement() -> str:
    return (get_setting("APP_ENV") or "dev").strip().lower()


def _cle_configuree(variable: str) -> str:
    cle = (get_setting(variable) or "").strip()
    if not cle:
        return ""
    if _environnement() == "prod" and len(cle) < LONGUEUR_MIN_CLE_PROD:
        # Fail-closed en prod : une cle trop courte est traitee comme absente.
        return ""
    return cle


def roles_actifs() -> list[str]:
    """Roles dont la cle est configuree. Sert aux controles et aux tests."""
    return [variable for variable in ROLES_CLES if _cle_configuree(variable)]


def authentifier(cle: str | None) -> Identite | None:
    """Renvoie l'identite associee a la cle, ou None (401 cote appelant)."""
    if not cle or not isinstance(cle, str):
        return None
    fournie = cle.strip()
    for variable, (cle_role, role, defaut_user) in ROLES_CLES.items():
        attendue = _cle_configuree(variable)
        if not attendue:
            continue
        if hmac.compare_digest(fournie.encode("utf-8"), attendue.encode("utf-8")):
            var_user = "REVIEWER_ID" if cle_role == "reviewer" else "USER_ID"
            user_id = (get_setting(var_user) or defaut_user).strip()
            return Identite(user_id=user_id, role=role, cle_role=cle_role)
    return None


async def identite_courante(
    request: Request,
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
) -> Identite:
    """Dependance FastAPI : verifie la cle, puis le debit par cle."""
    identite = authentifier(x_api_key)
    if identite is None:
        raise HTTPException(
            status_code=401,
            detail="cle API absente ou invalide",
            headers={"WWW-Authenticate": "ApiKey"},
        )

    limiteur = request.app.state.limiteur
    if not limiteur.autoriser(hacher_id(x_api_key)):
        raise HTTPException(status_code=429, detail="limite de debit depassee")

    request.state.identite = identite
    return identite


async def relecteur_courant(identite: Identite = Depends(identite_courante)) -> Identite:
    """Dependance FastAPI : seuls les relecteurs approuvent et exportent."""
    if not identite.peut_approuver:
        raise HTTPException(
            status_code=403,
            detail="role insuffisant : cle relecteur requise pour cette action",
        )
    return identite
