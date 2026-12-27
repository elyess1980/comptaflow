"""Controle de l'etape 6 : le graphe compile et route 5 intentions.

Lance : uv run python scripts/check_supervisor.py

Le script dit toujours qui a repondu : le modele ou le repli par mots-cles.
Les 5 routages ne comptent que s'ils viennent du modele.
Chaque appel au modele ecrit une ligne JSON dans logs/api.log avec
`prompt_version` et `model_version` (E-07).
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from api.journal import configurer_journal  # noqa: E402
from orchestration.aio import run_async  # noqa: E402
from orchestration.graph import build_graph  # noqa: E402
from orchestration.supervisor import decider, version_prompt  # noqa: E402
from prompts.library import PROMPTS, charger  # noqa: E402

DEMANDES: tuple[tuple[str, str], ...] = (
    ("Depose ces trois factures dans le dossier du client.", "collecte_tri"),
    ("Impute la facture F-2026-014 sur le bon compte.", "imputation"),
    ("Verifie les risques et les doublons du lot L-2026-001.", "audit_risque"),
    ("Prepare l'export CSV et fais valider le lot.", "validation_export"),
    ("Bonjour, comment fonctionne l'outil ?", "FINISH"),
)


async def principal() -> int:
    configurer_journal()
    graphe = build_graph()
    noeuds = sorted(graphe.get_graph().nodes)
    print("Graphe compile :", ", ".join(noeuds))
    print("Interruption avant : approval_gate")
    print("Version du prompt superviseur :", version_prompt())
    print("Prompts disponibles :", ", ".join(sorted(PROMPTS)))
    print()

    reussis = 0
    par_modele = 0
    for texte, attendu in DEMANDES:
        routage = await decider(texte)
        obtenu = routage.decision.next_agent.value
        ok = obtenu == attendu
        reussis += int(ok)
        par_modele += int(routage.decision is not None and routage.par_modele)
        print(f"[{'OK' if ok else 'ECHEC'}] {texte[:52]:<52} -> {obtenu:<18} ({routage.source})")

    print()
    print(f"Routages corrects : {reussis}/{len(DEMANDES)}")
    print(f"Reponses du modele : {par_modele}/{len(DEMANDES)}")
    for nom in PROMPTS:
        if "<prompt version=" not in charger(nom):
            print(f"PROMPT NON ENVELOPPE : {nom}")
            return 1

    if reussis == len(DEMANDES) and par_modele == len(DEMANDES):
        print("RESULTAT : 5/5 routages par le modele (verifie).")
        return 0
    if reussis == len(DEMANDES):
        print("RESULTAT : 5/5 routages, mais le modele n'a pas repondu. Repli utilise : NOT verified.")
        return 1
    print("RESULTAT : routage incorrect. Corrige le prompt ou le repli.")
    return 1


if __name__ == "__main__":
    raise SystemExit(run_async(principal()))
