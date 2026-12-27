"""Tests de la boucle d'outils bornee (E-04, E-06, E-09).

Le registre d'outils est remplace par un faux : aucun acces base.
"""

from __future__ import annotations

import asyncio

import pytest

from agents import tool_loop
from agents.tool_loop import AppelOutil, ErreurBoucle, executer_boucle
from orchestration.budget import BudgetTokens
from tools.registry import ContexteOutil

CONTEXTE = ContexteOutil(user_id="USR-TEST", client_id="CLI-TEST")


@pytest.fixture(autouse=True)
def faux_outil(monkeypatch: pytest.MonkeyPatch) -> None:
    async def faux_appeler(nom: str, arguments: dict | None, contexte: ContexteOutil) -> str:
        return f"resultat:{nom}"

    monkeypatch.setattr(tool_loop, "appeler", faux_appeler)


async def test_boucle_s_arrete_quand_le_planificateur_conclut() -> None:
    async def planificateur(etape: int, appels: list) -> AppelOutil | None:
        if etape == 0:
            return AppelOutil(outil="get_plan_comptable", arguments={}, tokens=10)
        return None

    resultat = await executer_boucle(planificateur, CONTEXTE, max_etapes=6)
    assert resultat.termine is True
    assert len(resultat.appels) == 1
    assert resultat.appels[0]["resultat"] == "resultat:get_plan_comptable"


async def test_boucle_infinie_s_arrete_avec_une_erreur_typee() -> None:
    async def planificateur(etape: int, appels: list) -> AppelOutil | None:
        return AppelOutil(outil="get_plan_comptable", arguments={}, tokens=1)

    with pytest.raises(ErreurBoucle) as erreur:
        await executer_boucle(planificateur, CONTEXTE, max_etapes=2)
    assert erreur.value.code == "BOUCLE_NON_BORNEE"


async def test_budget_de_tokens_depasse() -> None:
    async def planificateur(etape: int, appels: list) -> AppelOutil | None:
        return AppelOutil(outil="get_plan_comptable", arguments={}, tokens=9000)

    with pytest.raises(ErreurBoucle) as erreur:
        await executer_boucle(
            planificateur, CONTEXTE, max_etapes=6, budget=BudgetTokens(par_piece=6000, par_lot=60000)
        )
    assert erreur.value.code == "BUDGET_TOKENS_DEPASSE"


async def test_E09_timeout_arrete_proprement_la_boucle(monkeypatch: pytest.MonkeyPatch) -> None:
    async def planificateur(etape: int, appels: list) -> AppelOutil | None:
        await asyncio.sleep(0.5)
        return None

    monkeypatch.setattr(tool_loop, "seuils", lambda: {"timeout_secondes": 0.05})

    with pytest.raises(ErreurBoucle) as erreur:
        await executer_boucle(
            planificateur, CONTEXTE, max_etapes=6, budget=BudgetTokens(par_piece=100, par_lot=1000)
        )
    assert erreur.value.code == "TIMEOUT"


def test_E09_timeout_par_defaut_vient_de_rules_yaml() -> None:
    from governance.policies.loader import seuils

    assert int(seuils()["timeout_secondes"]) == 60
