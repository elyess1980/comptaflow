"""Point d'entree `python -m api`. Delegue a api.main.lancer (boucle compatible psycopg)."""

from __future__ import annotations

from api.main import lancer

if __name__ == "__main__":
    lancer()
