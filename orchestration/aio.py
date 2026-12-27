"""Boucle asyncio compatible Windows.

Sous Windows, la boucle ProactorEventLoop casse psycopg async.
Tous les points d'entree (api, scripts, evals, ingestion) passent par run_async.
"""

from __future__ import annotations

import asyncio
import sys
from collections.abc import Coroutine
from typing import Any, TypeVar

T = TypeVar("T")


def make_loop() -> asyncio.AbstractEventLoop:
    """Construit la boucle adaptee au systeme."""
    if sys.platform == "win32":
        return asyncio.SelectorEventLoop()
    return asyncio.new_event_loop()


def is_windows_safe_loop(loop: asyncio.AbstractEventLoop) -> bool:
    """Vrai si la boucle est compatible avec psycopg async.

    On teste le comportement, pas le nom prive de la classe
    (_WindowsSelectorEventLoop selon la version de Python).
    """
    proactor = getattr(asyncio, "ProactorEventLoop", None)
    if proactor is not None and isinstance(loop, proactor):
        return False
    if isinstance(loop, asyncio.SelectorEventLoop):
        return True
    return type(loop).__name__.endswith("SelectorEventLoop")


def run_async(coro: Coroutine[Any, Any, T]) -> T:
    """Execute une coroutine, puis ferme proprement la boucle et les generateurs."""
    loop = make_loop()
    try:
        asyncio.set_event_loop(loop)
        return loop.run_until_complete(coro)
    finally:
        try:
            loop.run_until_complete(loop.shutdown_asyncgens())
        finally:
            asyncio.set_event_loop(None)
            loop.close()
