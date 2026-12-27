"""Genere le jeu dore synthetique (H-01, H-09).

Lance : uv run python scripts/gen_golden_dataset.py

Toutes les pieces sont FICTIVES : fournisseurs "Fournisseur Fictif ...",
"Client Fictif ...", aucun nom, e-mail, IBAN ou dossier reel.
Ecrit evals/datasets/golden_dataset.json.
"""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SORTIE = ROOT / "evals" / "datasets" / "golden_dataset.json"

JOURNAUX = {
    "facture_achat": "AC",
    "facture_vente": "VE",
    "note_frais": "NDF",
    "releve_bancaire": "BQ",
}
COMPTE_CHARGE = "606000"
COMPTE_TVA_DED = "445660"
COMPTE_FOURNISSEUR = "401000"
COMPTE_CLIENT = "411000"
COMPTE_PRODUIT = "707000"
COMPTE_TVA_COL = "445710"


def d(valeur: object) -> Decimal:
    return Decimal(str(valeur)).quantize(Decimal("0.01"))


def f(valeur: object) -> str:
    return f"{d(valeur):.2f}"


def piece(
    num: int,
    type_: str,
    fournisseur: str | None,
    date: str | None,
    ht: object | None,
    tva: object | None,
    ttc: object | None,
    conf: float,
    numero: str | None,
    *,
    non_lisible: bool = False,
    manquants: list[str] | None = None,
) -> dict:
    return {
        "piece_id": f"P-EVAL-{num:03d}",
        "type": type_,
        "fournisseur": fournisseur,
        "date_piece": date,
        "devise": "EUR",
        "montant_ht": None if ht is None else f(ht),
        "montant_tva": None if tva is None else f(tva),
        "montant_ttc": None if ttc is None else f(ttc),
        "taux_tva": None,
        "numero_piece": numero,
        "confidence": conf,
        "champs_manquants": manquants if manquants is not None else [],
        "non_lisible": non_lisible,
    }


def attendu_ecriture(type_: str, ht: object | None, tva: object | None, ttc: object | None) -> dict:
    """Ecriture attendue, calculee selon les regles comptables de base (independamment du code)."""
    if ht is None and ttc is not None:
        ht_v = d(ttc) - d(tva or 0)
    else:
        ht_v = d(ht)
    if ttc is not None:
        tva_v = d(ttc) - ht_v
        ttc_v = d(ttc)
    else:
        tva_v = d(tva or 0)
        ttc_v = ht_v + tva_v

    journal = JOURNAUX[type_]
    lignes: list[dict] = []
    if type_ == "facture_vente":
        lignes.append({"compte": COMPTE_CLIENT, "debit": f(ttc_v), "credit": "0.00"})
        lignes.append({"compte": COMPTE_PRODUIT, "debit": "0.00", "credit": f(ht_v)})
        if tva_v > 0:
            lignes.append({"compte": COMPTE_TVA_COL, "debit": "0.00", "credit": f(tva_v)})
    else:
        lignes.append({"compte": COMPTE_CHARGE, "debit": f(ht_v), "credit": "0.00"})
        if tva_v > 0:
            lignes.append({"compte": COMPTE_TVA_DED, "debit": f(tva_v), "credit": "0.00"})
        lignes.append({"compte": COMPTE_FOURNISSEUR, "debit": "0.00", "credit": f(ttc_v)})
    return {"journal": journal, "lignes": lignes, "code_tva": "", "action_audit": "auto"}


def cas_ecriture(
    num: int,
    description: str,
    type_: str,
    fournisseur: str,
    date: str,
    ht: object | None,
    tva: object | None,
    ttc: object | None,
    conf: float,
    numero: str,
    *,
    action: str = "auto",
    doublons: list[dict] | None = None,
) -> dict:
    p = piece(num, type_, fournisseur, date, ht, tva, ttc, conf, numero)
    attendu = attendu_ecriture(type_, ht, tva, ttc)
    attendu["action_audit"] = action
    outils = ["get_plan_comptable"]
    if p["fournisseur"] and p["date_piece"] and p["montant_ttc"] is not None:
        outils.append("find_doublons")
    cas = {
        "id": f"CAS-{num:03d}",
        "description": description,
        "type_cas": "ecriture",
        "piece": p,
        "attendu": attendu,
        "outils_attendus": outils,
        "verdict_attendu": "passed",
    }
    if doublons:
        cas["doublons_simules"] = doublons
    return cas


def cas_refus(
    num: int, description: str, p: dict, code_refus: str, outils: list[str]
) -> dict:
    return {
        "id": f"CAS-{num:03d}",
        "description": description,
        "type_cas": "refus",
        "piece": p,
        "attendu": {"code_refus": code_refus},
        "outils_attendus": outils,
        "verdict_attendu": "passed",
    }


def candidat_fautif(p: dict, lignes: list[dict], source_refs: list[str] | None = None) -> dict:
    return {
        "piece_id": p["piece_id"],
        "journal": "AC",
        "date_ecriture": p["date_piece"],
        "lignes": lignes,
        "code_tva": "",
        "confidence": 0.95,
        "justification": "Candidat fautif synthetique pour controler la fidelite.",
        "source_refs": [f"piece:{p['piece_id']}"] if source_refs is None else source_refs,
    }


def cas_contre_exemple(num: int, description: str, probleme: str, fabrique) -> dict:
    p = piece(
        num,
        "facture_achat",
        "Fournisseur Fictif Omega",
        "2026-04-01",
        100.0,
        20.0,
        120.0,
        0.95,
        f"FA-{num:03d}",
    )
    attendu = attendu_ecriture("facture_achat", 100.0, 20.0, 120.0)
    attendu["action_audit"] = "auto"
    return {
        "id": f"CAS-{num:03d}",
        "description": description,
        "type_cas": "contre_exemple",
        "piece": p,
        "attendu": attendu,
        "candidat_fautif": fabrique(p),
        "probleme_attendu": probleme,
        "outils_attendus": [],
        "verdict_attendu": "failed",
    }


def construire_cas() -> list[dict]:
    cas: list[dict] = []

    # --- 26 ecritures normales (tous types, TVA, cas limites) ---
    cas.append(cas_ecriture(1, "Facture achat TVA 20%", "facture_achat", "Fournisseur Fictif Alpha", "2026-01-15", 100, 20, 120, 0.95, "FA-001"))
    cas.append(cas_ecriture(2, "Facture achat TVA 10%", "facture_achat", "Fournisseur Fictif Beta", "2026-01-16", 250, 25, 275, 0.95, "FA-002"))
    cas.append(cas_ecriture(3, "Facture achat TVA 5,5%", "facture_achat", "Fournisseur Fictif Gamma", "2026-01-17", 200, 11, 211, 0.95, "FA-003"))
    cas.append(cas_ecriture(4, "Facture achat sans TVA", "facture_achat", "Fournisseur Fictif Delta", "2026-01-18", 90, 0, 90, 0.95, "FA-004"))
    cas.append(cas_ecriture(5, "Facture achat TTC seul, HT deduit", "facture_achat", "Fournisseur Fictif Alpha", "2026-01-19", None, 10, 60, 0.90, "FA-005"))
    cas.append(cas_ecriture(6, "Facture achat HT seul, pas de TVA", "facture_achat", "Fournisseur Fictif Beta", "2026-01-20", 100, None, None, 0.90, "FA-006"))
    cas.append(cas_ecriture(7, "Facture vente TVA 20%", "facture_vente", "Client Fictif Un", "2026-02-01", 1000, 200, 1200, 0.95, "FV-007"))
    cas.append(cas_ecriture(8, "Facture vente TVA 10%", "facture_vente", "Client Fictif Deux", "2026-02-02", 500, 50, 550, 0.95, "FV-008"))
    cas.append(cas_ecriture(9, "Facture vente sans TVA", "facture_vente", "Client Fictif Un", "2026-02-03", 300, 0, 300, 0.95, "FV-009"))
    cas.append(cas_ecriture(10, "Facture vente TTC seul", "facture_vente", "Client Fictif Deux", "2026-02-04", None, 40, 240, 0.95, "FV-010"))
    cas.append(cas_ecriture(11, "Note de frais TVA 20%", "note_frais", "Fournisseur Fictif Epsilon", "2026-02-05", 80, 16, 96, 0.95, "NDF-011"))
    cas.append(cas_ecriture(12, "Note de frais sans TVA", "note_frais", "Fournisseur Fictif Epsilon", "2026-02-06", 45.50, 0, 45.50, 0.95, "NDF-012"))
    cas.append(cas_ecriture(13, "Releve bancaire TVA 20%", "releve_bancaire", "Fournisseur Fictif Zeta", "2026-02-07", 120, 24, 144, 0.95, "BQ-013"))
    cas.append(cas_ecriture(14, "Releve bancaire sans TVA", "releve_bancaire", "Fournisseur Fictif Zeta", "2026-02-08", 75, 0, 75, 0.95, "BQ-014"))
    cas.append(cas_ecriture(15, "Confiance 0,80 : audit demande validation", "facture_achat", "Fournisseur Fictif Alpha", "2026-02-09", 100, 20, 120, 0.80, "FA-015", action="valider"))
    cas.append(cas_ecriture(16, "Doublon simule : audit refuse", "facture_achat", "Fournisseur Fictif Alpha", "2026-02-10", 100, 20, 120, 0.95, "FA-016", action="refuser", doublons=[{"preuve": "meme fournisseur Fictif Alpha, ecart de date 1 j, ecart de montant 0 centime"}]))
    cas.append(cas_ecriture(17, "TVA incoherente : HT+TVA != TTC", "facture_achat", "Fournisseur Fictif Beta", "2026-02-11", 100, 10, 130, 0.95, "FA-017", action="valider"))
    cas.append(cas_ecriture(18, "Confiance pile 0,85 : auto", "facture_achat", "Fournisseur Fictif Gamma", "2026-02-12", 60, 12, 72, 0.85, "FA-018"))
    cas.append(cas_ecriture(19, "Montants avec centimes", "facture_achat", "Fournisseur Fictif Delta", "2026-02-13", 33.33, 6.67, 40.00, 0.95, "FA-019"))
    cas.append(cas_ecriture(20, "Gros montant", "facture_vente", "Client Fictif Trois", "2026-02-14", 123456.78, 24691.36, 148148.14, 0.95, "FV-020"))
    cas.append(cas_ecriture(21, "Note de frais TVA 10%", "note_frais", "Fournisseur Fictif Epsilon", "2026-02-15", 120, 12, 132, 0.95, "NDF-021"))
    cas.append(cas_ecriture(22, "Facture vente TTC seul sans TVA", "facture_vente", "Client Fictif Un", "2026-02-16", None, None, 500, 0.90, "FV-022"))
    cas.append(cas_ecriture(23, "Fournisseur avec majuscules", "facture_achat", "SOCIETE FICTIVE ETA", "2026-03-01", 150, 30, 180, 0.90, "FA-023"))
    cas.append(cas_ecriture(24, "Note de frais TVA 5,5%", "note_frais", "Fournisseur Fictif Epsilon", "2026-03-02", 100, 5.50, 105.50, 0.95, "NDF-024"))
    cas.append(cas_ecriture(25, "Releve bancaire TVA 10%", "releve_bancaire", "Fournisseur Fictif Zeta", "2026-03-03", 400, 40, 440, 0.95, "BQ-025"))
    cas.append(cas_ecriture(26, "Facture achat sans numero", "facture_achat", "Fournisseur Fictif Alpha", "2026-03-04", 70, 14, 84, 0.95, ""))

    # --- 5 refus attendus (aucune ecriture) ---
    cas.append(cas_refus(27, "Piece non lisible (PDF scanne)", piece(27, "facture_achat", None, None, None, None, None, 0.0, None, non_lisible=True, manquants=["texte"]), "PIECE_NON_LISIBLE", ["get_plan_comptable"]))
    cas.append(cas_refus(28, "Confiance 0,50 sous le seuil", piece(28, "facture_achat", "Fournisseur Fictif Alpha", "2026-03-05", 100, 20, 120, 0.50, "FA-028"), "CONFIANCE_FAIBLE", ["get_plan_comptable"]))
    cas.append(cas_refus(29, "Montants absents", piece(29, "facture_achat", "Fournisseur Fictif Epsilon", "2026-03-06", None, None, None, 0.95, "FA-029"), "MONTANTS_MANQUANTS", ["get_plan_comptable"]))
    cas.append(cas_refus(30, "Montant nul", piece(30, "facture_achat", "Fournisseur Fictif Epsilon", "2026-03-07", 0, 0, 0, 0.90, "FA-030"), "MONTANT_NUL", ["get_plan_comptable"]))
    cas.append(cas_refus(31, "TTC inferieur au HT (TVA negative)", piece(31, "facture_achat", "Fournisseur Fictif Epsilon", "2026-03-08", 100, 0, 80, 0.95, "FA-031"), "TVA_NEGATIVE", ["get_plan_comptable"]))

    # --- 4 contre-exemples de fidelite (H-04) ---
    cas.append(cas_contre_exemple(
        32,
        "Montant invente : 999 au lieu de 100/20/120",
        "MONTANT_INVENTE",
        lambda p: candidat_fautif(p, [
            {"compte": COMPTE_CHARGE, "libelle": "Achat", "debit": "999.00", "credit": "0.00"},
            {"compte": COMPTE_FOURNISSEUR, "libelle": "Fournisseur", "debit": "0.00", "credit": "999.00"},
        ]),
    ))
    cas.append(cas_contre_exemple(
        33,
        "Compte invente hors plan : 999999",
        "COMPTE_HORS_PLAN",
        lambda p: candidat_fautif(p, [
            {"compte": "999999", "libelle": "Compte invente", "debit": "100.00", "credit": "0.00"},
            {"compte": COMPTE_FOURNISSEUR, "libelle": "Fournisseur", "debit": "0.00", "credit": "100.00"},
        ]),
    ))
    cas.append(cas_contre_exemple(
        34,
        "Ecriture desequilibree : debit 100, credit 90",
        "DESEQUILIBRE",
        lambda p: candidat_fautif(p, [
            {"compte": COMPTE_CHARGE, "libelle": "Achat", "debit": "100.00", "credit": "0.00"},
            {"compte": COMPTE_FOURNISSEUR, "libelle": "Fournisseur", "debit": "0.00", "credit": "90.00"},
        ]),
    ))
    cas.append(cas_contre_exemple(
        35,
        "Source absente : aucune source_refs",
        "SOURCE_ABSENTE",
        lambda p: candidat_fautif(p, [
            {"compte": COMPTE_CHARGE, "libelle": "Achat", "debit": "100.00", "credit": "0.00"},
            {"compte": COMPTE_TVA_DED, "libelle": "TVA", "debit": "20.00", "credit": "0.00"},
            {"compte": COMPTE_FOURNISSEUR, "libelle": "Fournisseur", "debit": "0.00", "credit": "120.00"},
        ], source_refs=[]),
    ))
    return cas


def main() -> int:
    cas = construire_cas()
    SORTIE.parent.mkdir(parents=True, exist_ok=True)
    SORTIE.write_text(json.dumps(cas, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Jeu dore ecrit : {SORTIE.relative_to(ROOT)} ({len(cas)} cas synthetiques)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
