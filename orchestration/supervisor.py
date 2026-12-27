"""Superviseur : choisit un seul agent et rien d'autre.

Deux chemins :
- le modele (prompt versionne de prompts/library/supervisor_prompt.py) ;
- un repli deterministe par mots-cles, si le modele ne repond pas.

Le repli existe pour que la chaine reste utilisable hors ligne. Le script
scripts/check_supervisor.py indique toujours quel chemin a repondu.
"""

from __future__ import annotations

import unicodedata
from dataclasses import dataclass

from governance.guardrails.safety import GuardrailError, exiger_entree_saine
from orchestration.llm import ErreurLLM, demander_json
from orchestration.schemas import AgentName, SupervisorDecision
from orchestration.state import LotState
from prompts.library import charger, version

INTENT_VERS_AGENT: dict[str, AgentName] = {
    "collecte": AgentName.COLLECTE_TRI,
    "imputation": AgentName.IMPUTATION,
    "audit": AgentName.AUDIT_RISQUE,
    "export": AgentName.VALIDATION_EXPORT,
    "hors_scope": AgentName.FINISH,
}

# Mots-cles du repli. Aucune decision metier ici : seulement des indices de sujet.
MOTS_CLES: dict[str, tuple[str, ...]] = {
    "collecte": ("depose", "deposer", "piece", "pieces", "facture", "factures", "recu", "trie", "trier", "importe", "scanne"),
    "imputation": ("impute", "imputer", "imputation", "ecriture", "ecritures", "compte", "comptes", "affecte", "propose"),
    "audit": ("audit", "risque", "risques", "verifie", "verifier", "controle", "controler", "doublon", "doublons", "anomalie"),
    "export": ("export", "exporter", "csv", "valide", "valider", "approuve", "approuver", "envoie"),
    "hors_scope": ("bonjour", "merci", "aide", "comment", "explique", "salut"),
}

# Ordre de priorite en cas d'egalite de score.
PRIORITE = ("audit", "export", "imputation", "collecte", "hors_scope")


@dataclass(frozen=True)
class Routage:
    """Decision de routage et son origine."""

    decision: SupervisorDecision
    source: str

    @property
    def par_modele(self) -> bool:
        return self.source.startswith("modele")


def sans_accent(texte: str) -> str:
    decompose = unicodedata.normalize("NFKD", texte.casefold())
    return "".join(c for c in decompose if not unicodedata.combining(c))


def router_par_mots(texte: str) -> SupervisorDecision:
    """Repli deterministe : compte les mots-cles de chaque intention."""
    propre = sans_accent(texte)
    scores: dict[str, int] = {}
    for intention, mots in MOTS_CLES.items():
        scores[intention] = sum(propre.count(mot) for mot in mots)

    meilleur = max(scores.values(), default=0)
    if meilleur == 0:
        return SupervisorDecision(
            intent="hors_scope",
            next_agent=AgentName.FINISH,
            reason="aucune tache comptable reconnue",
        )
    for intention in PRIORITE:
        if scores.get(intention, 0) == meilleur:
            return SupervisorDecision(
                intent=intention,
                next_agent=INTENT_VERS_AGENT[intention],
                reason="repli deterministe par mots-cles",
            )
    raise AssertionError("priorite incomplete")


def decision_par_defaut() -> SupervisorDecision:
    """Decision quand le lot n'a pas de demande libre : chaine complete."""
    return SupervisorDecision(
        intent="collecte",
        next_agent=AgentName.COLLECTE_TRI,
        reason="lot sans demande : chaine complete",
    )


def _coherente(decision: SupervisorDecision) -> bool:
    """Le couple intent / next_agent doit venir de la table ci-dessus."""
    return INTENT_VERS_AGENT.get(decision.intent) == decision.next_agent


async def decider(demande: str) -> Routage:
    """Interroge le modele. Toute erreur ou incoherence bascule sur le repli."""
    try:
        texte = exiger_entree_saine(demande)
    except GuardrailError as erreur:
        return Routage(
            decision=SupervisorDecision(
                intent="hors_scope",
                next_agent=AgentName.FINISH,
                reason=f"demande refusee par le garde-fou ({erreur.code})",
            ),
            source="garde-fou",
        )

    try:
        reponse = await demander_json(
            charger("supervisor"),
            f"Demande a router :\n<demande>{texte[:1500]}</demande>",
            max_tokens=300,
            prompt_version=version("supervisor"),
        )
        decision = SupervisorDecision.model_validate(reponse.contenu)
    except (ErreurLLM, ValueError):
        return Routage(decision=router_par_mots(texte), source="repli")

    if not _coherente(decision):
        return Routage(decision=router_par_mots(texte), source="repli-incoherent")
    return Routage(decision=decision, source=f"modele:{reponse.modele}")


async def noeud_superviseur(state: LotState) -> dict:
    """Noeud LangGraph : pose la decision de routage dans l'etat."""
    if not state.demande.strip():
        return {"decision": decision_par_defaut(), "etape": 1}
    routage = await decider(state.demande)
    return {"decision": routage.decision, "etape": 1}


def version_prompt() -> str:
    return version("supervisor")
