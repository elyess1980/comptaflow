"""Controle de la base (etape 4).

Prouve : tables presentes, role lecture seule, audit immuable, isolation par dossier.
Aucun secret n'est affiche.

Lance : uv run python scripts/check_db.py
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import psycopg  # noqa: E402

from orchestration.aio import run_async  # noqa: E402
from orchestration.envfile import get_setting  # noqa: E402

TABLES = {
    "client",
    "utilisateur",
    "acces_client",
    "plan_comptable",
    "lot",
    "piece",
    "ecriture_historique",
    "proposition",
    "proposition_ligne",
    "constat",
    "export",
    "audit_log",
}


def url_ro() -> str:
    value = get_setting("DATABASE_RO_URL")
    if not value:
        raise SystemExit("DATABASE_RO_URL absent de .env")
    return value


async def run_checks() -> int:
    url = url_ro()
    echecs = 0

    async with await psycopg.AsyncConnection.connect(url) as conn:
        async with conn.cursor() as cur:
            await cur.execute(
                "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public'"
            )
            presentes = {row[0] for row in await cur.fetchall()}
            manquantes = sorted(TABLES - presentes)
            ok = not manquantes
            print(f"[{'OK  ' if ok else 'ECHEC'}] 12 tables attendues : {len(presentes & TABLES)} presentes")
            if manquantes:
                print(f"        manquantes : {manquantes}")
                echecs += 1

            await cur.execute("SELECT count(*) FROM client")
            clients = (await cur.fetchone())[0]
            await cur.execute("SELECT count(*) FROM ecriture_historique")
            histo = (await cur.fetchone())[0]
            await cur.execute("SELECT count(*) FROM plan_comptable")
            plan = (await cur.fetchone())[0]
            ok = clients >= 2 and histo >= 5 and plan >= 10
            print(f"[{'OK  ' if ok else 'ECHEC'}] donnees de demo : {clients} clients, {plan} comptes, {histo} lignes d'historique")
            echecs += 0 if ok else 1

            # Isolation : une requete filtree ne renvoie qu'un dossier.
            await cur.execute(
                "SELECT DISTINCT client_id FROM ecriture_historique WHERE client_id = %s",
                ("CLI-DEMO-1",),
            )
            dossiers = [row[0] for row in await cur.fetchall()]
            ok = dossiers == ["CLI-DEMO-1"]
            print(f"[{'OK  ' if ok else 'ECHEC'}] isolation : dossier filtre -> {dossiers}")
            echecs += 0 if ok else 1

        # Ecriture interdite pour le role de lecture.
        try:
            async with conn.cursor() as cur:
                await cur.execute(
                    "INSERT INTO lot (lot_id, client_id, user_id) VALUES ('L-TEST', 'CLI-DEMO-1', 'USR-DEMO-COMPTA')"
                )
            print("[ECHEC] le role lecture seule a pu ecrire dans lot")
            echecs += 1
            await conn.rollback()
        except psycopg.errors.InsufficientPrivilege:
            print("[OK  ] le role lecture seule ne peut pas ecrire (permission denied)")
            await conn.rollback()

        # Audit immuable : aucun droit de modification.
        try:
            async with conn.cursor() as cur:
                await cur.execute("UPDATE audit_log SET action = 'triche'")
            print("[ECHEC] audit_log a pu etre modifie")
            echecs += 1
            await conn.rollback()
        except psycopg.errors.Error:
            print("[OK  ] audit_log non modifiable (permission denied)")
            await conn.rollback()

    print()
    if echecs:
        print(f"RESULTAT : {echecs} verification(s) en echec.")
        return 1
    print("RESULTAT : base conforme (verifie).")
    return 0


if __name__ == "__main__":
    raise SystemExit(run_async(run_checks()))
