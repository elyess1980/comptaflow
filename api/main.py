"""Point d'entree HTTP ComptaFlow (etape 7).

Lancement : uv run python -m api.main

`lancer()` impose une boucle asyncio compatible psycopg (SelectorEventLoop sous
Windows). Ne pas lancer avec `uvicorn api.main:app` sous Windows : uvicorn
prendrait la boucle Proactor et PostgreSQL async deviendrait indisponible.
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, AsyncIterator
from uuid import uuid4

import structlog
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from api.depot import Depot
from api.journal import JournalRequetesMiddleware, configurer_journal
from api.middleware.debit import LimiteurDebit
from api.routes import lots, pieces, webhooks
from api.schemas.request_models import SanteReponse
from governance.policies.loader import api as regles_api
from orchestration.checkpointer import ouvrir_checkpointer
from orchestration.envfile import get_setting
from orchestration.graph import build_graph


def _origines_cors() -> list[str]:
    """Lit les origines autorisees; aucune origine externe par defaut."""
    configured = get_setting("CORS_ORIGINS") or ""
    origins = [origin.strip() for origin in configured.split(",") if origin.strip()]
    if "*" in origins:
        raise ValueError("CORS_ORIGINS doit contenir des origines explicites, pas '*'")
    return origins


async def gestion_erreur_interne(request: Request, exc: Exception) -> JSONResponse:
    """Reponse 500 neutre : pas de trace technique, pas de donnee, un correlation_id."""
    correlation_id = getattr(request.state, "correlation_id", None) or uuid4().hex
    structlog.get_logger("comptaflow.api").error(
        "erreur_interne",
        correlation_id=correlation_id,
        type_erreur=type(exc).__name__,
    )
    return JSONResponse(
        status_code=500,
        content={"detail": "erreur interne", "correlation_id": correlation_id},
    )


def creer_app(
    depot: Any | None = None,
    graphe: Any | None = None,
    limite_debit: int | None = None,
    fichier_journal: Path | None = None,
) -> FastAPI:
    """Construit l'application FastAPI avec ses dependances."""
    configurer_journal(fichier_journal)
    regles = regles_api()
    env = (get_setting("APP_ENV") or "dev").strip().lower()

    @asynccontextmanager
    async def cycle_vie(application: FastAPI) -> AsyncIterator[None]:
        """En prod : ouvre le checkpointer Postgres chiffre, puis le referme."""
        if application.state.graphe is None:
            async with ouvrir_checkpointer() as checkpointer:
                application.state.graphe = build_graph(checkpointer=checkpointer)
                try:
                    yield
                finally:
                    application.state.graphe = None
        else:
            yield

    application = FastAPI(title="ComptaFlow", version="0.1.0", lifespan=cycle_vie)
    application.state.depot = depot or Depot()
    if graphe is not None:
        application.state.graphe = graphe
    elif env == "prod":
        application.state.graphe = None
    else:
        application.state.graphe = build_graph()
    application.state.limiteur = LimiteurDebit(
        limite_debit if limite_debit is not None else int(regles.get("rate_limit_par_minute", 60))
    )

    origins = _origines_cors()
    if origins:
        application.add_middleware(
            CORSMiddleware,
            allow_origins=origins,
            allow_credentials=True,
            allow_methods=["GET", "POST", "PATCH"],
            allow_headers=[
                "Content-Type",
                "Idempotency-Key",
                "X-API-Key",
                "X-Correlation-ID",
                "X-Webhook-Signature",
            ],
        )

    application.add_middleware(JournalRequetesMiddleware)
    application.add_exception_handler(Exception, gestion_erreur_interne)
    application.include_router(pieces.router)
    application.include_router(lots.router)
    application.include_router(webhooks.router)

    @application.get("/health", response_model=SanteReponse)
    async def health(request: Request) -> Any:
        base_ok = await request.app.state.depot.sante()
        env = (get_setting("APP_ENV") or "dev").strip().lower()
        if base_ok:
            return SanteReponse(status="ok", base="ok", env=env)
        return JSONResponse(
            status_code=503,
            content={"status": "degrade", "base": "indisponible", "env": env},
        )

    return application


app = creer_app()


def lancer(host: str | None = None, port: int | None = None) -> None:
    """Demarre le serveur sur la boucle de orchestration.aio (Selector sous Windows)."""
    import uvicorn

    from orchestration.aio import run_async

    host = host or get_setting("API_HOST") or "127.0.0.1"
    port = port or int(get_setting("API_PORT") or "8000")
    config = uvicorn.Config(
        app,
        host=host,
        port=port,
        log_level="info",
        access_log=False,
        loop="asyncio",
    )
    serveur = uvicorn.Server(config)
    run_async(serveur.serve())


if __name__ == "__main__":
    lancer()
