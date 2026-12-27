"""Agent Validation et Export : separer auto et a valider, jamais approuver seul.

L'approbation vient d'un humain identifie. Le role est verifie ici, puis
reverifie dans build_export_csv.construire_csv au moment de produire le CSV.
"""

from __future__ import annotations

from orchestration.schemas import (
    EcritureProposee,
    PaquetExport,
    RapportRisque,
    StatutPaquet,
)
from orchestration.state import LotState, TurnResult

# Roles autorises a approuver un paquet.
ROLES_APPROBATEURS = {"reviewer", "chef", "expert"}


class ExportRefuse(Exception):
    """L'export n'est pas autorise : rien ne doit sortir."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message


def construire_paquet(
    lot_id: str,
    ecritures: list[EcritureProposee],
    rapports: list[RapportRisque],
) -> PaquetExport:
    """Separe les ecritures sures de celles qui demandent un humain."""
    par_piece: dict[str, list[RapportRisque]] = {}
    for rapport in rapports:
        par_piece.setdefault(rapport.piece_id, []).append(rapport)

    auto: list[EcritureProposee] = []
    a_valider: list[EcritureProposee] = []
    for ecriture in ecritures:
        actions = {r.action_recommandee for r in par_piece.get(ecriture.piece_id, [])}
        if "refuser" in actions:
            continue
        if "valider" in actions or not actions:
            # Sans rapport, on ne suppose pas que l'ecriture est sure.
            a_valider.append(ecriture)
        else:
            auto.append(ecriture)

    return PaquetExport(
        lot_id=lot_id,
        ecritures_auto=auto,
        ecritures_a_valider=a_valider,
        rapports=rapports,
        statut=StatutPaquet.BROUILLON,
    )


def approuver(paquet: PaquetExport, approbateur: str | None, role: str | None) -> PaquetExport:
    """Passe le paquet en approuve. Le role et le nom viennent du code appelant."""
    if not approbateur:
        raise ExportRefuse("APPROBATEUR_ABSENT", "aucun approbateur identifie")
    if (role or "").strip().lower() not in ROLES_APPROBATEURS:
        raise ExportRefuse(
            "ROLE_INSUFFISANT",
            f"role '{role or 'inconnu'}' sans droit d'approbation",
        )
    return paquet.model_copy(update={"statut": StatutPaquet.APPROUVE})


async def noeud(state: LotState) -> dict:
    """Noeud LangGraph : construit le paquet et applique l'approbation si elle existe."""
    paquet = construire_paquet(state.lot_id, state.ecritures, state.rapports)
    statut = "en_attente_validation"
    if state.approuve_par:
        try:
            paquet = approuver(paquet, state.approuve_par, state.approuve_role)
            statut = "ok"
        except ExportRefuse:
            statut = "en_attente_validation"
    resultat = TurnResult(status=statut, correlation_id=state.correlation_id)
    return {"paquet": paquet, "resultat": resultat, "etape": 6}
