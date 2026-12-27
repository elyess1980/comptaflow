"""D-06 et D-07 : extraction CSV / TXT / PDF texte, et PDF scanne non devine."""

from __future__ import annotations

import sys
import types
from decimal import Decimal
from pathlib import Path

import pytest

from tools.definitions.parse_piece import extraire_piece


def _ecrire(tmp_path: Path, nom: str, contenu: str) -> Path:
    chemin = tmp_path / nom
    chemin.write_text(contenu, encoding="utf-8")
    return chemin


def test_csv_facture_lue_correctement(tmp_path: Path) -> None:
    chemin = _ecrire(
        tmp_path,
        "facture.csv",
        "fournisseur;date piece;montant ht;tva;total ttc;numero\n"
        "SARL Bois Demo;12/11/2025;1200,00;240,00;1440,00;F-2025-0912\n",
    )
    piece = extraire_piece(chemin, "P-CSV-1")

    assert piece.fournisseur == "SARL Bois Demo"
    assert piece.date_piece.isoformat() == "2025-11-12"
    assert piece.montant_ht == Decimal("1200.00")
    assert piece.montant_tva == Decimal("240.00")
    assert piece.montant_ttc == Decimal("1440.00")
    assert piece.numero_piece == "F-2025-0912"
    assert piece.confidence >= 0.85
    assert piece.non_lisible is False
    assert piece.champs_manquants == []


def test_txt_avec_etiquettes_francaises(tmp_path: Path) -> None:
    chemin = _ecrire(
        tmp_path,
        "note.txt",
        "Fournisseur: Transport Demo SA\nDate: 2025-12-02\nMontant HT: 800.00\n"
        "TVA: 160.00\nNumero: T-8871\n",
    )
    piece = extraire_piece(chemin, "P-TXT-1")

    assert piece.fournisseur == "Transport Demo SA"
    assert piece.montant_ht == Decimal("800.00")
    assert piece.montant_ttc == Decimal("960.00")  # calcule, pas invente


def test_pdf_scanne_marque_non_lisible(tmp_path: Path) -> None:
    chemin = tmp_path / "scan.pdf"
    chemin.write_bytes(b"%PDF-1.4 faux")

    class FauxPage:
        def extract_text(self) -> str:
            return ""

    class FauxPdf:
        pages = [FauxPage()]

        def __enter__(self) -> "FauxPdf":
            return self

        def __exit__(self, *args: object) -> None:
            return None

    sys.modules["pdfplumber"] = types.SimpleNamespace(open=lambda _: FauxPdf())
    try:
        piece = extraire_piece(chemin, "P-PDF-1")
    finally:
        sys.modules.pop("pdfplumber", None)

    assert piece.non_lisible is True
    assert piece.confidence == 0.0
    assert piece.montant_ht is None
    assert piece.montant_ttc is None


def test_champs_manquants_baissent_la_confiance(tmp_path: Path) -> None:
    chemin = _ecrire(tmp_path, "partiel.csv", "fournisseur\nFournisseur X\n")
    piece = extraire_piece(chemin, "P-PARTIEL")

    assert piece.fournisseur == "Fournisseur X"
    assert piece.montant_ttc is None
    assert "montant_ttc" in piece.champs_manquants
    assert piece.confidence < 0.6


def test_extension_refusee(tmp_path: Path) -> None:
    chemin = _ecrire(tmp_path, "virus.exe", "MZ")
    with pytest.raises(ValueError, match="extension"):
        extraire_piece(chemin, "P-EXE")


def test_outil_refuse_un_chemin_hors_dossier(tmp_path: Path) -> None:
    import asyncio

    from tools.registry import ContexteOutil, appeler

    ctx = ContexteOutil(user_id="USR-DEMO-COMPTA", client_id="CLI-DEMO-1")
    dehors = _ecrire(tmp_path, "hors.csv", "fournisseur\nX\n")
    with pytest.raises(ValueError, match="hors du dossier"):
        asyncio.run(appeler("parse_piece", {"chemin": str(dehors), "piece_id": "P1"}, ctx))
