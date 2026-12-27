"""Limite de debit par cle API (fenetre glissante, en memoire).

Un seul processus en v1 : la memoire suffit. Le declencheur pour un stockage
partage (Redis) est note dans l'audit Phase 0 (plusieurs instances API).
"""

from __future__ import annotations

import time
from collections import deque
from typing import Callable


class LimiteurDebit:
    """Autorise au plus `limite` appels par cle sur `fenetre_secondes`."""

    def __init__(
        self,
        limite: int,
        fenetre_secondes: float = 60.0,
        horloge: Callable[[], float] = time.monotonic,
    ) -> None:
        self.limite = max(1, int(limite))
        self.fenetre = float(fenetre_secondes)
        self.horloge = horloge
        self._appels: dict[str, deque[float]] = {}

    def autoriser(self, cle: str) -> bool:
        maintenant = self.horloge()
        file = self._appels.setdefault(cle, deque())
        while file and maintenant - file[0] >= self.fenetre:
            file.popleft()
        if len(file) >= self.limite:
            return False
        file.append(maintenant)
        return True
