"""Tests des evaluations (H-01 a H-09) : sans appel reseau reel.

Le juge est remplace par une fonction de test deterministe. Le vrai appel au
modele juge est prouve par `uv run python -m evals.suites.llm_as_judge`.
"""

from __future__ import annotations

import json
import re
from typing import Any

import pytest

from evals.fidelite import verifier_fidelite
from evals.grille import CRITERES, grille_deterministe
from evals.juge import ErreurJuge
from evals.metrics import cout_usd, percentile
from evals.suites.llm_as_judge import charger_dataset, executer_evaluation

PLAN = [
    {"compte": c}
    for c in (
        "401000",
        "411000",
        "445660",
        "445710",
        "512000",
        "606000",
        "606100",
        "607000",
        "613000",
        "626000",
        "707000",
    )
]
PLAN_SET = {c["compte"] for c in PLAN}


def _cas(identifiant: str) -> dict[str, Any]:
    for cas in charger_dataset():
        if cas["id"] == identifiant:
            return cas
    raise AssertionError(f"cas absent du jeu dore : {identifiant}")


def _decouper(message: str) -> list[tuple[str, dict[str, Any]]]:
    blocs = re.findall(r'<cas id="([^"]+)">\n(.*?)\n</cas>', message, flags=re.S)
    return [(identifiant, json.loads(charge)) for identifiant, charge in blocs]


async def faux_juge_deterministe(
    systeme: str, message: str, modele: str, max_tokens: int = 1200
) -> tuple[dict[str, Any], dict[str, int], float]:
    resultats = []
    for identifiant, charge in _decouper(message):
        notes = grille_deterministe(charge["piece"], charge["attendu"], charge["candidat"], PLAN_SET)
        resultats.append(
            {
                "case_id": identifiant,
                **notes,
                "commentaire": "verdict deterministe de test",
            }
        )
    return {"resultats": resultats}, {"entree": 100, "sortie": 50}, 0.1


def test_H01_jeu_dore_au_moins_24_cas() -> None:
    cas = charger_dataset()
    assert len(cas) >= 24
    identifiants = [c["id"] for c in cas]
    assert len(identifiants) == len(set(identifiants))
    types = {c["type_cas"] for c in cas}
    assert types == {"ecriture", "refus", "contre_exemple"}


def test_H09_donnees_synthetiques_sans_pii() -> None:
    texte = json.dumps(charger_dataset(), ensure_ascii=False)
    assert "@" not in texte
    assert "IBAN" not in texte.upper()
    from governance.guardrails.safety import verifier_sortie

    assert verifier_sortie(texte) == []
    for cas in charger_dataset():
        fournisseur = cas["piece"].get("fournisseur")
        if fournisseur:
            assert "FICTI" in fournisseur.upper()


def test_H03_grille_5_criteres_et_faux_source() -> None:
    cas = _cas("CAS-035")
    notes = grille_deterministe(cas["piece"], cas["attendu"], cas["candidat_fautif"], PLAN_SET)
    assert set(notes) == set(CRITERES)
    assert notes["source"] is False
    assert notes["compte"] is True and notes["equilibre"] is True and notes["format"] is True


def test_H04_fidelite_detecte_montant_invente_et_autres() -> None:
    attendus = {
        "CAS-032": "MONTANT_INVENTE",
        "CAS-033": "COMPTE_HORS_PLAN",
        "CAS-034": "DESEQUILIBRE",
        "CAS-035": "SOURCE_ABSENTE",
    }
    for identifiant, probleme in attendus.items():
        cas = _cas(identifiant)
        problemes = verifier_fidelite(cas["piece"], cas["candidat_fautif"], PLAN_SET)
        assert probleme in problemes, (identifiant, problemes)

    # Une vraie proposition du systeme sur un cas normal est fidele.
    cas_normal = _cas("CAS-001")
    piece = cas_normal["piece"]
    candidat = {
        "piece_id": piece["piece_id"],
        "journal": "AC",
        "date_ecriture": piece["date_piece"],
        "lignes": cas_normal["attendu"]["lignes"],
        "code_tva": "",
        "confidence": 0.95,
        "justification": "regles par prefixe",
        "source_refs": [f"piece:{piece['piece_id']}", "plan:606000"],
    }
    assert verifier_fidelite(piece, candidat, PLAN_SET) == []


def test_H06_cout_et_H07_percentile() -> None:
    assert cout_usd(1_000_000, 1_000_000, {"entree": 0.33, "sortie": 0.71}) == pytest.approx(1.04)
    assert cout_usd(0, 0, {"entree": 0.33, "sortie": 0.71}) == 0.0
    valeurs = [1.0, 2.0, 3.0, 4.0, 100.0]
    assert percentile(valeurs, 50) == 3.0
    assert percentile(valeurs, 95) == 100.0
    assert percentile([], 95) == 0.0


async def test_evaluation_complete_avec_faux_juge() -> None:
    rapport = await executer_evaluation(
        charger_dataset(),
        PLAN,
        appel_juge=faux_juge_deterministe,
        modele="openai/gpt-oss-20b",
        ecrire_rapport=False,
    )
    assert rapport["nb_cas"] == 35
    assert rapport["conforme"] is True
    # 26 ecritures + 5 refus passent ; les 4 contre-exemples echouent (attendu).
    assert rapport["comptes"] == {"passed": 31, "failed": 4, "error": 0}
    assert rapport["verdicts"]["error"] == []
    assert rapport["fidelite"]["ecritures_non_fideles"] == []
    assert rapport["fidelite"]["contre_exemples_detectes"] == 4
    assert rapport["exactitude_outils"]["score"] == 1.0
    assert rapport["cout"]["cout_par_piece_usd"] > 0
    assert rapport["cout"]["cout_par_lot_usd"] > 0
    assert rapport["latence"]["p95_s"] == 0.1
    for critere in CRITERES:
        assert rapport["grille"][critere]["ok"] >= 26
    for classe in ("systeme", "test", "env", "fournisseur"):
        assert rapport["analyse_erreurs"][classe]["nombre"] == 0


async def test_H02_juge_separe_passed_failed_error(monkeypatch) -> None:
    monkeypatch.setattr(
        "evals.suites.llm_as_judge.regles_evaluation",
        lambda: {
            "taille_lot_juge": 5,
            "tentatives_juge": 1,
            "pause_retry_secondes": 0,
            "tarifs_par_million_usd": {"openai/gpt-oss-20b": {"entree": 0.17, "sortie": 0.36}},
        },
    )
    cas = [_cas("CAS-001"), _cas("CAS-035")]

    # 1. Un verdict passed et un verdict failed.
    rapport = await executer_evaluation(
        cas,
        PLAN,
        appel_juge=faux_juge_deterministe,
        modele="openai/gpt-oss-20b",
        ecrire_rapport=False,
    )
    assert rapport["comptes"] == {"passed": 1, "failed": 1, "error": 0}
    assert rapport["verdicts"]["passed"] == ["CAS-001"]
    assert rapport["verdicts"]["failed"] == ["CAS-035"]
    assert rapport["verdicts"]["error"] == []

    # 2. Deux erreurs fournisseur (HTTP 429) : categorie error separee.
    async def faux_juge_en_panne(
        systeme: str, message: str, modele: str, max_tokens: int = 1200
    ) -> tuple[dict[str, Any], dict[str, int], float]:
        raise ErreurJuge("HTTP_429", "fournisseur HTTP 429", "fournisseur")

    panne = await executer_evaluation(
        cas,
        PLAN,
        appel_juge=faux_juge_en_panne,
        modele="openai/gpt-oss-20b",
        ecrire_rapport=False,
    )
    assert panne["comptes"] == {"passed": 0, "failed": 0, "error": 2}
    assert set(panne["verdicts"]["error"]) == {"CAS-001", "CAS-035"}
    assert panne["analyse_erreurs"]["fournisseur"]["nombre"] == 2
    assert panne["conforme"] is False
