"""Points de controle du graphe.

- dev : MemorySaver, en memoire, remis a zero a chaque redemarrage.
- prod : Postgres (AsyncPostgresSaver), etat chiffre en AES-256-GCM avec
  LANGGRAPH_AES_KEY (32 caracteres exactement).

En prod, une cle absente, trop courte ou trop longue leve une erreur explicite :
on ne demarre pas avec un chiffrement faible. La cle n'est jamais journalisee.

Chiffrement complet : le checkpointer standard de LangGraph garde les valeurs
simples (texte, nombre, booleen) en clair dans la colonne JSONB `checkpoints`.
`CheckpointerChiffre` deplace TOUTES les valeurs de canaux dans `checkpoint_blobs`,
chiffrees par EncryptedSerializer. La colonne `checkpoints` ne garde que des
identifiants de version et des metadonnees techniques.
"""

from __future__ import annotations

import asyncio
import os
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator

from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.base import (
    BaseCheckpointSaver,
    ChannelVersions,
    Checkpoint,
    CheckpointMetadata,
    get_serializable_checkpoint_metadata,
)
from langgraph.checkpoint.memory import MemorySaver
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from langgraph.checkpoint.serde.encrypted import EncryptedSerializer
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from langgraph.checkpoint.serde.types import _DeltaSnapshot
from psycopg.types.json import Jsonb

from orchestration.envfile import get_setting

LONGUEUR_CLE_AES = 32
NOM_CHIFFREMENT = "aesgcm"


class ConfigurationManquante(Exception):
    """La configuration de production est incomplete : arret explicite."""


def verifier_cle_aes(cle: str | None) -> str:
    """La cle doit faire 32 caracteres. Sinon, refus."""
    if not cle:
        raise ConfigurationManquante(
            "LANGGRAPH_AES_KEY absente : le checkpointer Postgres exige une cle de "
            f"{LONGUEUR_CLE_AES} caracteres"
        )
    if len(cle) != LONGUEUR_CLE_AES:
        raise ConfigurationManquante(
            f"LANGGRAPH_AES_KEY fait {len(cle)} caracteres, il en faut {LONGUEUR_CLE_AES}"
        )
    return cle


class ChiffreAesGcm:
    """Chiffrement AES-256-GCM des points de controle (nonce aleatoire de 12 octets)."""

    def __init__(self, cle: str) -> None:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM

        cle_valide = verifier_cle_aes(cle)
        self._aes = AESGCM(cle_valide.encode("utf-8"))

    def encrypt(self, clair: bytes) -> tuple[str, bytes]:
        nonce = os.urandom(12)
        return NOM_CHIFFREMENT, nonce + self._aes.encrypt(nonce, clair, None)

    def decrypt(self, nom_chiffrement: str, donnees: bytes) -> bytes:
        if nom_chiffrement != NOM_CHIFFREMENT:
            raise ValueError(f"chiffrement inconnu : {nom_chiffrement}")
        if len(donnees) <= 12:
            raise ValueError("bloc chiffre trop court")
        return self._aes.decrypt(donnees[:12], donnees[12:], None)


def creer_serde_chiffre(cle: str | None) -> EncryptedSerializer:
    """Serialiseur LangGraph qui chiffre chaque valeur avant ecriture en base."""
    cle_valide = verifier_cle_aes(cle)
    return EncryptedSerializer(ChiffreAesGcm(cle_valide), JsonPlusSerializer())


class CheckpointerChiffre(AsyncPostgresSaver):
    """AsyncPostgresSaver qui chiffre toutes les valeurs, meme les valeurs simples.

    Reprend la logique de AsyncPostgresSaver.aput (langgraph-checkpoint-postgres
    3.3.0) sans la mise en clair des chaines, nombres et booleens dans la colonne
    JSONB `checkpoints` : chaque valeur part dans `checkpoint_blobs`, chiffree.
    """

    async def aput(
        self,
        config: RunnableConfig,
        checkpoint: Checkpoint,
        metadata: CheckpointMetadata,
        new_versions: ChannelVersions,
    ) -> RunnableConfig:
        configurable = config["configurable"].copy()
        thread_id = configurable.pop("thread_id")
        checkpoint_ns = configurable.pop("checkpoint_ns")
        checkpoint_id = configurable.pop("checkpoint_id", None)

        copie = checkpoint.copy()
        copie["channel_values"] = copie["channel_values"].copy()
        next_config: RunnableConfig = {
            "configurable": {
                "thread_id": thread_id,
                "checkpoint_ns": checkpoint_ns,
                "checkpoint_id": checkpoint["id"],
            }
        }

        blobs: dict[str, Any] = {}
        versions: ChannelVersions = {}
        for cle, valeur in checkpoint["channel_values"].items():
            if isinstance(valeur, _DeltaSnapshot):
                blobs[cle] = copie["channel_values"].pop(cle)
                copie["channel_values"][cle] = True
                if cle in new_versions:
                    versions[cle] = new_versions[cle]
            else:
                blobs[cle] = copie["channel_values"].pop(cle)
                version = new_versions.get(cle) or copie["channel_versions"].get(cle)
                if version:
                    versions[cle] = version

        async with self._cursor(pipeline=True) as cur:
            if versions:
                await cur.executemany(
                    self.UPSERT_CHECKPOINT_BLOBS_SQL,
                    await asyncio.to_thread(
                        self._dump_blobs,
                        thread_id,
                        checkpoint_ns,
                        blobs,
                        versions,
                    ),
                )
            await cur.execute(
                self.UPSERT_CHECKPOINTS_SQL,
                (
                    thread_id,
                    checkpoint_ns,
                    checkpoint["id"],
                    checkpoint_id,
                    Jsonb(copie),
                    Jsonb(get_serializable_checkpoint_metadata(config, metadata)),
                ),
            )
        return next_config


def _environnement(environnement: str | None) -> str:
    return (environnement or get_setting("APP_ENV") or "dev").strip().lower()


def get_checkpointer(environnement: str | None = None) -> BaseCheckpointSaver:
    """MemorySaver en dev. En prod, exige la cle AES (la connexion passe par ouvrir_checkpointer)."""
    env = _environnement(environnement)
    if env != "prod":
        return MemorySaver()
    verifier_cle_aes(get_setting("LANGGRAPH_AES_KEY"))
    raise ConfigurationManquante(
        "en prod, utiliser ouvrir_checkpointer() : le checkpointer Postgres a besoin "
        "d'une connexion asynchrone"
    )


@asynccontextmanager
async def ouvrir_checkpointer(
    environnement: str | None = None,
    *,
    cle: str | None = None,
    url: str | None = None,
) -> AsyncIterator[BaseCheckpointSaver]:
    """Ouvre le checkpointer : MemorySaver en dev, Postgres chiffre en prod.

    Les tables `checkpoint*` sont creees par les migrations SQL (db/init/05 et
    db/migrations/003) : le role applicatif n'a pas besoin du droit CREATE.
    """
    env = _environnement(environnement)
    if env != "prod":
        yield MemorySaver()
        return

    cle_valide = verifier_cle_aes(cle if cle is not None else get_setting("LANGGRAPH_AES_KEY"))
    connexion = url or get_setting("DATABASE_URL")
    if not connexion:
        raise ConfigurationManquante(
            "DATABASE_URL absente : le checkpointer Postgres ne peut pas se connecter"
        )
    serde = creer_serde_chiffre(cle_valide)
    async with CheckpointerChiffre.from_conn_string(connexion, serde=serde) as checkpointer:
        yield checkpointer


def resume_checkpointer(checkpointer: Any) -> str:
    """Nom court et sans secret du checkpointer, pour les logs de demarrage."""
    return type(checkpointer).__name__
