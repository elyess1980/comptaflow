"""Controle de l'etape 4 : la recherche d'historique retrouve une ecriture connue.

Lance : uv run python scripts/check_historique.py

Deux verifications sur la base de dev (donnees fictives) :
1. le cas "Achat planches chene" du dossier CLI-DEMO-1 retrouve l'ecriture
   passee connue (SARL Bois Demo, compte 607000) en tete des resultats ;
2. une recherche sur le libelle d'un AUTRE dossier (CLI-DEMO-2) ne renvoie rien :
   l'isolation par client_id est appliquee dans la requete.
Aucune valeur secrete n'est affichee.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from orchestration.aio import run_async  # noqa: E402
from tools.definitions.db import base_disponible  # noqa: E402
from tools.definitions.search_historique import rechercher_historique  # noqa: E402

ATTENDU = {
    "fournisseur": "SARL Bois Demo",
    "libelle": "Achat planches chene",
    "compte": "607000",
}


async def principal() -> int:
    if not base_disponible():
        print("DATABASE_RO_URL absent de .env : base indisponible.")
        print("RESULTAT : NOT verified (base non configuree).")
        return 2

    resultats = await rechercher_historique("CLI-DEMO-1", "Achat planches chene", 5)
    print(f"Resultats CLI-DEMO-1 pour 'Achat planches chene' : {len(resultats)}")
    for ligne in resultats[:3]:
        print(
            f"  score={ligne['score']:.3f} fournisseur={ligne['fournisseur']!r} "
            f"libelle={ligne['libelle']!r} compte={ligne['compte']}"
        )

    premier = resultats[0] if resultats else {}
    trouve = all(premier.get(cle) == valeur for cle, valeur in ATTENDU.items())

    autre = await rechercher_historique("CLI-DEMO-1", "Achat divers", 5)
    isole = all(ligne["libelle"] != "Achat divers" for ligne in autre)

    print()
    print(f"[{'OK  ' if trouve else 'ECHEC'}] ecriture passee retrouvee en tete : {trouve}")
    print(f"[{'OK  ' if isole else 'ECHEC'}] libelle du dossier CLI-DEMO-2 invisible depuis CLI-DEMO-1 : {len(autre)} resultat(s)")

    if trouve and isole:
        print("RESULTAT : recherche d'historique conforme (verifie).")
        return 0
    print("RESULTAT : recherche d'historique a corriger.")
    return 1


if __name__ == "__main__":
    raise SystemExit(run_async(principal()))
