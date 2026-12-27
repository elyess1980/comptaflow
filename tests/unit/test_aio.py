"""Test de la boucle asyncio (preuve A-02 / A-04)."""

from __future__ import annotations

import asyncio
import sys

import pytest

from orchestration.aio import is_windows_safe_loop, make_loop, run_async


async def _loop_info() -> tuple[str, bool]:
    loop = asyncio.get_running_loop()
    return type(loop).__name__, is_windows_safe_loop(loop)


async def _boom() -> None:
    raise ValueError("erreur volontaire")


def test_run_async_returns_value() -> None:
    async def answer() -> int:
        return 42

    assert run_async(answer()) == 42


def test_loop_is_not_proactor_on_windows() -> None:
    name, safe = run_async(_loop_info())
    if sys.platform == "win32":
        proactor = getattr(asyncio, "ProactorEventLoop", None)
        assert proactor is None or name != proactor.__name__
        assert safe is True, f"boucle non compatible : {name}"


def test_loop_closes_after_run() -> None:
    loop = make_loop()
    loop.close()
    assert loop.is_closed()


def test_exception_propagates() -> None:
    with pytest.raises(ValueError, match="erreur volontaire"):
        run_async(_boom())
