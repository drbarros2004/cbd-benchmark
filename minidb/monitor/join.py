"""Junções do Mini Monitor como iteradores open/next/close."""

import hashlib
from collections.abc import Generator, Iterable, Iterator
from contextlib import ExitStack
from itertools import count

from minidb.buffer import Area
from minidb.monitor.common import block_groups, has_null, positions, project, rows, work_frames
from minidb.monitor.selection import RangeSelection
from minidb.monitor.sort import ExternalSort
from minidb.storage import BPlusFile, HashFile, HeapFile, RecordId

INNER_AND_OUTPUT_FRAMES = 2  # nested-loop: um frame lê a interna e outro guarda a saída
INPUT_FRAMES = 1  # hash join: lê a entrada ao particionar e a partição de sondagem na junção


class _Join:
    """Campos de junção dos dois lados; o resultado omite as colunas repetidas da direita."""

    def __init__(self, left, right, left_fields: tuple[str, ...], right_fields: tuple[str, ...]):
        if left.pool is not right.pool:
            raise ValueError("junção exige as duas relações no mesmo buffer pool")
        if len(left_fields) != len(right_fields):
            raise ValueError("campos de junção com aridades diferentes")
        self.pool = left.pool
        self.left_fields = left_fields
        self.right_fields = right_fields
        self._left = positions(left.schema, left_fields)
        self._right = positions(right.schema, right_fields)
        # NATURAL JOIN: o campo de mesmo nome aparece uma vez só
        self._repeated = {
            i
            for name, other, i in zip(left_fields, right_fields, self._right, strict=True)
            if name == other
        }
        self._rows: Generator[tuple] = (row for row in ())

    def next(self) -> tuple | None:
        """Devolve a próxima linha da junção."""
        return next(self._rows, None)

    def _combine(self, left: tuple, right: tuple) -> tuple:
        return left + tuple(value for i, value in enumerate(right) if i not in self._repeated)


class BlockNestedLoopJoin(_Join):
    """Nested-loop em blocos: M - 2 blocos da externa por passada sobre a interna."""

    def __init__(self, outer, inner, outer_fields, inner_fields) -> None:
        super().__init__(outer, inner, outer_fields, inner_fields)
        self.outer = outer
        self.inner = inner

    def open(self) -> None:
        """Prepara a primeira passada; a junção não tem fase bloqueante."""
        outer_frames = work_frames(self.pool) - INNER_AND_OUTPUT_FRAMES
        self._rows = self._join(outer_frames * self.pool.blocks_per_page)

    def close(self) -> None:
        """Encerra a junção."""
        self._rows.close()

    def _join(self, outer_blocks: int) -> Iterator[tuple]:
        # a externa fica na área de trabalho; a interna é lida de passagem pela área dela
        for group in block_groups(self.outer, outer_blocks, Area.WORK):
            by_key: dict[tuple, list[tuple]] = {}
            for row in group:
                key = project(row, self._left)
                if not has_null(key):
                    by_key.setdefault(key, []).append(row)
            for inner_row in rows(self.inner):
                for outer_row in by_key.get(project(inner_row, self._right), ()):
                    yield self._combine(outer_row, inner_row)


class SortMergeJoin(_Join):
    """Sort-merge mestre-detalhe: a relação esquerda tem a chave de junção UNIQUE."""

    def __init__(
        self,
        left,
        right,
        left_fields: tuple[str, ...],
        right_fields: tuple[str, ...],
        name: str = "__sort_merge",
        *,
        left_ordered: bool = False,
        right_ordered: bool = False,
        right_index=None,
    ) -> None:
        super().__init__(left, right, left_fields, right_fields)
        self.left = left
        self.right = right
        self._readers = (
            _ordered_input(left, left_fields, left_ordered, None, f"{name}_left"),
            _ordered_input(right, right_fields, right_ordered, right_index, f"{name}_right"),
        )

    def open(self) -> None:
        """Ordena as entradas; a primeira leitura de cada uma fica para o next."""
        for reader in self._readers:
            if reader is not None:
                reader.open()
        left, right = (
            _ordered_rows(source, reader)
            for source, reader in zip((self.left, self.right), self._readers, strict=True)
        )
        self._rows = self._merge(left, right)

    def close(self) -> None:
        """Fecha as runs finais das ordenações e os cursores dos índices."""
        self._rows.close()
        for reader in self._readers:
            if reader is not None:
                reader.close()

    def _merge(self, lefts: Iterator[tuple], rights: Iterator[tuple]) -> Iterator[tuple]:
        left, right = next(lefts, None), next(rights, None)
        while left is not None and right is not None:
            left_key, right_key = project(left, self._left), project(right, self._right)
            if has_null(right_key) or (not has_null(left_key) and left_key > right_key):
                right = next(rights, None)
            elif has_null(left_key) or left_key < right_key:
                left = next(lefts, None)
                if left is not None and project(left, self._left) == left_key:
                    raise ValueError("sort-merge exige chave de junção UNIQUE na relação esquerda")
            else:
                yield self._combine(left, right)
                right = next(rights, None)


class PartitionHashJoin(_Join):
    """Hash join com M - 1 partições por passada, ou nenhuma se a construção cabe na memória."""

    def __init__(
        self,
        build,
        probe,
        build_fields: tuple[str, ...],
        probe_fields: tuple[str, ...],
        name: str = "__partition_hash",
        *,
        reuse_primary_hash: bool = False,
    ) -> None:
        super().__init__(build, probe, build_fields, probe_fields)
        self.build = build
        self.probe = probe
        self.name = name
        self.reuse_primary_hash = reuse_primary_hash
        if reuse_primary_hash:
            _check_same_hash(build, probe, build_fields, probe_fields)
        self._files = count()
        self._parts: list[HeapFile] = []

    def open(self) -> None:
        """Particiona as relações em disco, salvo com buckets reusados ou construção pequena."""
        self._fan_out = work_frames(self.pool) - INPUT_FRAMES
        self._build_limit = self._fan_out * self.pool.blocks_per_page
        if self.reuse_primary_hash:
            self._rows = self._join_buckets()
            return
        if self.build.data_blocks <= self._build_limit:
            # a construção cabe na área de trabalho: n_h = 0, sem partições em disco; os blocos
            # lidos não passam de data_blocks, então a tabela nunca estoura o limite
            self.build.reset()
            table = self._table(iter(lambda: self.build.scan(area=Area.WORK), None))
            self._rows = self._probe(table, rows(self.probe))
            return
        build_parts = self._partition(rows(self.build), self.build.schema, self._left, level=0)
        probe_parts = self._partition(rows(self.probe), self.probe.schema, self._right, level=0)
        self._parts = build_parts + probe_parts
        self._rows = self._join_pairs(build_parts, probe_parts, level=1)

    def close(self) -> None:
        """Fecha as partições."""
        self._rows.close()
        for part in self._parts:
            part.close()
        self._parts = []

    def _join_buckets(self) -> Iterator[tuple]:
        # os dois hashes primários já são as partições: mesma função e mesmo número de buckets
        for index in range(self.build.buckets):
            table = self._table(self.build.bucket(index))
            if table is None:
                build_rows = (row for _, row in self.build.bucket(index))
                probe_rows = (row for _, row in self.probe.bucket(index))
                yield from self._repartition(build_rows, probe_rows, level=1)
            elif table:
                yield from self._probe(table, (row for _, row in self.probe.bucket(index)))

    def _join_pairs(
        self, build_parts: list[HeapFile], probe_parts: list[HeapFile], level: int
    ) -> Iterator[tuple]:
        for build, probe in zip(build_parts, probe_parts, strict=True):
            if not build.data_blocks or not probe.data_blocks:
                continue
            if build.data_blocks > self._build_limit:
                yield from self._repartition(rows(build), rows(probe), level)
            else:
                build.reset()
                yield from self._probe(self._table(iter(build.scan, None)), rows(probe))

    def _repartition(
        self, build_rows: Iterable[tuple], probe_rows: Iterable[tuple], level: int
    ) -> Iterator[tuple]:
        # a construção não cabe em M - 1 blocos: outra função de hash divide o par
        build_parts = self._partition(build_rows, self.build.schema, self._left, level)
        probe_parts = self._partition(probe_rows, self.probe.schema, self._right, level)
        try:
            sizes = [part.data_blocks for part in build_parts]
            if max(sizes) == sum(sizes):
                # chaves repetidas demais para o hash separar: nested-loop em blocos no par
                for build, probe in zip(build_parts, probe_parts, strict=True):
                    yield from self._nested_loop(build, probe)
            else:
                yield from self._join_pairs(build_parts, probe_parts, level + 1)
        finally:
            for part in build_parts + probe_parts:
                part.close()

    def _nested_loop(self, build: HeapFile, probe: HeapFile) -> Iterator[tuple]:
        join = BlockNestedLoopJoin(build, probe, self.left_fields, self.right_fields)
        join.open()
        try:
            yield from iter(join.next, None)
        finally:
            join.close()

    def _partition(
        self, source_rows: Iterable[tuple], schema, at: tuple[int, ...], level: int
    ) -> list[HeapFile]:
        parts = [
            HeapFile(self.pool, f"{self.name}_{next(self._files)}.heap", schema, area=Area.WORK)
            for _ in range(self._fan_out)
        ]
        for part in parts:
            part.create()
        # o fim de cada partição fica pinado até encher: é o buffer de saída dela
        with ExitStack() as stack:
            appenders = [stack.enter_context(part.appender()) for part in parts]
            for row in source_rows:
                key = project(row, at)
                if not has_null(key):
                    appenders[self._partition_of(key, level)](row)
        # a junção lê as partições do disco, como na fórmula
        self.pool.force_write()
        self.pool.clear(Area.WORK)
        return parts

    def _partition_of(self, key: tuple, level: int) -> int:
        # cada nível usa outra função de hash; repr dá os mesmos bytes nos dois lados
        digest = hashlib.blake2b(repr(key).encode(), salt=str(level).encode()).digest()
        return int.from_bytes(digest) % self._fan_out

    def _table(self, items: Iterable[tuple[RecordId, tuple]]) -> dict[tuple, list[tuple]] | None:
        """Tabela hash em memória da construção, ou None se ela passa de M - 1 blocos."""
        table: dict[tuple, list[tuple]] = {}
        blocks: set[int] = set()
        for record_id, row in items:
            blocks.add(record_id.block_no)
            if len(blocks) > self._build_limit:
                return None
            key = project(row, self._left)
            if not has_null(key):
                table.setdefault(key, []).append(row)
        return table

    def _probe(
        self, table: dict[tuple, list[tuple]], probe_rows: Iterable[tuple]
    ) -> Iterator[tuple]:
        for row in probe_rows:
            for match in table.get(project(row, self._right), ()):
                yield self._combine(match, row)


def _ordered_input(
    source, fields: tuple[str, ...], ordered: bool, index, name: str
) -> ExternalSort | RangeSelection | None:
    """Leitor da entrada em ordem: nenhum na B+ primária, o índice secundário ou a ordenação."""
    if index is not None:
        if ordered:
            raise ValueError("a entrada ordenada não usa índice secundário")
        # cada referência do índice, em ordem de chave, lê o bloco do seu registro
        return RangeSelection(source, fields, index=index)
    if not ordered:
        return ExternalSort(source, fields, name)
    if not (isinstance(source, BPlusFile) and source.key_schema.key == fields):
        raise ValueError("entrada ordenada exige B+ primária nos campos da junção")
    return None


def _ordered_rows(source, reader: ExternalSort | RangeSelection | None) -> Iterator[tuple]:
    if reader is None:
        yield from rows(source)
    else:
        yield from iter(reader.next, None)


def _check_same_hash(build, probe, build_fields, probe_fields) -> None:
    if not (isinstance(build, HashFile) and isinstance(probe, HashFile)):
        raise ValueError("reuso de partições exige hash primário nos dois lados")
    if build.key_schema.key != build_fields or probe.key_schema.key != probe_fields:
        raise ValueError("os hashes primários devem usar os campos da junção")
    # o bucket vem dos bytes da chave, e o CHAR é completado até o tamanho declarado
    build_types = [(field.type, field.size) for field in build.key_schema.fields]
    probe_types = [(field.type, field.size) for field in probe.key_schema.fields]
    if build.buckets != probe.buckets or build_types != probe_types:
        raise ValueError("os hashes primários devem ter os mesmos buckets e tipos de chave")
