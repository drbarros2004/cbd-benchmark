"""Seleções do Mini Monitor com scan, organização primária ou índice secundário."""

from minidb.monitor.metrics import CounterSnapshot, counter_snapshot
from minidb.storage import Field, RecordId, Schema, check_value


class EqualitySelection:
    """Seleção por igualdade em campo UNIQUE usando o melhor acesso informado."""

    def __init__(self, source, fields: tuple[str, ...], value: object, index=None) -> None:
        self.source = source
        self.pool = source.pool
        self.schema = source.schema
        self.fields = fields
        self.value = value
        self.index = index
        self._positions, self._key_fields = _key_metadata(self.schema, fields)
        self._target = _normalize_key(self._key_fields, value)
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
            rows = () if posting is None else tuple(self._iter_resolved_postings(posting))
            self._iterator = iter(rows)
        elif _source_fields(self.source) == self.fields:
            if not hasattr(self.source, "find"):
                raise ValueError("organização primária no campo selecionado não oferece find()")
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
            if self._row_key(row) == self._target:
                yield row
                return

    def _iter_resolved_postings(self, posting):
        for item in _unpack_postings(posting):
            for row in _resolve_posting_rows(self.source, item):
                if self._row_key(row) == self._target:
                    yield row
                    return

    def _row_key(self, row: tuple) -> tuple:
        return tuple(row[index] for index in self._positions)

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
        self._positions, self._key_fields = _key_metadata(self.schema, fields)
        self._low = _normalize_key(self._key_fields, low) if low is not None else None
        self._high = _normalize_key(self._key_fields, high) if high is not None else None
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
        elif _source_fields(self.source) == self.fields and hasattr(self.source, "iter_range"):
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
            if self._contains(self._row_key(row)):
                yield row

    def _from_primary(self, items):
        for _, row in items:
            if self._contains(self._row_key(row)):
                yield row

    def _from_index(self, items):
        for key, posting in items:
            normalized = key if isinstance(key, tuple) else (key,)
            if self._contains(normalized):
                for item in _unpack_postings(posting):
                    for row in _resolve_posting_rows(self.source, item):
                        if self._row_key(row) == normalized:
                            yield row

    def _row_key(self, row: tuple) -> tuple:
        return tuple(row[index] for index in self._positions)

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


def _key_metadata(
    schema: Schema, fields: tuple[str, ...]
) -> tuple[tuple[int, ...], tuple[Field, ...]]:
    if not fields:
        raise ValueError("seleção exige ao menos um campo")
    by_name = {field.name: (index, field) for index, field in enumerate(schema.fields)}
    try:
        pairs = [by_name[name] for name in fields]
    except KeyError as error:
        raise ValueError(f"campo de seleção inexistente: {error.args[0]}") from None
    return tuple(index for index, _ in pairs), tuple(field for _, field in pairs)


def _normalize_key(fields: tuple[Field, ...], value: object) -> tuple:
    values = value if isinstance(value, tuple) else (value,)
    if len(values) != len(fields):
        raise ValueError(f"chave com {len(values)} valores para {len(fields)} campos")
    for field, item in zip(fields, values, strict=True):
        check_value(field, item)
    return tuple(values)


def _is_unique(schema: Schema, fields: tuple[str, ...]) -> bool:
    return fields == schema.key or (len(fields) == 1 and fields[0] in schema.unique)


def _validate_index(source, fields: tuple[str, ...], index) -> None:
    if index is None:
        return
    if index.pool is not source.pool:
        raise ValueError("seleção exige relação e índice no mesmo buffer pool")
    if _source_fields(index) != fields:
        raise ValueError("campos do índice não correspondem à seleção")


def _source_fields(obj) -> tuple[str, ...] | None:
    return getattr(obj, "fields", None) or getattr(obj, "organization_fields", None)


def _unpack_postings(posting) -> tuple:
    if isinstance(posting, list):
        return tuple(posting)
    if isinstance(posting, tuple) and posting and isinstance(posting[0], RecordId):
        return posting
    return (posting,)


def _resolve_posting_rows(source, posting) -> tuple[tuple, ...]:
    if isinstance(posting, RecordId):
        return (source.read(posting),)
    if hasattr(source, "find_all"):
        matches = source.find_all(posting)
        if not matches:
            raise KeyError(posting)
        return tuple(row for _, row in matches)
    if not hasattr(source, "find"):
        raise ValueError("ponteiro lógico exige organização primária pesquisável")
    found = source.find(posting)
    if found is None:
        raise KeyError(posting)
    rows = [found[1]]
    if hasattr(source, "find_next"):
        while nxt := source.find_next():
            rows.append(nxt[1])
    return tuple(rows)
