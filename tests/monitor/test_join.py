import sqlite3
from collections import Counter

from minidb.buffer import LRU, Area, BufferPool
from minidb.monitor import BlockNestedLoopJoin, PartitionHashJoin, SortMergeJoin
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
    _, master, detail, masters, details = make_relations(tmp_path, work_frames=4)
    join = SortMergeJoin(master, detail, ("id",), ("id",), "sm_test")
    join.open()
    result = collect(join)

    assert Counter(result) == Counter(sqlite_join(masters, details))
    assert join.phases["sort"].writes > 0
    assert join.phases["join"].reads > 0
    join.close()
    master.close()
    detail.close()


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
