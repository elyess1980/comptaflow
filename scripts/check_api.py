"""Controle live de l'etape 7 : API, cles, idempotence, export, logs sans PII.

Lance : uv run python scripts/check_api.py

Le script utilise la vraie application, la vraie base de dev et les vraies cles
lues dans .env (aucune cle n'est affichee). Il envoie des requetes HTTP en
memoire (ASGI), puis verifie logs/api.log :
- aucun e-mail, aucun IBAN dans les logs ;
- un seul correlation_id de bout en bout pour un lot.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import httpx  # noqa: E402

from api.journal import FICHIER_JOURNAL  # noqa: E402
from api.main import creer_app  # noqa: E402
from orchestration.aio import run_async  # noqa: E402
from orchestration.envfile import get_setting  # noqa: E402

PIECE_DEMO = (
    "fournisseur;date;montant_ht;montant_tva;montant_ttc;numero\n"
    "SARL Bois Demo;2026-11-20;100.00;20.00;120.00;F-2026-777\n"
).encode("utf-8")


def _cle(nom: str) -> str:
    valeur = (get_setting(nom) or "").strip()
    if not valeur:
        raise SystemExit(f"{nom} absent de .env : configure la cle avant le controle")
    return valeur


async def principal() -> int:
    user_key = _cle("USER_KEY")
    reviewer_key = _cle("REVIEWER_KEY")
    app = creer_app()
    reussis = 0
    total = 0

    def point(nom: str, ok: bool, detail: str = "") -> None:
        nonlocal reussis, total
        total += 1
        reussis += int(ok)
        print(f"[{'OK  ' if ok else 'ECHEC'}] {nom}" + (f" : {detail}" if detail else ""))

    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1") as client:
        reponse = await client.get("/health")
        point(
            "GET /health",
            reponse.status_code == 200 and reponse.json().get("base") == "ok",
            f"HTTP {reponse.status_code} base={reponse.json().get('base')}",
        )

        reponse = await client.get("/lots/LOT-INEXISTANT")
        point("sans cle = 401", reponse.status_code == 401, f"HTTP {reponse.status_code}")

        reponse = await client.get(
            "/lots/LOT-INEXISTANT", headers={"X-API-Key": user_key + "x"}
        )
        point("mauvaise cle = 401", reponse.status_code == 401, f"HTTP {reponse.status_code}")

        cle_idem = f"check-{uuid4().hex[:16]}"
        fichiers = [("fichiers", ("facture-demo.csv", PIECE_DEMO, "text/csv"))]
        entetes_user = {"X-API-Key": user_key, "Idempotency-Key": cle_idem}
        reponse = await client.post(
            "/pieces/upload",
            headers=entetes_user,
            data={"client_id": "CLI-DEMO-1"},
            files=fichiers,
        )
        corps = reponse.json()
        lot_id = corps.get("lot_id", "")
        correlation_id = reponse.headers.get("X-Correlation-ID", "")
        point(
            "upload avec cle comptable",
            reponse.status_code == 201 and len(corps.get("ecritures", [])) == 1,
            f"HTTP {reponse.status_code} lot={lot_id} ecritures={len(corps.get('ecritures', []))}",
        )

        reponse2 = await client.post(
            "/pieces/upload",
            headers=entetes_user,
            data={"client_id": "CLI-DEMO-1"},
            files=[("fichiers", ("facture-demo.csv", PIECE_DEMO, "text/csv"))],
        )
        point(
            "rejeu meme Idempotency-Key = meme lot",
            reponse2.status_code == 200 and reponse2.json().get("lot_id") == lot_id,
            f"HTTP {reponse2.status_code} meme_lot={reponse2.json().get('lot_id') == lot_id}",
        )

        reponse = await client.post(
            f"/lots/{lot_id}/approve", headers={"X-API-Key": user_key}, json={}
        )
        point(
            "cle comptable ne peut pas approuver = 403",
            reponse.status_code == 403,
            f"HTTP {reponse.status_code}",
        )

        reponse = await client.post(
            f"/lots/{lot_id}/export",
            headers={"X-API-Key": reviewer_key, "Idempotency-Key": f"exp-{uuid4().hex[:12]}"},
        )
        point(
            "export sans approbation = 409",
            reponse.status_code == 409,
            f"HTTP {reponse.status_code}",
        )

        reponse = await client.post(
            f"/lots/{lot_id}/approve", headers={"X-API-Key": reviewer_key}, json={}
        )
        point(
            "approbation par le relecteur",
            reponse.status_code == 200 and reponse.json().get("propositions_approuvees") == 1,
            f"HTTP {reponse.status_code}",
        )

        cle_export = f"exp-{uuid4().hex[:16]}"
        reponse = await client.post(
            f"/lots/{lot_id}/export",
            headers={"X-API-Key": reviewer_key, "Idempotency-Key": cle_export},
        )
        empreinte = reponse.headers.get("X-Empreinte-SHA256", "")
        point(
            "export CSV apres approbation",
            reponse.status_code == 200
            and reponse.text.startswith("piece_id,journal")
            and len(empreinte) == 64,
            f"HTTP {reponse.status_code} lignes={max(0, reponse.text.count(chr(10)) - 1)} sha256={len(empreinte)} car.",
        )

        reponse = await client.post(
            f"/lots/{lot_id}/export",
            headers={"X-API-Key": reviewer_key, "Idempotency-Key": cle_export},
        )
        point("rejeu export = 409", reponse.status_code == 409, f"HTTP {reponse.status_code}")

    # Controle des logs reels ecrits pendant ce scenario.
    lignes_log: list[dict] = []
    if FICHIER_JOURNAL.exists():
        for ligne in FICHIER_JOURNAL.read_text(encoding="utf-8").splitlines():
            try:
                lignes_log.append(json.loads(ligne))
            except json.JSONDecodeError:
                continue
    texte_logs = FICHIER_JOURNAL.read_text(encoding="utf-8") if FICHIER_JOURNAL.exists() else ""
    point(
        "logs : aucun e-mail ni IBAN",
        "@" not in texte_logs and "iban" not in texte_logs.lower(),
        f"{len(lignes_log)} lignes JSON dans logs/api.log",
    )
    du_lot = [l for l in lignes_log if l.get("correlation_id") == correlation_id]
    point(
        "correlation_id de bout en bout dans les logs",
        len(du_lot) >= 3 and all(l.get("correlation_id") == correlation_id for l in du_lot),
        f"{len(du_lot)} lignes portent le meme correlation_id",
    )
    ids_bruts = any(lot_id and lot_id in json.dumps(l, ensure_ascii=False) for l in lignes_log)
    point(
        "IDs haches dans les logs",
        not ids_bruts,
        "le lot_id brut n'apparait dans aucune ligne",
    )
    cles_fuites = user_key in texte_logs or reviewer_key in texte_logs
    point("aucune cle API dans les logs", not cles_fuites)

    print()
    print(f"Points reussis : {reussis}/{total}")
    if reussis == total:
        print("RESULTAT : API conforme (verifie).")
        return 0
    print("RESULTAT : au moins un point a corriger.")
    return 1


if __name__ == "__main__":
    raise SystemExit(run_async(principal()))
