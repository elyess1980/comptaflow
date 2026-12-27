"""Extraction d'une piece : PDF texte, CSV ou texte simple.

Un PDF scanne (aucun texte) n'est jamais devine : la piece sort avec
non_lisible=True, confidence=0 et aucun montant. Un humain prend le relais.
"""

from __future__ import annotations

import csv
import io
import re
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

from pydantic import Field

from orchestration.schemas import Montant, PieceExtraite, StrictModel, TypePiece
from tools.registry import ContexteOutil, OutilSpec, enregistrer

ROOT = Path(__file__).resolve().parents[2]
RACINE_PIECES = ROOT / "data" / "pieces"

SUFFIXES = {".pdf", ".csv", ".txt"}
TAILLE_MAX_OCTETS = 10 * 1024 * 1024

# Etiquettes lues dans un CSV ou un fichier texte (minuscules, sans accents).
SYNONYMES = {
    "fournisseur": "fournisseur",
    "supplier": "fournisseur",
    "date": "date_piece",
    "date piece": "date_piece",
    "date_piece": "date_piece",
    "montant ht": "montant_ht",
    "montant_ht": "montant_ht",
    "ht": "montant_ht",
    "tva": "montant_tva",
    "montant tva": "montant_tva",
    "montant_tva": "montant_tva",
    "total ttc": "montant_ttc",
    "montant ttc": "montant_ttc",
    "montant_ttc": "montant_ttc",
    "ttc": "montant_ttc",
    "numero": "numero_piece",
    "numero piece": "numero_piece",
    "numero_piece": "numero_piece",
    "facture": "numero_piece",
    "devise": "devise",
    "taux tva": "taux_tva",
    "taux_tva": "taux_tva",
}


def _texte_cle(valeur: str) -> str:
    sans_accent = (
        valeur.strip()
        .casefold()
        .replace("é", "e")
        .replace("è", "e")
        .replace("ê", "e")
        .replace("à", "a")
        .replace("°", "")
    )
    return re.sub(r"\s+", " ", sans_accent)


def _decimal(valeur: object) -> Decimal | None:
    if valeur is None:
        return None
    texte = str(valeur).strip()
    if not texte:
        return None
    texte = (
        texte.replace("\u00a0", "")
        .replace(" ", "")
        .replace("€", "")
        .replace("EUR", "")
        .replace(",", ".")
    )
    texte = re.sub(r"[^0-9.\-]", "", texte)
    if not texte:
        return None
    try:
        nombre = Decimal(texte)
    except InvalidOperation:
        return None
    if nombre < 0:
        return None
    return nombre.quantize(Decimal("0.01"))


def _date(valeur: object) -> date | None:
    if valeur is None:
        return None
    texte = str(valeur).strip()
    if not texte:
        return None
    for format_ in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%d/%m/%y"):
        try:
            from datetime import datetime

            return datetime.strptime(texte, format_).date()
        except ValueError:
            continue
    return None


def _nettoyer(champs: dict[str, object]) -> dict[str, object]:
    propres: dict[str, object] = {}
    for cle, valeur in champs.items():
        cible = SYNONYMES.get(_texte_cle(cle))
        if cible and valeur is not None and str(valeur).strip():
            propres[cible] = valeur
    return propres


def _lire_csv(contenu: str) -> dict[str, object]:
    premiere_ligne = contenu.splitlines()[0] if contenu.strip() else ""
    try:
        separateur = csv.Sniffer().sniff(premiere_ligne, delimiters=";,\t|").delimiter
    except csv.Error:
        separateur = ","
    lecteur = csv.DictReader(io.StringIO(contenu), delimiter=separateur)
    ligne = next(lecteur, None)
    if not ligne:
        return {}
    return _nettoyer({k: v for k, v in ligne.items() if k})


def _lire_texte(contenu: str) -> dict[str, object]:
    champs: dict[str, object] = {}
    for ligne in contenu.splitlines():
        if ":" not in ligne:
            continue
        cle, _, valeur = ligne.partition(":")
        champs[cle] = valeur
    return _nettoyer(champs)


def _lire_pdf(chemin: Path) -> tuple[dict[str, object], bool]:
    import pdfplumber

    morceaux: list[str] = []
    with pdfplumber.open(chemin) as pdf:
        for page in pdf.pages:
            morceaux.append(page.extract_text() or "")
    texte = "\n".join(morceaux).strip()
    if not texte:
        return {}, True
    return _lire_texte(texte), False


def extraire_piece(chemin: Path, piece_id: str) -> PieceExtraite:
    """Lit un fichier et renvoie une piece typee, sans jamais inventer de montant."""
    chemin = Path(chemin)
    if not chemin.exists():
        raise FileNotFoundError(f"fichier introuvable : {chemin.name}")
    if chemin.suffix.lower() not in SUFFIXES:
        raise ValueError(f"extension non acceptee : {chemin.suffix}")
    if chemin.stat().st_size > TAILLE_MAX_OCTETS:
        raise ValueError("fichier trop gros (limite 10 Mo)")

    non_lisible = False
    if chemin.suffix.lower() == ".pdf":
        bruts, non_lisible = _lire_pdf(chemin)
    elif chemin.suffix.lower() == ".csv":
        bruts = _lire_csv(chemin.read_text(encoding="utf-8-sig"))
    else:
        bruts = _lire_texte(chemin.read_text(encoding="utf-8-sig"))

    if non_lisible:
        return PieceExtraite(
            piece_id=piece_id,
            type=TypePiece.FACTURE_ACHAT,
            confidence=0.0,
            non_lisible=True,
            champs_manquants=["texte"],
        )

    montant_ht = _decimal(bruts.get("montant_ht"))
    montant_tva = _decimal(bruts.get("montant_tva"))
    montant_ttc = _decimal(bruts.get("montant_ttc"))
    if montant_ttc is None and montant_ht is not None and montant_tva is not None:
        montant_ttc = (montant_ht + montant_tva).quantize(Decimal("0.01"))
    if montant_ht is None and montant_ttc is not None and montant_tva is not None:
        montant_ht = (montant_ttc - montant_tva).quantize(Decimal("0.01"))
    if montant_tva is None and montant_ht is not None and montant_ttc is not None:
        montant_tva = (montant_ttc - montant_ht).quantize(Decimal("0.01"))

    devise = str(bruts.get("devise") or "EUR").upper()[:3]
    if not re.fullmatch(r"[A-Z]{3}", devise):
        devise = "EUR"

    type_piece = TypePiece.FACTURE_ACHAT
    texte_complet = f"{bruts.get('fournisseur', '')} {bruts.get('numero_piece', '')}".casefold()
    if "vente" in texte_complet or "facture client" in texte_complet:
        type_piece = TypePiece.FACTURE_VENTE
    elif "releve" in texte_complet or "relevé" in texte_complet:
        type_piece = TypePiece.RELEVE_BANCAIRE
    elif "frais" in texte_complet or "note" in texte_complet:
        type_piece = TypePiece.NOTE_FRAIS

    fournisseur = str(bruts.get("fournisseur") or "").strip() or None
    date_piece = _date(bruts.get("date_piece"))
    numero_piece = str(bruts.get("numero_piece") or "").strip() or None
    taux_tva = _decimal(bruts.get("taux_tva"))

    manquants = [
        nom
        for nom, valeur in (
            ("fournisseur", fournisseur),
            ("date_piece", date_piece),
            ("montant_ttc", montant_ttc),
            ("numero_piece", numero_piece),
        )
        if valeur is None
    ]

    # Confiance = base 0.95, moins 0.15 par champ indispensable absent.
    confidence = max(0.1, 0.95 - 0.15 * len(manquants))
    if montant_ttc is None:
        confidence = min(confidence, 0.45)

    return PieceExtraite(
        piece_id=piece_id,
        type=type_piece,
        fournisseur=fournisseur,
        date_piece=date_piece,
        devise=devise,
        montant_ht=montant_ht,
        montant_tva=montant_tva,
        montant_ttc=montant_ttc,
        taux_tva=taux_tva if taux_tva is not None else None,
        numero_piece=numero_piece,
        confidence=round(confidence, 2),
        champs_manquants=manquants,
        non_lisible=False,
    )


class ArgsParsePiece(StrictModel):
    # Aucun identifiant : user_id / client_id viennent du ContexteOutil.
    chemin: str = Field(min_length=1, max_length=400)
    piece_id: str = Field(min_length=1, max_length=64)


def _handler(args: ArgsParsePiece, contexte: ContexteOutil) -> PieceExtraite:
    chemin = Path(args.chemin).resolve()
    racine = RACINE_PIECES.resolve()
    if racine not in chemin.parents and chemin != racine:
        raise ValueError("chemin refuse : hors du dossier des pieces")
    return extraire_piece(chemin, args.piece_id)


enregistrer(
    OutilSpec(
        nom="parse_piece",
        description="Lit une piece (PDF texte, CSV, TXT) et renvoie les champs extraits avec une confiance.",
        args_model=ArgsParsePiece,
        handler=_handler,
    )
)
