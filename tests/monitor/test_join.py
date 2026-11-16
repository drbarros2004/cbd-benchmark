import sqlite3
from collections import Counter

from minidb.buffer import LRU, MRU, Area, BufferPool
from minidb.monitor import BlockNestedLoopJoin, PartitionHashJoin, SortMergeJoin, counter_snapshot
from minidb.storage import Field, FieldType, HeapFile, Schema

MASTER = Schema(
    "master",
    (Field("id", FieldType.INT), Field("name", FieldType.VARCHAR, 20)),
    key=("id",),
)
DETAIL = Schema(
    "detail",
    (
        Field("id", FieldType.INT),
        Field("seq", FieldType.INT),
        Field("value", FieldType.VARCHAR, 20),
    ),
    key=("id", "seq"),
)


def make_relations(tmp_path, work_frames=4):
    frames = {area: 3 for area in Area}
    frames[Area.WORK] = work_frames
    pool = BufferPool(tmp_path, 128, frames, {area: LRU() for area in Area})
    master = HeapFile(pool, "master.heap", MASTER)
    detail = HeapFile(pool, "detail.heap", DETAIL)
    master.create()
    detail.create()
    masters = [(i, f"m{i}") for i in range(12)]
    details = [(i % 12, i, f"d{i}-" + "x" * 8) for i in range(36)]
    for row in reversed(masters):
        master.insert(row)
    for row in reversed(details):
        detail.insert(row)
    pool.force_write()
    pool.clear(Area.DATA)
    return pool, master, detail, masters, details


def sqlite_join(masters, details):
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE master(id INTEGER PRIMARY KEY, name TEXT NOT NULL)")
    conn.execute(
        "CREATE TABLE detail(id INTEGER NOT NULL, seq INTEGER NOT NULL, value TEXT NOT NULL, "
        "PRIMARY KEY(id, seq))"
    )
    conn.executemany("INSERT INTO master VALUES (?, ?)", masters)
    conn.executemany("INSERT INTO detail VALUES (?, ?, ?)", details)
    result = conn.execute(
        "SELECT master.id, master.name, detail.seq, detail.value FROM master JOIN detail USING(id)"
    ).fetchall()
    conn.close()
    return result


def collect(operator):
    result = []
    while row := operator.next():
        result.append(row)
    return result


def test_block_nested_loop_matches_sqlite_multiset_and_respects_m(tmp_path):
    pool, master, detail, masters, details = make_relations(tmp_path, work_frames=4)
    join = BlockNestedLoopJoin(master, detail, ("id",), ("id",))
    join.open()
    result = collect(join)

    assert Counter(result) == Counter(sqlite_join(masters, details))
    assert join.max_outer_blocks <= pool.frames(Area.WORK) - 2
    join.close()
    master.close()
    detail.close()


def test_block_nested_loop_preserves_multiple_outer_rows_for_same_key(tmp_path):
    frames = {area: 3 for area in Area}
    frames[Area.WORK] = 4
    pool = BufferPool(tmp_path, 128, frames, {area: LRU() for area in Area})
    outer = HeapFile(pool, "outer.heap", MASTER)
    inner = HeapFile(pool, "inner.heap", DETAIL)
    outer.create()
    inner.create()
    outer_rows = [(1, "first"), (1, "second"), (2, "other")]
    inner_rows = [(1, 10, "detail")]
    for row in outer_rows:
        outer.insert(row)
    for row in inner_rows:
        inner.insert(row)

    join = BlockNestedLoopJoin(outer, inner, ("id",), ("id",))
    join.open()

    assert collect(join) == [(1, "first", 10, "detail"), (1, "second", 10, "detail")]
    join.close()
    outer.close()
    inner.close()


def test_sort_merge_matches_sqlite_multiset_and_separates_phases(tmp_path):
    pool, master, detail, masters, details = make_relations(tmp_path, work_frames=4)
    before = counter_snapshot(pool)
    join = SortMergeJoin(master, detail, ("id",), ("id",), "sm_test")
    join.open()
    result = collect(join)
    join.close()
    total = counter_snapshot(pool) - before

    assert Counter(result) == Counter(sqlite_join(masters, details))
    assert join.phases["sort"].writes > 0
    assert join.phases["join"].reads > 0
    assert join.phases["sort"] + join.phases["join"] == total
    master.close()
    detail.close()


def test_block_nested_loop_uses_work_area_and_mru_reduces_inner_reads(tmp_path):
    # ADR 0007: externa R de 10 blocos na área WORK (M = 4), interna S de 5 blocos em 3 frames DATA
    reads_by_policy = {}
    for label, policy_cls in (("lru", LRU), ("mru", MRU)):
        sub = tmp_path / label
        frames = {Area.DATA: 3, Area.INDEX: 2, Area.CATALOG: 2, Area.WORK: 4}
        policies = {area: LRU() for area in Area} | {Area.DATA: policy_cls()}
        pool = BufferPool(sub, 512, frames, policies)
        outer = HeapFile(pool, "outer.heap", MASTER)
        inner = HeapFile(pool, "inner.heap", DETAIL)
        outer.create()
        inner.create()
        for i in range(250):
            outer.insert((i, "m" * 18))
            if outer.data_blocks == 10 and not outer.has_pending_in_block:
                break
        while outer.data_blocks < 10:
            outer.insert((999, "m" * 18))
        for i in range(125):
            inner.insert((i % 10, i, "d" * 18))
            if inner.data_blocks == 5:
                break
        pool.force_write()
        pool.clear(Area.DATA, Area.WORK)

        join = BlockNestedLoopJoin(outer, inner, ("id",), ("id",))
        join.open()
        collect(join)
        join.close()

        assert pool.pool_stats(Area.WORK).requests > 0
        reads_by_policy[label] = join.phases["join"].reads
        outer.close()
        inner.close()

    assert reads_by_policy["mru"] < reads_by_policy["lru"]


def test_joins_ignore_null_keys_like_sqlite(tmp_path):
    left_schema = Schema(
        "prof",
        (Field("siape", FieldType.INT, nullable=True), Field("name", FieldType.VARCHAR, 20)),
        key=("name",),
    )
    right_schema = Schema(
        "student",
        (Field("dre", FieldType.INT), Field("siape", FieldType.INT, nullable=True)),
        key=("dre",),
    )
    frames = {area: 3 for area in Area}
    frames[Area.WORK] = 4
    pool = BufferPool(tmp_path, 128, frames, {area: LRU() for area in Area})
    left = HeapFile(pool, "prof.heap", left_schema)
    right = HeapFile(pool, "student.heap", right_schema)
    left.create()
    right.create()
    for row in [(None, "sem_siape"), (10, "p10"), (20, "p20")]:
        left.insert(row)
    for row in [(1, None), (2, 10), (3, None), (4, 10)]:
        right.insert(row)

    bnl = BlockNestedLoopJoin(left, right, ("siape",), ("siape",))
    bnl.open()
    assert Counter(collect(bnl)) == Counter([(10, "p10", 2), (10, "p10", 4)])
    bnl.close()

    sm = SortMergeJoin(left, right, ("siape",), ("siape",), "sm_null")
    sm.open()
    assert Counter(collect(sm)) == Counter([(10, "p10", 2), (10, "p10", 4)])
    sm.close()

    ph = PartitionHashJoin(left, right, ("siape",), ("siape",), build_left=True, name="ph_null")
    ph.open()
    assert Counter(collect(ph)) == Counter([(10, "p10", 2), (10, "p10", 4)])
    ph.close()
    left.close()
    right.close()


def test_partition_hash_matches_sqlite_and_repartitions_when_needed(tmp_path):
    pool, master, detail, masters, details = make_relations(tmp_path, work_frames=3)
    join = PartitionHashJoin(
        master,
        detail,
        ("id",),
        ("id",),
        build_left=True,
        name="ph_test",
    )
    join.open()
    result = collect(join)

    assert Counter(result) == Counter(sqlite_join(masters, details))
    assert join.phases["partition"].writes > 0
    assert join.phases["join"].reads > 0
    assert join.max_build_blocks <= pool.frames(Area.WORK) - 1
    join.close()
    master.close()
    detail.close()


def test_partition_hash_skew_fallback_keeps_result_streaming(tmp_path):
    frames = {area: 3 for area in Area}
    frames[Area.WORK] = 3
    pool = BufferPool(tmp_path, 128, frames, {area: LRU() for area in Area})
    left = HeapFile(pool, "left.heap", MASTER)
    right = HeapFile(pool, "right.heap", DETAIL)
    left.create()
    right.create()
    left_rows = [(1, f"m{i}-" + "x" * 10) for i in range(24)]
    right_rows = [(1, i, f"d{i}-" + "x" * 8) for i in range(10)]
    for row in left_rows:
        left.insert(row)
    for row in right_rows:
        right.insert(row)
    pool.force_write()
    pool.clear(Area.DATA)
    assert left.data_blocks > pool.frames(Area.WORK) - 1

    join = PartitionHashJoin(left, right, ("id",), ("id",), build_left=True, name="ph_skew")
    join.open()
    result = collect(join)

    assert len(result) == len(left_rows) * len(right_rows)
    assert join.recursive_repartitions == 1
    assert join.skew_fallbacks == 1
    join.close()
    left.close()
    right.close()


class _OrderedBPlusRelationStub:
    """Relação organizada em B+ que já entrega scan() em ordem da chave."""

    def __init__(self, pool: BufferPool, name: str, schema: Schema, fields: tuple[str, ...]):
        self.pool = pool
        self.schema = schema
        self.fields = fields
        self._heap = HeapFile(pool, name, schema)

    def create(self) -> None:
        self._heap.create()

    def close(self) -> None:
        self._heap.close()

    def insert_sorted(self, rows: list[tuple]) -> None:
        positions = tuple(self.schema.names.index(f) for f in self.fields)
        for row in sorted(rows, key=lambda r: tuple(r[i] for i in positions)):
            self._heap.append(row)

    def reset(self) -> None:
        self._heap.reset()

    def scan(self):
        return self._heap.scan()

    def iter_range(self, low=None, high=None):
        self.reset()
        while item := self.scan():
            yield item


class _HashBucketsRelationStub:
    """Relação organizada em buckets de hash estático respaldados por HeapFile."""

    def __init__(
        self,
        pool: BufferPool,
        name: str,
        schema: Schema,
        fields: tuple[str, ...],
        bucket_count: int,
    ):
        self.pool = pool
        self.schema = schema
        self.fields = fields
        self.bucket_count = bucket_count
        self._positions = tuple(schema.names.index(f) for f in fields)
        self._buckets = [HeapFile(pool, f"{name}_b{b}.heap", schema) for b in range(bucket_count)]

    def create(self) -> None:
        for bucket in self._buckets:
            bucket.create()

    def close(self) -> None:
        for bucket in self._buckets:
            bucket.close()

    def insert(self, row: tuple) -> None:
        key = tuple(row[i] for i in self._positions)
        bucket = sum(hash(v) for v in key) % self.bucket_count
        self._buckets[bucket].insert(row)

    def bucket_blocks(self, bucket: int) -> int:
        return self._buckets[bucket].data_blocks

    def iter_bucket(self, bucket: int):
        target = self._buckets[bucket]
        target.reset()
        while item := target.scan():
            yield item


def test_sort_merge_reuses_primary_bplus_order(tmp_path):
    frames = {area: 4 for area in Area}
    pool = BufferPool(tmp_path, 128, frames, {area: LRU() for area in Area})
    master = _OrderedBPlusRelationStub(pool, "master.bpt", MASTER, ("id",))
    detail = _OrderedBPlusRelationStub(pool, "detail.bpt", DETAIL, ("id",))
    master.create()
    detail.create()
    masters = [(i, f"m{i}") for i in range(12)]
    details = [(i % 12, i, f"d{i}") for i in range(36)]
    master.insert_sorted(masters)
    detail.insert_sorted(details)
    pool.force_write()
    pool.clear(Area.DATA)

    join = SortMergeJoin(
        master,
        detail,
        ("id",),
        ("id",),
        left_ordered=True,
        right_ordered=True,
    )
    join.open()
    assert Counter(collect(join)) == Counter(sqlite_join(masters, details))
    assert join.phases["sort"].reads == 0
    assert join.phases["sort"].writes == 0
    assert join.phases["join"].reads > 0
    join.close()
    master.close()
    detail.close()


def test_partition_hash_reuses_compatible_primary_hash(tmp_path):
    frames = {area: 4 for area in Area}
    pool = BufferPool(tmp_path, 128, frames, {area: LRU() for area in Area})
    master = _HashBucketsRelationStub(pool, "master_h", MASTER, ("id",), 5)
    detail = _HashBucketsRelationStub(pool, "detail_h", DETAIL, ("id",), 5)
    master.create()
    detail.create()
    masters = [(i, f"m{i}") for i in range(12)]
    details = [(i % 12, i, f"d{i}") for i in range(36)]
    for row in masters:
        master.insert(row)
    for row in details:
        detail.insert(row)
    pool.force_write()
    pool.clear(Area.DATA)

    join = PartitionHashJoin(
        master,
        detail,
        ("id",),
        ("id",),
        build_left=True,
        reuse_primary_hash=True,
    )
    join.open()
    assert Counter(collect(join)) == Counter(sqlite_join(masters, details))
    assert join.phases["partition"].reads == 0
    assert join.phases["partition"].writes == 0
    assert join.phases["join"].reads > 0
    join.close()
    master.close()
    detail.close()
