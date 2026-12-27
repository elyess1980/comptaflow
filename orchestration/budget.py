"""Budget de tokens par piece et par lot (E-06).

Les deux plafonds viennent de rules.yaml, jamais du code :
- tokens_max_par_piece : un seul appel ou une seule piece ;
- tokens_max_par_lot : la somme de toutes les pieces d'un lot.

Un depassement leve ErreurBudget avec un code stable. L'appelant arrete le
traitement : pas de facture surprise.
"""

from __future__ import annotations

from governance.policies.loader import seuils


class ErreurBudget(Exception):
    """Le budget de tokens est depasse : le traitement doit s'arreter."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message


class BudgetTokens:
    """Compteur de tokens : plafond par piece et plafond par lot."""

    def __init__(self, par_piece: int | None = None, par_lot: int | None = None) -> None:
        regles = seuils()
        self.par_piece = int(
            par_piece if par_piece is not None else regles.get("tokens_max_par_piece", 6000)
        )
        self.par_lot = int(
            par_lot if par_lot is not None else regles.get("tokens_max_par_lot", 60000)
        )
        self.piece = 0
        self.lot = 0

    def nouvelle_piece(self) -> None:
        """Remet le compteur de piece a zero. Le cumul du lot continue."""
        self.piece = 0

    def ajouter(self, tokens: int) -> None:
        """Ajoute des tokens et verifie les deux plafonds."""
        surplus = max(0, int(tokens))
        self.piece += surplus
        self.lot += surplus
        if self.piece > self.par_piece:
            raise ErreurBudget(
                "BUDGET_TOKENS_DEPASSE",
                f"{self.piece} tokens pour un budget de {self.par_piece} par piece",
            )
        if self.lot > self.par_lot:
            raise ErreurBudget(
                "BUDGET_LOT_DEPASSE",
                f"{self.lot} tokens pour un budget de {self.par_lot} par lot",
            )
