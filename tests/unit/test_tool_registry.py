"""C-07 : liste blanche d'outils et arguments stricts."""

from __future__ import annotations

import pytest
from pydantic import Field

from governance.guardrails.safety import GuardrailError
from governance.policies.loader import outils_autorises
from orchestration.schemas import StrictModel
from tools.registry import (
    ContexteOutil,
    ErreurArgumentsInvalides,
    OutilSpec,
    appeler,
    enregistrer,
    lister_outils,
    schemas_pour_llm,
)

CTX = ContexteOutil(user_id="USR-DEMO-COMPTA", client_id="CLI-DEMO-1")


def test_les_cinq_outils_du_yaml_sont_charges() -> None:
    assert lister_outils() == sorted(outils_autorises())


def test_outil_inconnu_refuse_avec_erreur_typee() -> None:
    with pytest.raises(GuardrailError) as capture:
        import asyncio

        asyncio.run(appeler("supprimer_base", {}, CTX))
    assert "OUTIL_NON_AUTORISE" in str(capture.value)


def test_schemas_exposes_au_modele_sans_identifiants() -> None:
    schemas = schemas_pour_llm()
    assert len(schemas) == 5
    for schema in schemas:
        proprietes = schema["parameters"].get("properties", {})
        assert "user_id" not in proprietes
        assert "client_id" not in proprietes
        assert "approbateur" not in proprietes


def test_champ_inconnu_dans_les_arguments_refuse() -> None:
    import asyncio

    with pytest.raises(ErreurArgumentsInvalides):
        asyncio.run(appeler("parse_piece", {"chemin": "x.csv", "piece_id": "P1", "injecte": 1}, CTX))


def test_enregistrement_hors_liste_blanche_refuse() -> None:
    class Args(StrictModel):
        valeur: int = Field(ge=0)

    with pytest.raises(ValueError, match="rules.yaml"):
        enregistrer(
            OutilSpec(
                nom="outil_pirate",
                description="ne doit jamais exister",
                args_model=Args,
                handler=lambda args, ctx: args.valeur,
            )
        )
