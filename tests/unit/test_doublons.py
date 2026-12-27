"""D-09 : detection de doublons avec fenetre de dates et preuve."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from tools.definitions.find_doublons import Candidat, chercher_doublons

HISTORIQUE = [
    Candidat(
        ecriture_id=1,
        date_ecriture=date(2025, 11, 4),
        fournisseur="SARL Bois Demo",
        libelle="Achat planches chene",
        montant=Decimal("1440.00"),
        compte="401000",
    ),
    Candidat(
        ecriture_id=2,
        date_ecriture=date(2025, 9, 1),
        fournisseur="SARL Bois Demo",
        libelle="Vieille facture",
        montant=Decimal("1440.00"),
        compte="401000",
    ),
    Candidat(
        ecriture_id=3,
        date_ecriture=date(2025, 11, 5),
        fournisseur="Transport Demo SA",
        libelle="Fret",
        montant=Decimal("1440.00"),
        compte="613000",
    ),
]


def test_doublon_a_deux_jours_detecte_avec_preuve() -> None:
    trouves = chercher_doublons(
        "SARL Bois Demo", date(2025, 11, 6), Decimal("1440.00"), HISTORIQUE, fenetre_jours=3
    )
    assert [d.ecriture_id for d in trouves] == [1]
    assert trouves[0].ecart_jours == 2
    assert "fenetre 3 j" in trouves[0].preuve


def test_hors_fenetre_non_signale() -> None:
    trouves = chercher_doublons(
        "SARL Bois Demo", date(2025, 11, 6), Decimal("1440.00"), HISTORIQUE, fenetre_jours=1
    )
    assert trouves == []


def test_montant_different_non_signale() -> None:
    trouves = chercher_doublons(
        "SARL Bois Demo", date(2025, 11, 5), Decimal("1400.00"), HISTORIQUE, fenetre_jours=3
    )
    assert trouves == []


def test_fournisseur_different_non_signale() -> None:
    trouves = chercher_doublons(
        "Autre Demo", date(2025, 11, 5), Decimal("1440.00"), HISTORIQUE, fenetre_jours=3
    )
    assert trouves == []


def test_fenetre_de_trois_jours_par_defaut_vient_des_regles() -> None:
    from governance.policies.loader import seuils

    assert seuils()["doublon_fenetre_jours"] == 3
