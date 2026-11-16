"""Junções do Mini Monitor como iteradores open/next/close."""

import hashlib

from minidb.buffer import Area, BufferPool
from minidb.monitor.metrics import CounterSnapshot, counter_snapshot
from minidb.monitor.sort import ExternalSort
from minidb.storage import HeapFile, Schema, encode_record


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
        *,
        left_ordered: bool = False,
        right_ordered: bool = False,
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
        self._left_sort = _sort_if_needed(left, left_fields, f"{name}_left", left_ordered)
        self._right_sort = _sort_if_needed(right, right_fields, f"{name}_right", right_ordered)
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
        self._open_side(self.left, self._left_sort)
        self._open_side(self.right, self._right_sort)
        after_sort = counter_snapshot(self.pool)
        self.phases = {"sort": after_sort - before}
        self._left_row = self._next_side(self.left, self._left_sort)
        self._right_row = self._next_side(self.right, self._right_sort)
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
                    self._right_row = self._next_side(self.right, self._right_sort)
                    return result
                self._left_row = self._next_side(self.left, self._left_sort)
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
                self._left_row = self._next_side(self.left, self._left_sort)
                continue
            right_key = self._right_key(self._right_row)
            if _has_null(right_key):
                self._right_row = self._next_side(self.right, self._right_sort)
                continue
            if left_key < right_key:
                self._left_row = self._next_side(self.left, self._left_sort)
            elif left_key > right_key:
                self._right_row = self._next_side(self.right, self._right_sort)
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
        if self._left_sort is not None:
            self._left_sort.close()
        if self._right_sort is not None:
            self._right_sort.close()
        self._opened = False

    @staticmethod
    def _open_side(source, sorter: ExternalSort | None) -> None:
        if sorter is None:
            source.reset()
        else:
            sorter.open()

    @staticmethod
    def _next_side(source, sorter: ExternalSort | None) -> tuple | None:
        if sorter is not None:
            return sorter.next()
        item = source.scan()
        return None if item is None else item[1]

    def _finish_join_phase(self) -> None:
        if not self._finished and self._join_before is not None:
            self.phases["join"] = counter_snapshot(self.pool) - self._join_before
            self._finished = True

    def _left_key(self, row: tuple) -> tuple:
        return tuple(row[index] for index in self._left_positions)

    def _right_key(self, row: tuple) -> tuple:
        return tuple(row[index] for index in self._right_positions)


class PartitionHashJoin:
    """Grace hash join com partições em disco e reparticionamento recursivo."""

    def __init__(
        self,
        left,
        right,
        left_fields: tuple[str, ...],
        right_fields: tuple[str, ...],
        build_left: bool = True,
        name: str = "__partition_hash",
        *,
        reuse_primary_hash: bool = False,
    ) -> None:
        if left.pool is not right.pool:
            raise ValueError("junção exige as duas relações no mesmo buffer pool")
        self.left = left
        self.right = right
        self.left_fields = left_fields
        self.right_fields = right_fields
        self.build_left = build_left
        self.name = name
        self.reuse_primary_hash = reuse_primary_hash
        self.pool: BufferPool = left.pool
        self._left_positions = _positions(left.schema, left_fields)
        self._right_positions = _positions(right.schema, right_fields)
        if len(self._left_positions) != len(self._right_positions):
            raise ValueError("campos de junção com aridades diferentes")
        key_fields = tuple(left.schema.fields[index] for index in self._left_positions)
        self._key_schema = Schema("__key", key_fields, key=tuple(f.name for f in key_fields))
        if reuse_primary_hash:
            _validate_primary_hash_reuse(left, right, left_fields, right_fields)
        self._drop_right = _duplicate_join_positions(
            left_fields, right_fields, self._right_positions
        )
        self.phases: dict[str, CounterSnapshot] = {}
        self.recursive_repartitions = 0
        self.skew_fallbacks = 0
        self.max_build_blocks = 0
        self._left_parts: list[HeapFile] = []
        self._right_parts: list[HeapFile] = []
        self._iterator = None
        self._join_before: CounterSnapshot | None = None
        self._opened = False
        self._finished = False

    def open(self) -> None:
        """Particiona as duas entradas e prepara a fase de construção/sondagem."""
        if self._opened:
            raise RuntimeError("partition-hash já está aberto")
        frames = self.pool.frames(Area.WORK)
        if frames < 3:
            raise ValueError("partition-hash exige ao menos 3 frames de trabalho")
        partition_count = frames - 1
        before = counter_snapshot(self.pool)
        if self.reuse_primary_hash:
            after_partition = counter_snapshot(self.pool)
            self.phases = {"partition": after_partition - before}
            self.recursive_repartitions = 0
            self.skew_fallbacks = 0
            self.max_build_blocks = 0
            self._left_parts = []
            self._right_parts = []
            self._iterator = self._join_primary_hash_buckets()
            self._join_before = after_partition
            self._opened = True
            self._finished = False
            return
        self._left_parts = self._create_partitions("root_left", self.left.schema, partition_count)
        self._right_parts = self._create_partitions(
            "root_right", self.right.schema, partition_count
        )
        self._partition_source(self.left, self._left_positions, self._left_parts, level=0)
        self._partition_source(self.right, self._right_positions, self._right_parts, level=0)
        self.pool.force_write()
        self.pool.clear(Area.WORK)
        after_partition = counter_snapshot(self.pool)
        self.phases = {"partition": after_partition - before}
        self.recursive_repartitions = 0
        self.skew_fallbacks = 0
        self.max_build_blocks = 0
        self._iterator = self._join_all_partitions()
        self._join_before = after_partition
        self._opened = True
        self._finished = False

    def next(self) -> tuple | None:
        """Devolve a próxima linha produzida pela construção e sondagem."""
        if not self._opened or self._iterator is None:
            raise RuntimeError("partition-hash fechado")
        if self._finished:
            return None
        try:
            return next(self._iterator)
        except StopIteration:
            self._finish_join_phase()
            return None

    def close(self) -> None:
        """Fecha as partições temporárias."""
        if not self._opened:
            raise RuntimeError("partition-hash fechado")
        self._finish_join_phase()
        if self._iterator is not None:
            self._iterator.close()
        for partition in self._left_parts + self._right_parts:
            partition.close()
        self._left_parts = []
        self._right_parts = []
        self._iterator = None
        self._opened = False

    def _join_all_partitions(self):
        for index, (left, right) in enumerate(
            zip(self._left_parts, self._right_parts, strict=True)
        ):
            yield from self._join_pair(left, right, level=1, tag=str(index))

    def _join_primary_hash_buckets(self):
        left = self.left
        right = self.right
        limit = self.pool.frames(Area.WORK) - 1
        build_source = left if self.build_left else right
        for bucket in range(left.bucket_count):
            build_blocks = build_source.bucket_blocks(bucket)
            if build_blocks <= limit:
                self.max_build_blocks = max(self.max_build_blocks, build_blocks)
                yield from self._probe_primary_hash_bucket(left, right, bucket)
                continue
            left_temp = self._materialize_hash_bucket(left, bucket, f"primary_{bucket}_left")
            right_temp = self._materialize_hash_bucket(right, bucket, f"primary_{bucket}_right")
            self.pool.force_write()
            self.pool.clear(Area.WORK)
            try:
                yield from self._join_pair(left_temp, right_temp, level=1, tag=f"primary_{bucket}")
            finally:
                left_temp.close()
                right_temp.close()

    def _probe_primary_hash_bucket(self, left, right, bucket: int):
        build = left if self.build_left else right
        probe = right if self.build_left else left
        build_positions = self._left_positions if self.build_left else self._right_positions
        probe_positions = self._right_positions if self.build_left else self._left_positions
        table: dict[tuple, list[tuple]] = {}
        for _, row in build.iter_bucket(bucket):
            key = tuple(row[index] for index in build_positions)
            if not _has_null(key):
                table.setdefault(key, []).append(row)
        for _, probe_row in probe.iter_bucket(bucket):
            key = tuple(probe_row[index] for index in probe_positions)
            for build_row in table.get(key, ()):
                if self.build_left:
                    yield _combine(build_row, probe_row, self._drop_right)
                else:
                    yield _combine(probe_row, build_row, self._drop_right)

    def _materialize_hash_bucket(self, source, bucket: int, tag: str) -> HeapFile:
        heap = HeapFile(self.pool, f"{self.name}_{tag}.heap", source.schema, area=Area.WORK)
        heap.create()
        for _, row in source.iter_bucket(bucket):
            heap.insert(row)
        return heap

    def _join_pair(self, left: HeapFile, right: HeapFile, level: int, tag: str):
        build = left if self.build_left else right
        limit = self.pool.frames(Area.WORK) - 1
        if build.data_blocks <= limit:
            self.max_build_blocks = max(self.max_build_blocks, build.data_blocks)
            yield from self._probe_pair(left, right)
            return

        count = self.pool.frames(Area.WORK) - 1
        left_parts = self._create_partitions(f"l{level}_{tag}_left", left.schema, count)
        right_parts = self._create_partitions(f"l{level}_{tag}_right", right.schema, count)
        self._partition_source(left, self._left_positions, left_parts, level)
        self._partition_source(right, self._right_positions, right_parts, level)
        self.pool.force_write()
        self.pool.clear(Area.WORK)
        self.recursive_repartitions += 1

        build_parts = left_parts if self.build_left else right_parts
        largest = max((part.data_blocks for part in build_parts), default=0)
        if largest >= build.data_blocks:
            self.skew_fallbacks += 1
            for left_part, right_part in zip(left_parts, right_parts, strict=True):
                yield from self._nested_fallback(left_part, right_part)
        else:
            for index, (left_part, right_part) in enumerate(
                zip(left_parts, right_parts, strict=True)
            ):
                yield from self._join_pair(left_part, right_part, level + 1, f"{tag}_{index}")
        for partition in left_parts + right_parts:
            partition.close()

    def _probe_pair(self, left: HeapFile, right: HeapFile):
        build = left if self.build_left else right
        probe = right if self.build_left else left
        build_positions = self._left_positions if self.build_left else self._right_positions
        probe_positions = self._right_positions if self.build_left else self._left_positions
        table: dict[tuple, list[tuple]] = {}
        build.reset()
        while item := build.scan():
            row = item[1]
            key = tuple(row[index] for index in build_positions)
            table.setdefault(key, []).append(row)

        probe.reset()
        while item := probe.scan():
            probe_row = item[1]
            key = tuple(probe_row[index] for index in probe_positions)
            for build_row in table.get(key, ()):
                if self.build_left:
                    yield _combine(build_row, probe_row, self._drop_right)
                else:
                    yield _combine(probe_row, build_row, self._drop_right)

    def _nested_fallback(self, left: HeapFile, right: HeapFile):
        nested = BlockNestedLoopJoin(left, right, self.left_fields, self.right_fields)
        nested.open()
        try:
            while row := nested.next():
                yield row
        finally:
            nested.close()

    def _create_partitions(self, tag: str, schema, count: int) -> list[HeapFile]:
        result = []
        for index in range(count):
            partition = HeapFile(
                self.pool,
                f"{self.name}_{tag}_p{index}.heap",
                schema,
                area=Area.WORK,
            )
            partition.create()
            result.append(partition)
        return result

    def _partition_source(
        self,
        source,
        positions: tuple[int, ...],
        partitions: list[HeapFile],
        level: int,
    ) -> None:
        source.reset()
        while item := source.scan():
            row = item[1]
            key = tuple(row[index] for index in positions)
            if _has_null(key):
                continue
            partition = self._partition_number(key, len(partitions), level)
            partitions[partition].insert(row)

    def _partition_number(self, key: tuple, count: int, level: int) -> int:
        encoded = encode_record(self._key_schema, key)
        digest = hashlib.blake2b(level.to_bytes(4, "little") + encoded, digest_size=8).digest()
        return int.from_bytes(digest, "little") % count

    def _finish_join_phase(self) -> None:
        if not self._finished and self._join_before is not None:
            self.phases["join"] = counter_snapshot(self.pool) - self._join_before
            self._finished = True


def _positions(schema, fields: tuple[str, ...]) -> tuple[int, ...]:
    if not fields:
        raise ValueError("junção exige ao menos um campo")
    positions = {field: index for index, field in enumerate(schema.names)}
    try:
        return tuple(positions[field] for field in fields)
    except KeyError as error:
        raise ValueError(f"campo de junção inexistente: {error.args[0]}") from None


def _sort_if_needed(source, fields: tuple[str, ...], name: str, ordered: bool):
    if not ordered:
        return ExternalSort(source, fields, name)
    if getattr(source, "fields", None) != fields or not hasattr(source, "iter_range"):
        raise ValueError("entrada marcada como ordenada exige B+ primária no campo da junção")
    return None


def _validate_primary_hash_reuse(left, right, left_fields, right_fields) -> None:
    if not (hasattr(left, "iter_bucket") and hasattr(right, "iter_bucket")):
        raise ValueError("reuso de partições exige hash primário nos dois lados")
    if (
        getattr(left, "fields", None) != left_fields
        or getattr(right, "fields", None) != right_fields
    ):
        raise ValueError("hash primário deve usar os campos da junção")
    if left.bucket_count != right.bucket_count:
        raise ValueError("hashes primários devem ter o mesmo número de buckets")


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
