"""G-09 / A-08 / auth : hachage des IDs, masquage PII, cles fail-closed (unitaire)."""

from __future__ import annotations

from api.journal import (
    hacher_id,
    hacher_identifiants,
    masquer_pii,
    masquer_pii_texte,
)
from api.middleware.auth import authentifier


def test_hacher_id_est_stable_et_court() -> None:
    premier = hacher_id("USR-DEMO-COMPTA")
    second = hacher_id("USR-DEMO-COMPTA")
    assert premier == second
    assert premier.startswith("h:")
    assert len(premier) == 14
    assert hacher_id("USR-DEMO-COMPTA") != hacher_id("USR-DEMO-CHEF")
    assert hacher_id(None) == ""


def test_hacher_identifiants_cache_les_ids_et_garde_le_reste() -> None:
    evenement = {
        "event": "lot_demarre",
        "user_id": "USR-DEMO-COMPTA",
        "client_id": "CLI-DEMO-1",
        "lot_id": "LOT-ABC123DEF456",
        "nb_fichiers": 2,
        "correlation_id": "0123456789abcdef",
    }
    resultat = hacher_identifiants(None, "info", dict(evenement))
    assert resultat["user_id"] == hacher_id("USR-DEMO-COMPTA")
    assert resultat["client_id"] == hacher_id("CLI-DEMO-1")
    assert resultat["lot_id"] == hacher_id("LOT-ABC123DEF456")
    assert resultat["nb_fichiers"] == 2
    assert resultat["correlation_id"] == "0123456789abcdef"


def test_masquer_pii_remplace_email_iban_telephone() -> None:
    texte = "contact jean.dupont@exemple.fr IBAN FR76 3000 6000 0112 3456 7890 189 tel 06 12 34 56 78"
    masque = masquer_pii_texte(texte)
    assert "@" not in masque
    assert "FR76" not in masque
    assert "06 12" not in masque
    assert "[MASQUE]" in masque


def test_masquer_pii_parcourt_les_dictionnaires() -> None:
    evenement = {"event": "test", "detail": {"contact": "a@b.fr", "liste": ["iban BE68539007547034"]}}
    resultat = masquer_pii(None, "info", evenement)
    assert "@" not in str(resultat)
    assert "BE68" not in str(resultat)


def test_auth_sans_cle_ou_mauvaise_cle_refusee() -> None:
    assert authentifier(None) is None
    assert authentifier("") is None
    assert authentifier("cle-inconnue") is None


def test_auth_roles_separes(monkeypatch) -> None:
    monkeypatch.setenv("APP_ENV", "dev")
    monkeypatch.setenv("USER_KEY", "cle-user-de-test-0123456789")
    monkeypatch.setenv("REVIEWER_KEY", "cle-reviewer-de-test-0123456789")
    utilisateur = authentifier("cle-user-de-test-0123456789")
    relecteur = authentifier("cle-reviewer-de-test-0123456789")
    assert utilisateur is not None and utilisateur.role == "comptable"
    assert utilisateur.peut_approuver is False
    assert relecteur is not None and relecteur.role == "chef_mission"
    assert relecteur.peut_approuver is True


def test_auth_fail_closed_en_prod_si_cle_vide_ou_trop_courte(monkeypatch) -> None:
    monkeypatch.setenv("APP_ENV", "prod")
    monkeypatch.setenv("USER_KEY", "")
    monkeypatch.setenv("REVIEWER_KEY", "court")
    assert authentifier("") is None
    assert authentifier("court") is None
    monkeypatch.setenv("REVIEWER_KEY", "x" * 32)
    assert authentifier("x" * 32) is not None
