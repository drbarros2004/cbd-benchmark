"""Seleções do Mini Monitor por índice secundário, organização primária ou scan."""

from collections.abc import Generator

from minidb.monitor.common import has_null, positions, project, rows
from minidb.storage import BPlusFile, BPlusIndex, HashFile, check_value


class _Selection:
    """Iterador sobre as linhas que o caminho de acesso escolhido devolve."""

    def __init__(self, source, fields: tuple[str, ...], index) -> None:
        if index is not None and index.fields != fields:
            raise ValueError("o índice deve ser dos campos da seleção")
        self.source = source
        self.fields = fields
        self.index = index
        self._positions = positions(source.schema, fields)
        self._rows: Generator[tuple] = (row for row in ())

    def open(self) -> None:
        """Posiciona o caminho de acesso."""
        self._rows = self._select()

    def next(self) -> tuple | None:
        """Devolve a próxima linha selecionada."""
        return next(self._rows, None)

    def close(self) -> None:
        """Encerra o cursor, sem fechar a relação nem o índice."""
        self._rows.close()

    def _select(self) -> Generator[tuple]:
        raise NotImplementedError

    def _key(self, value: object) -> tuple:
        values = value if isinstance(value, tuple) else (value,)
        if len(values) != len(self.fields):
            raise ValueError(f"chave com {len(values)} valores para {len(self.fields)} campos")
        for i, item in zip(self._positions, values, strict=True):
            check_value(self.source.schema.fields[i], item)
        return values


class EqualitySelection(_Selection):
    """Igualdade em campo UNIQUE pelo índice, pela organização primária ou por scan."""

    def __init__(self, source, fields: tuple[str, ...], value: object, index=None) -> None:
        super().__init__(source, fields, index)
        schema = source.schema
        if fields != schema.key and not (len(fields) == 1 and fields[0] in schema.unique):
            raise ValueError("a seleção por igualdade é em campo UNIQUE")
        self.value = self._key(value)
        self._primary = isinstance(source, BPlusFile | HashFile) and source.key_schema.key == fields

    def _select(self) -> Generator[tuple]:
        if self.index is not None:
            for reference in self.index.find_all(self.value):
                yield self.source.read(reference)
        elif self._primary:
            # no hash, find_all percorre a cadeia de overflow inteira
            for _, row in self.source.find_all(self.value):
                yield row
        else:
            for row in rows(self.source):
                if project(row, self._positions) == self.value:
                    yield row
                    return  # campo UNIQUE: o scan para no registro encontrado


class RangeSelection(_Selection):
    """Faixa por desigualdade; só a B+ entrega a faixa em ordem, e os demais casos são scan."""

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
        if index is not None and not isinstance(index, BPlusIndex):
            raise ValueError("a faixa por índice secundário exige uma B+ tree")
        super().__init__(source, fields, index)
        self._low = None if low is None else self._key(low)
        self._high = None if high is None else self._key(high)
        if self._low is not None and self._high is not None and self._low > self._high:
            raise ValueError("limite inferior maior que o superior")
        self.low_inclusive = low_inclusive
        self.high_inclusive = high_inclusive
        # o hash primário não guarda ordem: a faixa sobre ele é um scan
        self._primary = isinstance(source, BPlusFile) and source.key_schema.key == fields

    def _select(self) -> Generator[tuple]:
        bounds = (self._low, self._high)
        if self.index is not None:
            for key, reference in self.index.find_ordered(*bounds, **self._inclusive()):
                if self._contains(key if isinstance(key, tuple) else (key,)):
                    yield self.source.read(reference)
        elif self._primary:
            for _, row in self.source.find_ordered(*bounds, **self._inclusive()):
                if self._contains(project(row, self._positions)):
                    yield row
        else:
            for row in rows(self.source):
                if self._contains(project(row, self._positions)):
                    yield row

    def _contains(self, key: tuple) -> bool:
        # NULL não satisfaz desigualdade; a B+ guarda os NULL antes dos demais valores
        if has_null(key):
            return False
        above_low = self._low is None or key > self._low or key == self._low and self.low_inclusive
        below_high = (
            self._high is None or key < self._high or key == self._high and self.high_inclusive
        )
        return above_low and below_high

    def _inclusive(self) -> dict[str, bool]:
        return {"include_lower": self.low_inclusive, "include_upper": self.high_inclusive}
