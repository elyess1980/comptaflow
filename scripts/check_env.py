"""Controle de l'environnement local (etape 1).

Ne montre aucun secret. Sort avec le code 1 si une verification echoue.
Lance : uv run python scripts/check_env.py
"""

from __future__ import annotations

import asyncio
import platform
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from orchestration.aio import is_windows_safe_loop, run_async  # noqa: E402
from orchestration.envfile import parse_env_file  # noqa: E402

checks: list[tuple[str, bool, str]] = []


def record(name: str, ok: bool, detail: str) -> None:
    checks.append((name, ok, detail))


async def loop_probe() -> tuple[str, bool]:
    loop = asyncio.get_running_loop()
    return type(loop).__name__, is_windows_safe_loop(loop)


def check_python() -> None:
    version = platform.python_version()
    ok = sys.version_info[:2] == (3, 12)
    record("Python 3.12", ok, f"version detectee {version}")


def check_aio() -> None:
    try:
        name, safe = run_async(loop_probe())
        record(
            "run_async compatible psycopg async",
            safe,
            f"boucle {name}, compatible = {safe}",
        )
    except Exception as exc:  # noqa: BLE001
        record("run_async compatible psycopg async", False, f"erreur {type(exc).__name__}")


def check_packages() -> None:
    for module, label in (
        ("pydantic", "pydantic"),
        ("httpx", "httpx"),
        ("structlog", "structlog"),
    ):
        try:
            mod = __import__(module)
            record(f"paquet {label}", True, f"version {getattr(mod, '__version__', '?')}")
        except Exception:  # noqa: BLE001
            record(f"paquet {label}", False, "absent")


def check_env_files() -> None:
    example = ROOT / ".env.example"
    record(".env.example present", example.exists(), str(example.relative_to(ROOT)))

    env = ROOT / ".env"
    if not env.exists():
        record(".env present", True, "absent pour l'instant (avertissement, pas bloquant)")
    else:
        values = parse_env_file(env)
        filled = sorted(k for k, v in values.items() if v)
        record(".env present", True, f"{len(filled)} cle(s) remplie(s)")

    gitignore_path = ROOT / ".gitignore"
    gitignore = gitignore_path.read_text(encoding="utf-8") if gitignore_path.exists() else ""
    covered = any(line.strip() == ".env" for line in gitignore.splitlines())
    record(".env ignore par git", covered, ".gitignore dans le projet")


def check_no_secret_leak() -> None:
    env = ROOT / ".env"
    suspects = []
    if env.exists():
        for key, value in parse_env_file(env).items():
            if value and key.endswith("_KEY") and len(value) < 8:
                suspects.append(key)
    record("aucun secret trop court", not suspects, f"champs suspects {suspects}" if suspects else "aucun")


def main() -> int:
    print("== Controle de l'environnement ComptaFlow ==")
    check_python()
    check_aio()
    check_packages()
    check_env_files()
    check_no_secret_leak()

    failures = 0
    for name, ok, detail in checks:
        print(f"[{'OK  ' if ok else 'ECHEC'}] {name} : {detail}")
        if not ok:
            failures += 1

    print()
    if failures:
        print(f"RESULTAT : {failures} verification(s) en echec.")
        print("Corrige les lignes ECHEC avant de continuer.")
        return 1
    print(f"RESULTAT : {len(checks)} verifications OK.")
    return 0


if __name__ == "__main__":
    raise SystemExit(run_async(asyncio.to_thread(main)))
