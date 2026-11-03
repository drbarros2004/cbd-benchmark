"""Políticas de substituição LRU e MRU (Silberschatz, seção 13.5.2, p. 608–609)."""


class LRU:
    """Expulsa o frame usado há mais tempo."""

    def __init__(self) -> None:
        # dict como conjunto ordenado: do frame usado há mais tempo ao usado por último
        self._order: dict[int, None] = {}

    def access(self, frame: int) -> None:
        """Move o frame para o fim da ordem de uso."""
        self._order.pop(frame, None)
        self._order[frame] = None

    def evict(self, candidates: set[int]) -> int:
        """O candidato usado há mais tempo."""
        return next(f for f in self._order if f in candidates)


class MRU(LRU):
    """Expulsa o frame usado por último; mesma ordem de uso da LRU, lida pela outra ponta."""

    def evict(self, candidates: set[int]) -> int:
        """O candidato usado por último."""
        return next(f for f in reversed(self._order) if f in candidates)
