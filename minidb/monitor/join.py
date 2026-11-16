"""Junções do Mini Monitor como iteradores open/next/close."""

from minidb.buffer import Area, BufferPool
from minidb.monitor.metrics import CounterSnapshot, counter_snapshot
from minidb.monitor.sort import ExternalSort


class BlockNestedLoopJoin:
    """Nested-loop em blocos com até M-2 blocos copiados da relação externa."""

    def __init__(
        self,
        outer,
        inner,
        outer_fields: tuple[str, ...],
        inner_fields: tuple[str, ...],
    ) -> None:
        if outer.pool is not inner.pool:
            raise ValueError("junção exige as duas relações no mesmo buffer pool")
        self.outer = outer
        self.inner = inner
        self.pool: BufferPool = outer.pool
        self._outer_positions = _positions(outer.schema, outer_fields)
        self._inner_positions = _positions(inner.schema, inner_fields)
        if len(self._outer_positions) != len(self._inner_positions):
            raise ValueError("campos de junção com aridades diferentes")
        self._drop_inner = _duplicate_join_positions(
            outer_fields, inner_fields, self._inner_positions
        )
        self.max_outer_blocks = 0
        self._opened = False
        self._lookahead = None
        self._outer_rows: list[tuple] = []
        self._outer_by_key: dict[tuple, list[tuple]] = {}
        self._matching_outer_rows: list[tuple] = []
        self._inner_row: tuple | None = None
        self._outer_index = 0

    def open(self) -> None:
        """Inicializa os cursores sem materializar o resultado."""
        if self._opened:
            raise RuntimeError("nested-loop já está aberto")
        if self.pool.frames(Area.WORK) < 3:
            raise ValueError("nested-loop em blocos exige ao menos 3 frames de trabalho")
        self.outer.reset()
        self.inner.reset()
        self.max_outer_blocks = 0
        self._lookahead = None
        self._outer_rows = []
        self._outer_by_key = {}
        self._matching_outer_rows = []
        self._inner_row = None
        self._outer_index = 0
        self._opened = True

    def next(self) -> tuple | None:
        """Devolve a próxima linha da junção."""
        if not self._opened:
            raise RuntimeError("nested-loop fechado")
        while True:
            if not self._outer_rows:
                if not self._load_outer_group():
                    return None
                self.inner.reset()
                self._inner_row = None
                self._matching_outer_rows = []
                self._outer_index = 0

            if self._inner_row is None:
                item = self.inner.scan()
                if item is None:
                    self._outer_rows = []
                    self._outer_by_key = {}
                    continue
                self._inner_row = item[1]
                self._matching_outer_rows = self._outer_by_key.get(
                    self._inner_key(self._inner_row), []
                )
                self._outer_index = 0

            while self._outer_index < len(self._matching_outer_rows):
                outer_row = self._matching_outer_rows[self._outer_index]
                self._outer_index += 1
                return _combine(outer_row, self._inner_row, self._drop_inner)
            self._inner_row = None
            self._matching_outer_rows = []

    def close(self) -> None:
        """Libera o estado copiado dos cursores."""
        if not self._opened:
            raise RuntimeError("nested-loop fechado")
        self._outer_rows = []
        self._outer_by_key = {}
        self._matching_outer_rows = []
        self._lookahead = None
        self._inner_row = None
        self._opened = False

    def _load_outer_group(self) -> bool:
        limit = self.pool.frames(Area.WORK) - 2
        rows = []
        blocks = set()
        item = self._lookahead
        self._lookahead = None
        while True:
            if item is None:
                item = self.outer.scan()
            if item is None:
                break
            record_id, row = item
            if record_id.block_no not in blocks and len(blocks) == limit:
                self._lookahead = item
                break
            blocks.add(record_id.block_no)
            rows.append(row)
            item = None
        self._outer_rows = rows
        self._outer_by_key = {}
        for row in rows:
            key = self._outer_key(row)
            if not _has_null(key):
                self._outer_by_key.setdefault(key, []).append(row)
        self.max_outer_blocks = max(self.max_outer_blocks, len(blocks))
        return bool(rows)

    def _outer_key(self, row: tuple) -> tuple:
        return tuple(row[index] for index in self._outer_positions)

    def _inner_key(self, row: tuple) -> tuple:
        return tuple(row[index] for index in self._inner_positions)


class SortMergeJoin:
    """Sort-merge mestre-detalhe com a chave UNIQUE na relação esquerda."""

    def __init__(
        self,
        left,
        right,
        left_fields: tuple[str, ...],
        right_fields: tuple[str, ...],
        name: str = "__sort_merge",
    ) -> None:
        if left.pool is not right.pool:
            raise ValueError("junção exige as duas relações no mesmo buffer pool")
        self.left = left
        self.right = right
        self.pool: BufferPool = left.pool
        self._left_positions = _positions(left.schema, left_fields)
        self._right_positions = _positions(right.schema, right_fields)
        if len(self._left_positions) != len(self._right_positions):
            raise ValueError("campos de junção com aridades diferentes")
        self._drop_right = _duplicate_join_positions(
            left_fields, right_fields, self._right_positions
        )
        self._left_sort = ExternalSort(left, left_fields, f"{name}_left")
        self._right_sort = ExternalSort(right, right_fields, f"{name}_right")
        self.phases: dict[str, CounterSnapshot] = {}
        self._left_row: tuple | None = None
        self._right_row: tuple | None = None
        self._matching_left: tuple | None = None
        self._matching_key: tuple | None = None
        self._join_before: CounterSnapshot | None = None
        self._opened = False
        self._finished = False

    def open(self) -> None:
        """Ordena as duas entradas e posiciona a intercalação."""
        if self._opened:
            raise RuntimeError("sort-merge já está aberto")
        before = counter_snapshot(self.pool)
        self._left_sort.open()
        self._right_sort.open()
        after_sort = counter_snapshot(self.pool)
        self.phases = {"sort": after_sort - before}
        self._left_row = self._left_sort.next()
        self._right_row = self._right_sort.next()
        self._matching_left = None
        self._matching_key = None
        self._join_before = counter_snapshot(self.pool)
        self._opened = True
        self._finished = False

    def next(self) -> tuple | None:
        """Devolve a próxima linha casada em ordem da chave de junção."""
        if not self._opened:
            raise RuntimeError("sort-merge fechado")
        if self._finished:
            return None
        while self._left_row is not None and self._right_row is not None:
            if self._matching_left is not None:
                right_key = self._right_key(self._right_row)
                if right_key == self._matching_key:
                    result = _combine(self._matching_left, self._right_row, self._drop_right)
                    self._right_row = self._right_sort.next()
                    return result
                self._left_row = self._left_sort.next()
                if (
                    self._left_row is not None
                    and self._left_key(self._left_row) == self._matching_key
                ):
                    raise ValueError(
                        "sort-merge obrigatório exige chave UNIQUE na relação esquerda"
                    )
                self._matching_left = None
                self._matching_key = None
                continue

            left_key = self._left_key(self._left_row)
            if _has_null(left_key):
                self._left_row = self._left_sort.next()
                continue
            right_key = self._right_key(self._right_row)
            if _has_null(right_key):
                self._right_row = self._right_sort.next()
                continue
            if left_key < right_key:
                self._left_row = self._left_sort.next()
            elif left_key > right_key:
                self._right_row = self._right_sort.next()
            else:
                self._matching_left = self._left_row
                self._matching_key = left_key

        self._finish_join_phase()
        return None

    def close(self) -> None:
        """Fecha as duas ordenações temporárias."""
        if not self._opened:
            raise RuntimeError("sort-merge fechado")
        self._finish_join_phase()
        self._left_sort.close()
        self._right_sort.close()
        self._opened = False

    def _finish_join_phase(self) -> None:
        if not self._finished and self._join_before is not None:
            self.phases["join"] = counter_snapshot(self.pool) - self._join_before
            self._finished = True

    def _left_key(self, row: tuple) -> tuple:
        return tuple(row[index] for index in self._left_positions)

    def _right_key(self, row: tuple) -> tuple:
        return tuple(row[index] for index in self._right_positions)


def _positions(schema, fields: tuple[str, ...]) -> tuple[int, ...]:
    if not fields:
        raise ValueError("junção exige ao menos um campo")
    positions = {field: index for index, field in enumerate(schema.names)}
    try:
        return tuple(positions[field] for field in fields)
    except KeyError as error:
        raise ValueError(f"campo de junção inexistente: {error.args[0]}") from None


def _duplicate_join_positions(
    left_fields: tuple[str, ...], right_fields: tuple[str, ...], right_positions: tuple[int, ...]
) -> set[int]:
    return {
        position
        for left, right, position in zip(left_fields, right_fields, right_positions, strict=True)
        if left == right
    }


def _combine(left: tuple, right: tuple, drop_right: set[int]) -> tuple:
    return left + tuple(value for index, value in enumerate(right) if index not in drop_right)


def _has_null(key: tuple) -> bool:
    return any(value is None for value in key)
