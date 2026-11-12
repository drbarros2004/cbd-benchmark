"""Seleções do Mini Monitor com scan, organização primária ou índice secundário."""

from minidb.monitor.metrics import CounterSnapshot, counter_snapshot
from minidb.storage import RecordId
from minidb.storage.keys import key_fields, normalize_key, row_key


class EqualitySelection:
    """Seleção por igualdade em campo UNIQUE usando o melhor acesso informado."""

    def __init__(self, source, fields: tuple[str, ...], value: object, index=None) -> None:
        self.source = source
        self.pool = source.pool
        self.schema = source.schema
        self.fields = fields
        self.value = value
        self.index = index
        self._key_fields = key_fields(self.schema, fields)
        self._target = normalize_key(self._key_fields, value)
        if not _is_unique(self.schema, fields):
            raise ValueError("seleção por igualdade desta primitiva exige campo UNIQUE")
        _validate_index(source, fields, index)
        self.phases: dict[str, CounterSnapshot] = {}
        self._iterator = None
        self._before: CounterSnapshot | None = None
        self._opened = False
        self._finished = False

    def open(self) -> None:
        """Escolhe o caminho de acesso e posiciona a seleção."""
        if self._opened:
            raise RuntimeError("seleção por igualdade já está aberta")
        self._before = counter_snapshot(self.pool)
        if self.index is not None:
            posting = self.index.find(self.value)
            rows = () if posting is None else (self._resolve_posting(posting),)
            self._iterator = iter(rows)
        elif getattr(self.source, "fields", None) == self.fields and hasattr(self.source, "find"):
            found = self.source.find(self.value)
            rows = () if found is None else (found[1],)
            self._iterator = iter(rows)
        else:
            self.source.reset()
            self._iterator = self._scan()
        self.phases = {}
        self._opened = True
        self._finished = False

    def next(self) -> tuple | None:
        """Devolve a próxima linha selecionada."""
        if not self._opened or self._iterator is None:
            raise RuntimeError("seleção por igualdade fechada")
        if self._finished:
            return None
        try:
            return next(self._iterator)
        except StopIteration:
            self._finish()
            return None

    def close(self) -> None:
        """Fecha o cursor da seleção sem fechar a relação ou o índice."""
        if not self._opened:
            raise RuntimeError("seleção por igualdade fechada")
        self._finish()
        if hasattr(self._iterator, "close"):
            self._iterator.close()
        self._iterator = None
        self._opened = False

    def _scan(self):
        while item := self.source.scan():
            row = item[1]
            if row_key(self.schema, self.fields, row) == self._target:
                yield row
                return

    def _resolve_posting(self, posting):
        if isinstance(posting, RecordId):
            return self.source.read(posting)
        if not hasattr(self.source, "find"):
            raise ValueError("ponteiro lógico exige organização primária pesquisável")
        found = self.source.find(posting)
        if found is None:
            raise KeyError(posting)
        return found[1]

    def _finish(self) -> None:
        if not self._finished and self._before is not None:
            self.phases["select"] = counter_snapshot(self.pool) - self._before
            self._finished = True


class RangeSelection:
    """Seleção por faixa com B+ quando disponível e scan nos demais casos."""

    def __init__(
        self,
        source,
        fields: tuple[str, ...],
        low: object | None = None,
        high: object | None = None,
        *,
        low_inclusive: bool = True,
        high_inclusive: bool = True,
        index=None,
    ) -> None:
        self.source = source
        self.pool = source.pool
        self.schema = source.schema
        self.fields = fields
        self.low = low
        self.high = high
        self.low_inclusive = low_inclusive
        self.high_inclusive = high_inclusive
        self.index = index
        self._key_fields = key_fields(self.schema, fields)
        self._low = normalize_key(self._key_fields, low) if low is not None else None
        self._high = normalize_key(self._key_fields, high) if high is not None else None
        if self._low is not None and self._high is not None and self._low > self._high:
            raise ValueError("limite inferior maior que o superior")
        _validate_index(source, fields, index)
        self.phases: dict[str, CounterSnapshot] = {}
        self._iterator = None
        self._before: CounterSnapshot | None = None
        self._opened = False
        self._finished = False

    def open(self) -> None:
        """Posiciona a faixa no B+ ou inicia um scan sequencial."""
        if self._opened:
            raise RuntimeError("seleção por faixa já está aberta")
        self._before = counter_snapshot(self.pool)
        if self.index is not None and hasattr(self.index, "iter_range"):
            self._iterator = self._from_index(self.index.iter_range(self.low, self.high))
        elif getattr(self.source, "fields", None) == self.fields and hasattr(
            self.source, "iter_range"
        ):
            self._iterator = self._from_primary(self.source.iter_range(self.low, self.high))
        else:
            self.source.reset()
            self._iterator = self._scan()
        self.phases = {}
        self._opened = True
        self._finished = False

    def next(self) -> tuple | None:
        """Devolve a próxima linha dentro da faixa."""
        if not self._opened or self._iterator is None:
            raise RuntimeError("seleção por faixa fechada")
        if self._finished:
            return None
        try:
            return next(self._iterator)
        except StopIteration:
            self._finish()
            return None

    def close(self) -> None:
        """Fecha o cursor da seleção sem fechar a relação ou o índice."""
        if not self._opened:
            raise RuntimeError("seleção por faixa fechada")
        self._finish()
        if hasattr(self._iterator, "close"):
            self._iterator.close()
        self._iterator = None
        self._opened = False

    def _scan(self):
        while item := self.source.scan():
            row = item[1]
            if self._contains(row_key(self.schema, self.fields, row)):
                yield row

    def _from_primary(self, items):
        for _, row in items:
            if self._contains(row_key(self.schema, self.fields, row)):
                yield row

    def _from_index(self, items):
        for key, posting in items:
            if self._contains(key):
                yield self._resolve_posting(posting)

    def _resolve_posting(self, posting):
        if isinstance(posting, RecordId):
            return self.source.read(posting)
        if not hasattr(self.source, "find"):
            raise ValueError("ponteiro lógico exige organização primária pesquisável")
        found = self.source.find(posting)
        if found is None:
            raise KeyError(posting)
        return found[1]

    def _contains(self, key: tuple) -> bool:
        if any(value is None for value in key):
            return False
        if self._low is not None:
            if key < self._low or (key == self._low and not self.low_inclusive):
                return False
        if self._high is not None:
            if key > self._high or (key == self._high and not self.high_inclusive):
                return False
        return True

    def _finish(self) -> None:
        if not self._finished and self._before is not None:
            self.phases["select"] = counter_snapshot(self.pool) - self._before
            self._finished = True


def _is_unique(schema, fields: tuple[str, ...]) -> bool:
    return fields == schema.key or (len(fields) == 1 and fields[0] in schema.unique)


def _validate_index(source, fields: tuple[str, ...], index) -> None:
    if index is None:
        return
    if index.pool is not source.pool:
        raise ValueError("seleção exige relação e índice no mesmo buffer pool")
    if index.fields != fields:
        raise ValueError("campos do índice não correspondem à seleção")
