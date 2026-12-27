"""Acces base pour l'API.

- Ecritures : role applicatif `comptaflow_app` (INSERT cible, UPDATE limite a statut).
- Lectures de controle (acces_client, sante) : role lecture seule `comptaflow_ro`.
- Tout le SQL est parametre. Aucun secret n'est journalise ici.
"""

from __future__ import annotations

import json
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator

import psycopg

from orchestration.envfile import get_setting
from orchestration.schemas import EcritureProposee, PieceExtraite, RapportRisque
from tools.definitions.db import ErreurBase, connexion_ro


class ConflitExport(Exception):
    """Export deja enregistre : meme lot ou meme cle d'idempotence."""


@asynccontextmanager
async def connexion_app() -> AsyncIterator[psycopg.AsyncConnection]:
    url = get_setting("DATABASE_URL")
    if not url:
        raise ErreurBase("DATABASE_URL absent de .env")
    try:
        conn = await psycopg.AsyncConnection.connect(url)
    except psycopg.OperationalError as erreur:
        raise ErreurBase(f"base injoignable : {type(erreur).__name__}") from erreur
    try:
        yield conn
    finally:
        await conn.close()


class Depot:
    """Operations base de l'API."""

    # --- lectures de controle (role lecture seule) ---

    async def sante(self) -> bool:
        try:
            async with connexion_ro() as conn:
                async with conn.cursor() as cur:
                    await cur.execute("SELECT 1")
                    return (await cur.fetchone()) is not None
        except Exception:  # noqa: BLE001 - la sante renvoie seulement disponible ou non
            return False

    async def client_autorise(self, user_id: str, client_id: str) -> bool:
        async with connexion_ro() as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    "SELECT 1 FROM acces_client WHERE user_id = %s AND client_id = %s",
                    (user_id, client_id),
                )
                return await cur.fetchone() is not None

    # --- ecritures (role applicatif) ---

    async def creer_lot(self, lot_id: str, client_id: str, user_id: str) -> None:
        async with connexion_app() as conn:
            async with conn.transaction():
                async with conn.cursor() as cur:
                    await cur.execute(
                        "INSERT INTO lot (lot_id, client_id, user_id, statut) "
                        "VALUES (%s, %s, %s, 'running')",
                        (lot_id, client_id, user_id),
                    )

    async def maj_statut_lot(self, lot_id: str, statut: str) -> None:
        async with connexion_app() as conn:
            async with conn.transaction():
                async with conn.cursor() as cur:
                    await cur.execute(
                        "UPDATE lot SET statut = %s WHERE lot_id = %s",
                        (statut, lot_id),
                    )

    async def enregistrer_piece(
        self,
        lot_id: str,
        client_id: str,
        piece: PieceExtraite,
        nom_fichier: str,
        statut: str,
    ) -> None:
        async with connexion_app() as conn:
            async with conn.transaction():
                async with conn.cursor() as cur:
                    await cur.execute(
                        """INSERT INTO piece
                           (piece_id, lot_id, client_id, nom_fichier, type, fournisseur,
                            date_piece, devise, montant_ht, montant_tva, montant_ttc,
                            confidence, non_lisible, statut)
                           VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                        (
                            piece.piece_id,
                            lot_id,
                            client_id,
                            nom_fichier[:200],
                            piece.type.value,
                            piece.fournisseur,
                            piece.date_piece,
                            piece.devise,
                            piece.montant_ht,
                            piece.montant_tva,
                            piece.montant_ttc,
                            piece.confidence,
                            piece.non_lisible,
                            statut,
                        ),
                    )

    async def enregistrer_propositions(
        self,
        lot_id: str,
        client_id: str,
        ecritures: list[EcritureProposee],
        statuts: dict[str, str],
        rapports: list[RapportRisque],
    ) -> None:
        """Ecrit propositions, lignes et constats dans une seule transaction."""
        async with connexion_app() as conn:
            async with conn.transaction():
                async with conn.cursor() as cur:
                    for ecriture in ecritures:
                        await cur.execute(
                            """INSERT INTO proposition
                               (lot_id, client_id, piece_id, journal, date_ecriture, code_tva,
                                confidence, justification, source_refs, statut_validation)
                               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s)
                               RETURNING proposition_id""",
                            (
                                lot_id,
                                client_id,
                                ecriture.piece_id,
                                ecriture.journal,
                                ecriture.date_ecriture,
                                ecriture.code_tva or None,
                                ecriture.confidence,
                                ecriture.justification,
                                json.dumps(ecriture.source_refs),
                                statuts.get(ecriture.piece_id, "a_valider"),
                            ),
                        )
                        proposition_id = (await cur.fetchone())[0]
                        for ligne in ecriture.lignes:
                            await cur.execute(
                                """INSERT INTO proposition_ligne
                                   (proposition_id, compte, libelle, debit, credit)
                                   VALUES (%s, %s, %s, %s, %s)""",
                                (
                                    proposition_id,
                                    ligne.compte,
                                    ligne.libelle,
                                    ligne.debit,
                                    ligne.credit,
                                ),
                            )
                    for rapport in rapports:
                        for constat in rapport.constats:
                            await cur.execute(
                                """INSERT INTO constat (piece_id, code, severite, preuve)
                                   VALUES (%s, %s, %s, %s)""",
                                (
                                    rapport.piece_id,
                                    constat.code,
                                    constat.severite.value,
                                    constat.preuve,
                                ),
                            )

    async def approuver_lot(self, lot_id: str, user_id: str) -> int:
        """Passe les propositions en attente a 'approuve'. Renvoie le nombre modifie."""
        async with connexion_app() as conn:
            async with conn.transaction():
                async with conn.cursor() as cur:
                    await cur.execute(
                        """UPDATE proposition
                           SET statut_validation = 'approuve', corrige_par = %s
                           WHERE lot_id = %s AND statut_validation IN ('auto', 'a_valider')
                           RETURNING proposition_id""",
                        (user_id, lot_id),
                    )
                    ids = await cur.fetchall()
                    if ids:
                        await cur.execute(
                            "UPDATE lot SET statut = 'done' WHERE lot_id = %s",
                            (lot_id,),
                        )
                    return len(ids)

    async def corriger_proposition(
        self,
        lot_id: str,
        piece_id: str,
        ecriture: EcritureProposee,
        user_id: str,
    ) -> int:
        """Remplace les lignes d'une proposition et marque la correction (H-10)."""
        async with connexion_app() as conn:
            async with conn.transaction():
                async with conn.cursor() as cur:
                    await cur.execute(
                        "SELECT proposition_id FROM proposition WHERE lot_id = %s AND piece_id = %s",
                        (lot_id, piece_id),
                    )
                    ligne = await cur.fetchone()
                    if ligne is None:
                        return 0
                    proposition_id = ligne[0]
                    await cur.execute(
                        "DELETE FROM proposition_ligne WHERE proposition_id = %s",
                        (proposition_id,),
                    )
                    for item in ecriture.lignes:
                        await cur.execute(
                            """INSERT INTO proposition_ligne
                               (proposition_id, compte, libelle, debit, credit)
                               VALUES (%s, %s, %s, %s, %s)""",
                            (proposition_id, item.compte, item.libelle, item.debit, item.credit),
                        )
                    await cur.execute(
                        """UPDATE proposition
                           SET journal = %s, date_ecriture = %s, code_tva = %s,
                               confidence = %s, justification = %s, source_refs = %s::jsonb,
                               statut_validation = 'a_valider', corrige_par = %s,
                               statut_correction = 'corrigee'
                           WHERE proposition_id = %s""",
                        (
                            ecriture.journal,
                            ecriture.date_ecriture,
                            ecriture.code_tva or None,
                            ecriture.confidence,
                            ecriture.justification,
                            json.dumps(ecriture.source_refs),
                            user_id,
                            proposition_id,
                        ),
                    )
                    await cur.execute(
                        "UPDATE lot SET statut = 'en_attente_validation' WHERE lot_id = %s",
                        (lot_id,),
                    )
                    return 1

    async def enregistrer_webhook(
        self,
        cle_idempotence: str,
        evenement: str,
        client_id: str,
        lot_id: str,
        correlation_id: str,
    ) -> bool:
        """Enregistre l'evenement une seule fois. Renvoie False si la cle existe deja."""
        async with connexion_app() as conn:
            async with conn.transaction():
                async with conn.cursor() as cur:
                    await cur.execute(
                        """INSERT INTO webhook_event
                           (idempotency_key, evenement, client_id, lot_id, correlation_id)
                           VALUES (%s, %s, %s, %s, %s)
                           ON CONFLICT (idempotency_key) DO NOTHING
                           RETURNING idempotency_key""",
                        (cle_idempotence, evenement, client_id, lot_id, correlation_id),
                    )
                    return await cur.fetchone() is not None

    async def lire_webhook(self, cle_idempotence: str) -> dict[str, Any] | None:
        async with connexion_app() as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    """SELECT evenement, client_id, lot_id
                       FROM webhook_event WHERE idempotency_key = %s""",
                    (cle_idempotence,),
                )
                ligne = await cur.fetchone()
                if ligne is None:
                    return None
                return {"evenement": ligne[0], "client_id": ligne[1], "lot_id": ligne[2]}

    async def export_existe(self, cle_idempotence: str) -> bool:
        async with connexion_app() as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    "SELECT 1 FROM export WHERE idempotency_key = %s",
                    (cle_idempotence,),
                )
                return await cur.fetchone() is not None

    async def enregistrer_export(
        self,
        lot_id: str,
        cle_idempotence: str,
        empreinte_sha256: str,
        approuve_par: str,
    ) -> None:
        try:
            async with connexion_app() as conn:
                async with conn.transaction():
                    async with conn.cursor() as cur:
                        await cur.execute(
                            """INSERT INTO export
                               (lot_id, idempotency_key, empreinte_sha256, approuve_par)
                               VALUES (%s, %s, %s, %s)""",
                            (lot_id, cle_idempotence, empreinte_sha256, approuve_par),
                        )
        except psycopg.errors.UniqueViolation as erreur:
            raise ConflitExport("export deja enregistre") from erreur

    async def audit(
        self,
        user_id: str,
        client_id: str,
        action: str,
        objet: str,
        detail: dict[str, Any],
    ) -> None:
        async with connexion_app() as conn:
            async with conn.transaction():
                async with conn.cursor() as cur:
                    await cur.execute(
                        """INSERT INTO audit_log (user_id, client_id, action, objet, detail)
                           VALUES (%s, %s, %s, %s, %s::jsonb)""",
                        (
                            user_id,
                            client_id,
                            action,
                            objet,
                            json.dumps(detail, default=str),
                        ),
                    )

    # --- lectures applicatives ---

    async def lire_lot(self, lot_id: str) -> dict[str, Any] | None:
        """Lit un lot complet (pieces, ecritures, constats), ou None s'il n'existe pas."""
        async with connexion_app() as conn:
            async with conn.cursor() as cur:
                await cur.execute(
                    "SELECT lot_id, client_id, user_id, statut FROM lot WHERE lot_id = %s",
                    (lot_id,),
                )
                ligne = await cur.fetchone()
                if ligne is None:
                    return None
                lot_id_, client_id, user_id, statut = ligne

                await cur.execute(
                    """SELECT piece_id, type, fournisseur, date_piece, montant_ht,
                              montant_tva, montant_ttc, confidence, non_lisible, statut
                       FROM piece WHERE lot_id = %s ORDER BY piece_id""",
                    (lot_id_,),
                )
                pieces = [
                    {
                        "piece_id": pid,
                        "type": type_,
                        "fournisseur": fournisseur,
                        "date_piece": date_piece,
                        "montant_ht": ht,
                        "montant_tva": tva,
                        "montant_ttc": ttc,
                        "confidence": float(conf),
                        "non_lisible": bool(non_lisible),
                        "statut": statut_piece,
                    }
                    for pid, type_, fournisseur, date_piece, ht, tva, ttc, conf, non_lisible, statut_piece in await cur.fetchall()
                ]

                await cur.execute(
                    """SELECT proposition_id, piece_id, journal, date_ecriture, code_tva,
                              confidence, justification, source_refs, statut_validation,
                              statut_correction
                       FROM proposition WHERE lot_id = %s ORDER BY proposition_id""",
                    (lot_id_,),
                )
                propositions = await cur.fetchall()
                ids = [p[0] for p in propositions]
                lignes_par_prop: dict[int, list[dict[str, Any]]] = {}
                if ids:
                    await cur.execute(
                        """SELECT proposition_id, compte, libelle, debit, credit
                           FROM proposition_ligne WHERE proposition_id = ANY(%s)
                           ORDER BY ligne_id""",
                        (ids,),
                    )
                    for pid, compte, libelle, debit, credit in await cur.fetchall():
                        lignes_par_prop.setdefault(pid, []).append(
                            {
                                "compte": compte,
                                "libelle": libelle,
                                "debit": debit,
                                "credit": credit,
                            }
                        )
                ecritures = [
                    {
                        "piece_id": piece_id,
                        "journal": journal,
                        "date_ecriture": date_ecriture,
                        "lignes": lignes_par_prop.get(prop_id, []),
                        "code_tva": code_tva or "",
                        "confidence": float(conf),
                        "justification": justification,
                        "source_refs": list(source_refs or []),
                        "statut_validation": statut_prop,
                        "statut_correction": statut_correction or "non_corrigee",
                    }
                    for prop_id, piece_id, journal, date_ecriture, code_tva, conf, justification, source_refs, statut_prop, statut_correction in propositions
                ]

                await cur.execute(
                    """SELECT c.piece_id, c.code, c.severite, c.preuve
                       FROM constat c
                       JOIN piece p ON p.piece_id = c.piece_id
                       WHERE p.lot_id = %s
                       ORDER BY c.constat_id""",
                    (lot_id_,),
                )
                constats = [
                    {
                        "piece_id": piece_id,
                        "code": code,
                        "severite": severite,
                        "preuve": preuve,
                    }
                    for piece_id, code, severite, preuve in await cur.fetchall()
                ]

        return {
            "lot_id": lot_id_,
            "client_id": client_id,
            "user_id": user_id,
            "statut": statut,
            "pieces": pieces,
            "ecritures": ecritures,
            "constats": constats,
        }
