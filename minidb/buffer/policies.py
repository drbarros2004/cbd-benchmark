"""Políticas de substituição LRU e MRU."""


class _UsageOrder:
    """Ordem de uso dos frames, do usado há mais tempo ao usado por último."""

    def __init__(self) -> None:
        # dict como conjunto ordenado
        self._order: dict[int, None] = {}

    def access(self, frame: int) -> None:
        """Move o frame para o fim da ordem de uso."""
        self._order.pop(frame, None)
        self._order[frame] = None


class LRU(_UsageOrder):
    """Expulsa o frame usado há mais tempo."""

    def evict(self, candidates: set[int]) -> int:
        """O candidato usado há mais tempo."""
        return next(f for f in self._order if f in candidates)


class MRU(_UsageOrder):
    """Expulsa o frame usado por último."""

    def evict(self, candidates: set[int]) -> int:
        """O candidato usado por último."""
        return next(f for f in reversed(self._order) if f in candidates)
