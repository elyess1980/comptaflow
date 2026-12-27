"""F-05 : checkpointer Postgres chiffre + cle AES de 32 caracteres en prod.

- cle absente ou mauvaise longueur : echec explicite (ConfigurationManquante) ;
- en prod : AsyncPostgresSaver, etat persiste entre deux connexions, chiffre en AES-GCM ;
- en dev : MemorySaver, aucun besoin de cle.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any
from uuid import uuid4

import pytest
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

from orchestration.checkpointer import (
    ConfigurationManquante,
    creer_serde_chiffre,
    get_checkpointer,
    ouvrir_checkpointer,
    verifier_cle_aes,
)
from orchestration.envfile import get_setting
from orchestration.graph import Services, build_graph
from orchestration.schemas import PaquetExport, PieceExtraite
from orchestration.state import LotState
from tests.fakes import config_pret
from tools.definitions.db import connexion_ro

CLE_TEST = "0123456789abcdef0123456789abcdef"
FOURNISSEUR = "Fournisseur Demo Chiffre"

PLAN = [
    {"compte": "401000", "libelle": "Fournisseurs", "type_compte": "passif", "code_tva": ""},
    {"compte": "606000", "libelle": "Achats non stockes", "type_compte": "charge", "code_tva": ""},
    {"compte": "445660", "libelle": "TVA deductible", "type_compte": "actif", "code_tva": "TVA20"},
]


async def faux_comptes(contexte: Any) -> list[dict[str, Any]]:
    return PLAN


async def faux_doublons(piece: PieceExtraite, contexte: Any) -> list[dict[str, Any]]:
    return []


def nouveau_lot(lot_id: str) -> LotState:
    return LotState(
        lot_id=lot_id,
        user_id="USR-DEMO-COMPTA",
        client_id="CLI-DEMO-1",
        pieces=[
            PieceExtraite(
                piece_id=f"P-{lot_id[-6:]}",
                type="facture_achat",
                fournisseur=FOURNISSEUR,
                date_piece=date(2026, 12, 10),
                montant_ht=Decimal("100.00"),
                montant_tva=Decimal("20.00"),
                montant_ttc=Decimal("120.00"),
                numero_piece="F-CP-001",
                confidence=0.95,
            )
        ],
    )


def champ(etat: Any, nom: str) -> Any:
    return etat[nom] if isinstance(etat, dict) else getattr(etat, nom)


def graphe_pour(checkpointer: Any) -> Any:
    return build_graph(
        checkpointer=checkpointer,
        services=Services(comptes=faux_comptes, doublons=faux_doublons),
    )


async def test_F05_cle_absente_refusee() -> None:
    with pytest.raises(ConfigurationManquante, match="LANGGRAPH_AES_KEY absente"):
        verifier_cle_aes(None)
    with pytest.raises(ConfigurationManquante, match="LANGGRAPH_AES_KEY absente"):
        verifier_cle_aes("")
    with pytest.raises(ConfigurationManquante, match="LANGGRAPH_AES_KEY absente"):
        creer_serde_chiffre("")


async def test_F05_cle_trop_courte_ou_trop_longue_refusee() -> None:
    with pytest.raises(ConfigurationManquante, match="31 caracteres, il en faut 32"):
        verifier_cle_aes("x" * 31)
    with pytest.raises(ConfigurationManquante, match="33 caracteres, il en faut 32"):
        verifier_cle_aes("x" * 33)
    with pytest.raises(ConfigurationManquante, match="il en faut 32"):
        creer_serde_chiffre("trop-court")


async def test_F05_dev_utilise_memory_saver_sans_cle() -> None:
    from langgraph.checkpoint.memory import MemorySaver

    assert isinstance(get_checkpointer("dev"), MemorySaver)
    async with ouvrir_checkpointer("dev") as checkpointer:
        assert isinstance(checkpointer, MemorySaver)


async def test_F05_prod_sans_cle_echoue_explicitement(monkeypatch: pytest.MonkeyPatch) -> None:
    def sans_cle(nom: str, default: str | None = None) -> str | None:
        if nom == "APP_ENV":
            return "prod"
        if nom == "LANGGRAPH_AES_KEY":
            return None
        return default

    monkeypatch.setattr("orchestration.checkpointer.get_setting", sans_cle)
    with pytest.raises(ConfigurationManquante, match="LANGGRAPH_AES_KEY absente"):
        get_checkpointer("prod")
    with pytest.raises(ConfigurationManquante, match="LANGGRAPH_AES_KEY absente"):
        async with ouvrir_checkpointer("prod"):
            pass


async def test_F05_prod_cle_trop_courte_echoue_avant_connexion() -> None:
    with pytest.raises(ConfigurationManquante, match="il en faut 32"):
        async with ouvrir_checkpointer("prod", cle="court", url="postgresql://inutile"):
            pass


@pytest.mark.skipif(not config_pret(), reason="base de dev ou cles API absentes")
async def test_F05_postgres_chiffre_persiste_et_reprend() -> None:
    url = (get_setting("DATABASE_URL") or "").strip()
    assert url
    lot_id = f"LOT-CP-{uuid4().hex[:8].upper()}"
    fil = lot_id
    config = {"configurable": {"thread_id": fil}}

    async with ouvrir_checkpointer("prod", cle=CLE_TEST, url=url) as premier:
        assert type(premier).__name__ == "CheckpointerChiffre"
        assert isinstance(premier, AsyncPostgresSaver)
        g1 = graphe_pour(premier)
        await g1.ainvoke(nouveau_lot(lot_id).model_dump(), config)
        etat = await g1.aget_state(config)
        assert etat.next == ("approval_gate",)

    # Nouvelle connexion : l'etat est relu depuis Postgres (persistance reelle).
    async with ouvrir_checkpointer("prod", cle=CLE_TEST, url=url) as second:
        g2 = graphe_pour(second)
        relu = await g2.aget_state(config)
        assert relu.next == ("approval_gate",)
        assert len(champ(relu.values, "ecritures")) == 1
        await g2.aupdate_state(
            config,
            {"approuve_par": "USR-DEMO-CHEF", "approuve_role": "reviewer"},
            as_node="audit_risque",
        )
        final = await g2.ainvoke(None, config)
        paquet = PaquetExport.model_validate(champ(final, "paquet"))
        assert paquet.statut.value == "approuve"

    # Preuve du chiffrement : blobs types +aesgcm, aucune valeur d'etat en clair
    # ni dans checkpoints (JSONB), ni dans les metadonnees, ni dans les ecritures.
    async with connexion_ro() as conn:
        async with conn.cursor() as cur:
            await cur.execute(
                "SELECT type, encode(blob, 'hex') FROM checkpoint_blobs WHERE thread_id = %s",
                (fil,),
            )
            blobs = await cur.fetchall()
            await cur.execute(
                "SELECT checkpoint::text, metadata::text FROM checkpoints WHERE thread_id = %s",
                (fil,),
            )
            lignes = await cur.fetchall()
            await cur.execute(
                "SELECT type, encode(blob, 'hex') FROM checkpoint_writes WHERE thread_id = %s",
                (fil,),
            )
            ecritures = await cur.fetchall()
    assert blobs, "aucun blob de point de controle en base"
    assert all(type_blob.endswith("+aesgcm") for type_blob, _ in blobs)
    assert all(type_ecr.endswith("+aesgcm") for type_ecr, _ in ecritures)
    texte_base = "".join(hexa for _, hexa in blobs).lower()
    texte_base += "".join(hexa for _, hexa in ecritures).lower()
    for checkpoint_txt, metadata_txt in lignes:
        texte_base += checkpoint_txt.lower() + metadata_txt.lower()
    for secret in (FOURNISSEUR, lot_id, "USR-DEMO-COMPTA", "CLI-DEMO-1", "F-CP-001"):
        assert secret.encode("utf-8").hex() not in texte_base
        assert secret.lower() not in texte_base


@pytest.mark.skipif(not config_pret(), reason="base de dev ou cles API absentes")
async def test_app_prod_ouvre_le_checkpointer_au_demarrage(monkeypatch: pytest.MonkeyPatch) -> None:
    cle = (get_setting("LANGGRAPH_AES_KEY") or "").strip()
    if len(cle) != 32:
        pytest.fail("LANGGRAPH_AES_KEY de 32 caracteres absente de .env")
    monkeypatch.setenv("APP_ENV", "prod")
    from api.main import creer_app

    app = creer_app()
    assert app.state.graphe is None
    async with app.router.lifespan_context(app):
        assert app.state.graphe is not None
    assert app.state.graphe is None
