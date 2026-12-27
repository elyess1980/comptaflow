"""Preuve B-07 : les seuils viennent du fichier rules.yaml."""

from __future__ import annotations

from pathlib import Path

import yaml

RULES = Path(__file__).resolve().parents[2] / "governance" / "policies" / "rules.yaml"

SEUILS_ATTENDUS = {
    "confidence_auto",
    "confidence_piece",
    "tva_ecart_centimes",
    "doublon_fenetre_jours",
    "doublon_ecart_centimes",
    "max_etapes_boucle",
    "tokens_max_par_piece",
    "timeout_secondes",
    "max_historique_extraits",
}


def load_rules() -> dict:
    return yaml.safe_load(RULES.read_text(encoding="utf-8"))


def test_rules_file_exists() -> None:
    assert RULES.exists()


def test_all_thresholds_present() -> None:
    seuils = load_rules()["seuils"]
    assert SEUILS_ATTENDUS <= set(seuils)


def test_loop_limit_is_bounded() -> None:
    seuils = load_rules()["seuils"]
    assert 1 <= seuils["max_etapes_boucle"] <= 10


def test_tool_allowlist_present() -> None:
    outils = load_rules()["outils_autorises"]
    assert "parse_piece" in outils
    assert len(outils) == len(set(outils))
