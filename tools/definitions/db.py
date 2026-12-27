"""Connexion en lecture seule pour les outils. Tout SQL est parametre."""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import AsyncIterator

import psycopg

from orchestration.envfile import get_setting


class ErreurBase(Exception):
    """La base n'est pas joignable ou la configuration manque."""


def url_ro() -> str:
    valeur = get_setting("DATABASE_RO_URL")
    if not valeur:
        raise ErreurBase("DATABASE_RO_URL absent de .env")
    return valeur


def base_disponible() -> bool:
    """Vrai si DATABASE_RO_URL existe (utile pour sauter des tests)."""
    return bool(get_setting("DATABASE_RO_URL"))


@asynccontextmanager
async def connexion_ro() -> AsyncIterator[psycopg.AsyncConnection]:
    try:
        conn = await psycopg.AsyncConnection.connect(url_ro())
    except psycopg.OperationalError as erreur:
        raise ErreurBase(f"base injoignable : {type(erreur).__name__}") from erreur
    try:
        yield conn
    finally:
        await conn.close()
