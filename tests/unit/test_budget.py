"""Tests E-06 : budget de tokens par piece et par lot.

Les plafonds viennent de rules.yaml (tokens_max_par_piece, tokens_max_par_lot).
Un depassement leve une erreur typee : pas de facture surprise.
"""

from __future__ import annotations

import pytest

from agents import tool_loop
from agents.tool_loop import AppelOutil, ErreurBoucle, executer_boucle
from orchestration.budget import BudgetTokens, ErreurBudget
from tools.registry import ContexteOutil

CONTEXTE = ContexteOutil(user_id="USR-TEST", client_id="CLI-TEST")


def test_E06_budget_par_piece_depasse() -> None:
    budget = BudgetTokens(par_piece=100, par_lot=1000)
    budget.ajouter(60)
    with pytest.raises(ErreurBudget) as erreur:
        budget.ajouter(50)
    assert erreur.value.code == "BUDGET_TOKENS_DEPASSE"


def test_E06_budget_par_lot_depasse_entre_deux_pieces() -> None:
    budget = BudgetTokens(par_piece=100, par_lot=150)
    budget.ajouter(80)
    budget.nouvelle_piece()
    with pytest.raises(ErreurBudget) as erreur:
        budget.ajouter(80)
    assert erreur.value.code == "BUDGET_LOT_DEPASSE"
    assert budget.piece == 80
    assert budget.lot == 160


def test_E06_plafonds_lus_dans_rules_yaml() -> None:
    from governance.policies.loader import seuils

    budget = BudgetTokens()
    assert budget.par_piece == int(seuils()["tokens_max_par_piece"])
    assert budget.par_lot == int(seuils()["tokens_max_par_lot"])
    assert budget.par_lot >= budget.par_piece


async def test_E06_boucle_arretee_sur_budget_du_lot(monkeypatch: pytest.MonkeyPatch) -> None:
    async def faux_appeler(nom: str, arguments: dict | None, contexte: ContexteOutil) -> str:
        return "ok"

    monkeypatch.setattr(tool_loop, "appeler", faux_appeler)
    budget = BudgetTokens(par_piece=100, par_lot=150)

    async def planificateur(etape: int, appels: list) -> AppelOutil | None:
        if etape == 0:
            return AppelOutil(outil="get_plan_comptable", arguments={}, tokens=80)
        return None

    # Premiere piece : 80 tokens, sous les deux plafonds.
    premier = await executer_boucle(planificateur, CONTEXTE, max_etapes=6, budget=budget)
    assert premier.termine is True
    assert budget.lot == 80

    # Deuxieme piece : 80 tokens de plus -> 160 > 150 pour le lot.
    budget.nouvelle_piece()
    with pytest.raises(ErreurBoucle) as erreur:
        await executer_boucle(planificateur, CONTEXTE, max_etapes=6, budget=budget)
    assert erreur.value.code == "BUDGET_LOT_DEPASSE"
