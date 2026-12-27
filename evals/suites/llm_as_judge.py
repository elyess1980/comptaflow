"""Suite d'evaluation : jeu dore + juge LLM + rapport (etape 8).

Lance : uv run python -m evals.suites.llm_as_judge

Le rapport separe passed / failed / error, note 5 criteres (compte, equilibre,
TVA, source, format), controle la fidelite, l'exactitude des outils, le cout,
la latence P95 et classe les erreurs (systeme, test, env, fournisseur).
Le rapport JSON est ecrit dans evals/reports/.
"""

from __future__ import annotations

import asyncio
import json
import random
import re
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Awaitable, Callable

from pydantic import Field, ValidationError

from agents.specialists import audit_risque, collecte_tri, imputation, validation_export
from evals.fidelite import verifier_fidelite
from evals.grille import CRITERES, grille_deterministe
from evals.juge import ErreurJuge, appeler_juge
from evals.metrics import cout_usd, percentile, resume_erreurs
from governance.policies.loader import evaluation as regles_evaluation
from orchestration.aio import run_async
from orchestration.envfile import get_setting
from orchestration.schemas import PieceExtraite, StrictModel
from orchestration.state import LotState
from prompts.library import charger, version
from prompts.library.juge_eval_prompt import MESSAGE_UTILISATEUR

RACINE = Path(__file__).resolve().parents[2]
DATASET = RACINE / "evals" / "datasets" / "golden_dataset.json"
REPORTS = RACINE / "evals" / "reports"

JugeFn = Callable[[str, str, str, int], Awaitable[tuple[dict, dict[str, int], float]]]


class VerdictJuge(StrictModel):
    case_id: str = Field(min_length=1, max_length=32)
    compte: bool
    equilibre: bool
    tva: bool
    source: bool
    format: bool
    commentaire: str = Field(default="", max_length=400)


class ReponseJuge(StrictModel):
    resultats: list[VerdictJuge]


def charger_dataset(chemin: Path = DATASET) -> list[dict[str, Any]]:
    return json.loads(Path(chemin).read_text(encoding="utf-8"))


def _d(valeur: Any) -> Decimal:
    try:
        return Decimal(str(valeur if valeur is not None else 0)).quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        return Decimal("0.00")


async def executer_chaine(
    cas: dict[str, Any], plan: list[dict[str, Any]], trace: list[str]
) -> dict[str, Any]:
    """Execute la chaine deterministe (4 specialistes) sur une piece du jeu dore."""
    piece = PieceExtraite.model_validate(cas["piece"])
    etat = LotState(
        lot_id="LOT-EVAL",
        user_id="USR-EVAL",
        client_id="CLI-EVAL",
        pieces=[piece],
    )

    async def chargeur(contexte: Any) -> list[dict[str, Any]]:
        trace.append("get_plan_comptable")
        return plan

    doublons_simules = list(cas.get("doublons_simules") or [])

    async def chercheur(piece_x: PieceExtraite, contexte: Any) -> list[dict[str, Any]]:
        if not (piece_x.fournisseur and piece_x.date_piece and piece_x.montant_ttc):
            return []
        trace.append("find_doublons")
        return doublons_simules

    async def fusionner(resultat: dict[str, Any]) -> LotState:
        return LotState.model_validate({**etat.model_dump(), **resultat})

    etat = await fusionner(await collecte_tri.noeud(etat))
    etat = await fusionner(await imputation.noeud(etat, chargeur=chargeur))
    etat = await fusionner(await audit_risque.noeud(etat, chercheur=chercheur))
    etat = await fusionner(await validation_export.noeud(etat))

    candidat = etat.ecritures[0].model_dump(mode="json") if etat.ecritures else None
    codes_refus = sorted({constat.code for rapport in etat.rapports for constat in rapport.constats})
    actions = {rapport.action_recommandee for rapport in etat.rapports if rapport.piece_id == piece.piece_id}
    action_audit = next(iter(actions), None)
    return {
        "candidat": candidat,
        "codes_refus": codes_refus,
        "action_audit": action_audit,
    }


def construire_message(cas_lot: list[tuple[dict[str, Any], dict[str, Any]]]) -> str:
    """Message utilisateur du juge : donnees uniquement, un bloc <cas> par cas."""
    blocs: list[str] = []
    for cas, candidat in cas_lot:
        piece = cas["piece"]
        attendu = cas["attendu"]
        cand = candidat or {}
        charge = {
            "piece": {
                "piece_id": piece.get("piece_id"),
                "type": piece.get("type"),
                "fournisseur": piece.get("fournisseur"),
                "date_piece": piece.get("date_piece"),
                "montant_ht": piece.get("montant_ht"),
                "montant_tva": piece.get("montant_tva"),
                "montant_ttc": piece.get("montant_ttc"),
                "confidence": piece.get("confidence"),
            },
            "attendu": {
                "journal": attendu.get("journal"),
                "lignes": [
                    {"compte": l.get("compte"), "debit": l.get("debit"), "credit": l.get("credit")}
                    for l in attendu.get("lignes", [])
                ],
            },
            "candidat": {
                "piece_id": cand.get("piece_id"),
                "journal": cand.get("journal"),
                "date_ecriture": cand.get("date_ecriture"),
                "lignes": [
                    {"compte": l.get("compte"), "debit": l.get("debit"), "credit": l.get("credit")}
                    for l in cand.get("lignes", [])
                ],
                "code_tva": cand.get("code_tva"),
                "confidence": cand.get("confidence"),
                "justification": str(cand.get("justification") or "")[:80],
                "source_refs": cand.get("source_refs"),
            },
        }
        blocs.append(
            f'<cas id="{cas["id"]}">\n'
            + json.dumps(charge, ensure_ascii=False, default=str)
            + "\n</cas>"
        )
    return MESSAGE_UTILISATEUR + "\n" + "\n".join(blocs)


async def _appel_avec_retry(
    systeme: str,
    message: str,
    modele: str,
    tentatives: int,
    pause: float,
    appel_juge: JugeFn,
) -> tuple[dict, dict[str, int], float]:
    derniere: Exception | None = None
    for essai in range(tentatives):
        try:
            return await appel_juge(systeme, message, modele, 1200)
        except ErreurJuge as erreur:
            derniere = erreur
            if erreur.classe != "fournisseur" or essai == tentatives - 1:
                raise
            attente = max(pause * (2**essai), float(erreur.retry_after or 0.0))
            await asyncio.sleep(min(attente, 65.0) + random.uniform(0, 0.5))
    raise derniere  # type: ignore[misc]


def _erreur_juge(erreur: Exception) -> tuple[str, str, str]:
    """Renvoie (classe, code, message) pour une exception du juge."""
    if isinstance(erreur, ErreurJuge):
        return erreur.classe, erreur.code, erreur.message
    if isinstance(erreur, ValidationError):
        return "test", "SCHEMA_JUGE_INVALIDE", "sortie du juge non conforme au schema"
    return "systeme", type(erreur).__name__, str(erreur)[:200]


async def executer_evaluation(
    cas_liste: list[dict[str, Any]],
    plan: list[dict[str, Any]],
    appel_juge: JugeFn = appeler_juge,
    modele: str | None = None,
    ecrire_rapport: bool = True,
) -> dict[str, Any]:
    """Execute l'evaluation complete et renvoie le rapport (dict)."""
    regles = regles_evaluation()
    taille_lot = max(1, int(regles.get("taille_lot_juge", 5)))
    tentatives = max(1, int(regles.get("tentatives_juge", 4)))
    pause = float(regles.get("pause_retry_secondes", 2))
    pause_lots = float(regles.get("pause_entre_lots_secondes", 2))
    tarifs = regles.get("tarifs_par_million_usd", {})
    modele_juge = modele or (get_setting("GROQ_JUDGE_MODEL") or "").strip()
    tarif = tarifs.get(modele_juge, {"entree": 0.0, "sortie": 0.0})
    plan_set = {str(compte["compte"]) for compte in plan}

    fiches: dict[str, dict[str, Any]] = {}
    a_juger: list[dict[str, Any]] = []

    for cas in cas_liste:
        fiche: dict[str, Any] = {
            "id": cas["id"],
            "type_cas": cas["type_cas"],
            "verdict_attendu": cas.get("verdict_attendu"),
            "outils_attendus": sorted(cas.get("outils_attendus") or []),
            "outils_obtenus": [],
            "candidat": None,
            "grille_deterministe": None,
            "fidelite": [],
            "action_audit_attendue": (cas.get("attendu") or {}).get("action_audit"),
            "action_audit_obtenue": None,
            "criteres": None,
            "verdict": None,
            "erreur": None,
            "commentaire": "",
            "duree_juge_s": None,
            "tokens": {"entree": 0, "sortie": 0},
        }
        trace: list[str] = []
        if cas["type_cas"] == "contre_exemple":
            candidat = cas["candidat_fautif"]
            execution = {"candidat": candidat, "codes_refus": [], "action_audit": None}
            fiche["outils_obtenus"] = []
            fiche["fidelite"] = verifier_fidelite(cas["piece"], candidat, plan_set)
        else:
            try:
                execution = await executer_chaine(cas, plan, trace)
            except Exception as erreur:  # noqa: BLE001 - erreur de chaine classee systeme
                fiche["verdict"] = "error"
                fiche["erreur"] = {
                    "classe": "systeme",
                    "code": type(erreur).__name__,
                    "message": str(erreur)[:200],
                }
                fiches[cas["id"]] = fiche
                continue
            fiche["outils_obtenus"] = sorted(trace)
            candidat = execution["candidat"]
            fiche["action_audit_obtenue"] = execution["action_audit"]
            if candidat is not None:
                fiche["fidelite"] = verifier_fidelite(cas["piece"], candidat, plan_set)
        fiche["candidat"] = candidat

        if cas["type_cas"] == "refus":
            attendu_code = (cas.get("attendu") or {}).get("code_refus")
            ok = candidat is None and attendu_code in execution["codes_refus"]
            fiche["verdict"] = "passed" if ok else "failed"
            fiche["codes_refus"] = execution["codes_refus"]
            if not ok:
                fiche["erreur"] = {
                    "classe": "systeme" if candidat is None else "test",
                    "code": "REFUS_ATTENDU_NON_OBTENU",
                    "message": f"attendu {attendu_code}, obtenu {execution['codes_refus']}",
                }
        elif candidat is None:
            fiche["verdict"] = "failed"
            fiche["erreur"] = {
                "classe": "systeme",
                "code": "AUCUNE_ECRITURE",
                "message": "la chaine n'a produit aucune ecriture pour ce cas",
            }
        else:
            fiche["grille_deterministe"] = grille_deterministe(
                cas["piece"], cas["attendu"], candidat, plan_set
            )
            a_juger.append(cas)
        fiches[cas["id"]] = fiche

    # --- Juge LLM par lots ---
    systeme = charger("juge_eval")
    tokens_total = {"entree": 0, "sortie": 0}
    durees_juge: list[float] = []

    for debut in range(0, len(a_juger), taille_lot):
        if debut > 0 and pause_lots > 0:
            await asyncio.sleep(pause_lots)
        lot = a_juger[debut : debut + taille_lot]
        restants = list(lot)
        for essai in range(tentatives):
            if not restants:
                break
            message = construire_message(
                [(cas, fiches[cas["id"]]["candidat"]) for cas in restants]
            )
            try:
                contenu, tokens, duree = await _appel_avec_retry(
                    systeme, message, modele_juge, tentatives, pause, appel_juge
                )
                reponse = ReponseJuge.model_validate(contenu)
            except Exception as erreur:  # noqa: BLE001 - erreur identifiee et classee
                classe, code, texte_erreur = _erreur_juge(erreur)
                for cas in restants:
                    fiche = fiches[cas["id"]]
                    fiche["verdict"] = "error"
                    fiche["erreur"] = {
                        "classe": classe,
                        "code": code,
                        "message": texte_erreur[:200],
                    }
                restants = []
                break

            tokens_total["entree"] += int(tokens.get("entree", 0))
            tokens_total["sortie"] += int(tokens.get("sortie", 0))
            durees_juge.append(round(float(duree), 4))
            par_id = {verdict.case_id: verdict for verdict in reponse.resultats}
            part = max(1, len(restants))
            traites: list[dict[str, Any]] = []
            for cas in restants:
                verdict = par_id.get(cas["id"])
                if verdict is None:
                    continue
                fiche = fiches[cas["id"]]
                criteres = {critere: bool(getattr(verdict, critere)) for critere in CRITERES}
                fiche["criteres"] = criteres
                fiche["verdict"] = "passed" if all(criteres.values()) else "failed"
                fiche["commentaire"] = verdict.commentaire
                fiche["duree_juge_s"] = round(float(duree) / part, 4)
                fiche["tokens"] = {
                    "entree": int(tokens.get("entree", 0) // part),
                    "sortie": int(tokens.get("sortie", 0) // part),
                }
                traites.append(cas)
            for cas in traites:
                restants.remove(cas)
            if restants and essai == tentatives - 1:
                for cas in restants:
                    fiche = fiches[cas["id"]]
                    fiche["verdict"] = "error"
                    fiche["erreur"] = {
                        "classe": "test",
                        "code": "CAS_MANQUANT_JUGE",
                        "message": "le juge n'a pas renvoye de resultat pour ce cas",
                    }

    # --- Assemblage du rapport ---
    passing = [f["id"] for f in fiches.values() if f["verdict"] == "passed"]
    failing = [f["id"] for f in fiches.values() if f["verdict"] == "failed"]
    erreurs_ids = [f["id"] for f in fiches.values() if f["verdict"] == "error"]

    grille_stats = {
        critere: {
            "ok": sum(1 for f in fiches.values() if f["criteres"] and f["criteres"].get(critere)),
            "ko": sum(
                1 for f in fiches.values() if f["criteres"] and not f["criteres"].get(critere)
            ),
        }
        for critere in CRITERES
    }

    normaux = [
        f for f in fiches.values() if f["type_cas"] == "ecriture" and f["candidat"] is not None
    ]
    contre = [f for f in fiches.values() if f["type_cas"] == "contre_exemple"]
    attendus_probleme = {
        cas["id"]: cas.get("probleme_attendu") for cas in cas_liste if cas["type_cas"] == "contre_exemple"
    }
    detectes = [
        f["id"] for f in contre if attendus_probleme.get(f["id"]) in (f["fidelite"] or [])
    ]
    fidelite = {
        "ecritures_verifiees": len(normaux),
        "ecritures_non_fideles": [f["id"] for f in normaux if f["fidelite"]],
        "contre_exemples": len(contre),
        "contre_exemples_detectes": len(detectes),
        "detectes": detectes,
        "manques": [f["id"] for f in contre if f["id"] not in detectes],
    }

    outils_ok = sum(1 for f in fiches.values() if f["outils_obtenus"] == f["outils_attendus"])
    exactitude_outils = {
        "cas_corrects": outils_ok,
        "total": len(cas_liste),
        "score": round(outils_ok / len(cas_liste), 4) if cas_liste else 0.0,
        "non_conformes": [
            {
                "id": f["id"],
                "attendus": f["outils_attendus"],
                "obtenus": f["outils_obtenus"],
            }
            for f in fiches.values()
            if f["outils_obtenus"] != f["outils_attendus"]
        ],
    }

    nb_juges = max(1, len(a_juger))
    cout_total = cout_usd(tokens_total["entree"], tokens_total["sortie"], tarif)
    cout = {
        "modele_juge": modele_juge,
        "tokens_entree": tokens_total["entree"],
        "tokens_sortie": tokens_total["sortie"],
        "cout_total_usd": round(cout_total, 8),
        "cout_par_piece_usd": round(cout_total / nb_juges, 8),
        "cout_par_lot_usd": round(cout_total / nb_juges, 8),
        "tarif_par_million_usd": tarif,
        "tarifs_releves_le": regles.get("tarifs_releves_le"),
        "note": "1 cas du jeu dore = 1 piece = 1 lot",
    }

    latence = {
        "appels_juge": len(durees_juge),
        "p50_s": percentile(durees_juge, 50),
        "p95_s": percentile(durees_juge, 95),
        "max_s": round(max(durees_juge), 4) if durees_juge else 0.0,
        "moyenne_s": round(sum(durees_juge) / len(durees_juge), 4) if durees_juge else 0.0,
    }

    par_classe: dict[str, list[dict[str, Any]]] = {
        "systeme": [],
        "test": [],
        "env": [],
        "fournisseur": [],
    }
    non_conformes: list[dict[str, Any]] = []
    for f in fiches.values():
        verdict = f["verdict"]
        attendu = f.get("verdict_attendu")
        if verdict is not None and attendu and verdict != attendu:
            non_conformes.append({"id": f["id"], "champ": "verdict", "attendu": attendu, "obtenu": verdict})
        if (
            f["type_cas"] == "ecriture"
            and f.get("action_audit_attendue")
            and f.get("action_audit_obtenue") is not None
            and f["action_audit_attendue"] != f["action_audit_obtenue"]
        ):
            non_conformes.append(
                {
                    "id": f["id"],
                    "champ": "action_audit",
                    "attendu": f["action_audit_attendue"],
                    "obtenu": f["action_audit_obtenue"],
                }
            )
        classe: str | None = None
        if verdict == "error":
            classe = (f["erreur"] or {}).get("classe") or "systeme"
        elif verdict == "failed":
            if f["type_cas"] == "contre_exemple":
                classe = None  # echec attendu du candidat fautif
            elif f["type_cas"] == "refus":
                classe = (f["erreur"] or {}).get("classe") or "systeme"
            else:
                grille = f.get("grille_deterministe") or {}
                classe = "systeme" if not all(grille.values()) else "test"
        elif verdict == "passed" and attendu == "failed":
            classe = "test"  # le juge a laisse passer un contre-exemple
        if classe:
            par_classe.setdefault(classe, []).append(
                {
                    "id": f["id"],
                    "code": (f["erreur"] or {}).get("code", verdict),
                    "message": (f["erreur"] or {}).get("message", f.get("commentaire", "")),
                }
            )

    analyse_erreurs = resume_erreurs(par_classe)
    conforme = not non_conformes and all(
        analyse_erreurs[classe]["nombre"] == 0 for classe in analyse_erreurs
    )

    rapport: dict[str, Any] = {
        "horodatage": datetime.now(timezone.utc).isoformat(),
        "prompt_version": version("juge_eval"),
        "modele_juge": modele_juge,
        "nb_cas": len(cas_liste),
        "verdicts": {"passed": passing, "failed": failing, "error": erreurs_ids},
        "comptes": {
            "passed": len(passing),
            "failed": len(failing),
            "error": len(erreurs_ids),
        },
        "grille": grille_stats,
        "fidelite": fidelite,
        "exactitude_outils": exactitude_outils,
        "cout": cout,
        "latence": latence,
        "analyse_erreurs": analyse_erreurs,
        "non_conformes": non_conformes,
        "conforme": conforme,
        "cas": list(fiches.values()),
    }

    if ecrire_rapport:
        REPORTS.mkdir(parents=True, exist_ok=True)
        chemin = REPORTS / f"rapport_eval_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        chemin.write_text(
            json.dumps(rapport, ensure_ascii=False, indent=2, default=str), encoding="utf-8"
        )
        rapport["chemin_rapport"] = str(chemin)
    return rapport


def afficher(rapport: dict[str, Any]) -> None:
    comptes = rapport["comptes"]
    grille = rapport["grille"]
    fidelite = rapport["fidelite"]
    outils = rapport["exactitude_outils"]
    cout = rapport["cout"]
    latence = rapport["latence"]
    erreurs = rapport["analyse_erreurs"]

    print(f"Jeu dore : {rapport['nb_cas']} cas synthetiques")
    print(f"Juge : {rapport['modele_juge']} (prompt {rapport['prompt_version']})")
    print(
        f"Verdicts -> passed: {comptes['passed']}, failed: {comptes['failed']}, "
        f"error: {comptes['error']}"
    )
    print(
        "Grille -> "
        + " | ".join(
            f"{critere}: {grille[critere]['ok']} ok / {grille[critere]['ko']} ko" for critere in CRITERES
        )
    )
    print(
        "Fidelite -> "
        f"{fidelite['ecritures_verifiees']} ecritures verifiees, "
        f"{len(fidelite['ecritures_non_fideles'])} non fidele(s) ; "
        f"{fidelite['contre_exemples_detectes']}/{fidelite['contre_exemples']} contre-exemples detectes"
    )
    print(
        f"Outils -> exactitude {outils['cas_corrects']}/{outils['total']} = {outils['score']}"
    )
    print(
        f"Cout -> {cout['tokens_entree']} tokens entree, {cout['tokens_sortie']} sortie ; "
        f"par piece {cout['cout_par_piece_usd']:.8f} USD ; par lot {cout['cout_par_lot_usd']:.8f} USD"
    )
    print(
        f"Latence juge -> p50 {latence['p50_s']} s ; P95 {latence['p95_s']} s ; "
        f"max {latence['max_s']} s (n={latence['appels_juge']})"
    )
    print(
        "Analyse erreurs -> "
        + ", ".join(f"{classe}: {erreurs[classe]['nombre']}" for classe in erreurs)
    )
    if rapport.get("non_conformes"):
        print(f"Non conformes : {len(rapport['non_conformes'])} (voir rapport)")
        for ecart in rapport["non_conformes"][:5]:
            print("  -", ecart)
    if rapport.get("chemin_rapport"):
        print("Rapport :", Path(rapport["chemin_rapport"]).relative_to(RACINE))


async def principal() -> int:
    cas_liste = charger_dataset()
    try:
        from tools.definitions.get_plan_comptable import lister_comptes

        plan = await lister_comptes(limite=200)
    except Exception as erreur:  # noqa: BLE001 - classe env
        print(f"[ECHEC] plan comptable indisponible (classe env) : {type(erreur).__name__}")
        print("RESULTAT : evaluation non executee (NOT verified).")
        return 2
    rapport = await executer_evaluation(cas_liste, plan)
    afficher(rapport)
    print()
    if rapport["conforme"]:
        print("RESULTAT : evaluation conforme (verifiee).")
        return 0
    print("RESULTAT : ecarts detectes, lire le rapport avant de continuer.")
    return 1


if __name__ == "__main__":
    raise SystemExit(run_async(principal()))
