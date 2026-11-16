from collections import Counter

from minidb.buffer import LRU, Area, BufferPool
from minidb.monitor import ExternalSort
from minidb.storage import Field, FieldType, HeapFile, Schema

SCHEMA = Schema(
    "sample",
    (
        Field("id", FieldType.INT),
        Field("group", FieldType.INT),
        Field("name", FieldType.VARCHAR, 30),
    ),
    key=("id",),
)


def make_source(tmp_path, work_frames=4):
    frames = {area: 3 for area in Area}
    frames[Area.WORK] = work_frames
    pool = BufferPool(tmp_path, 128, frames, {area: LRU() for area in Area})
    heap = HeapFile(pool, "sample.heap", SCHEMA)
    heap.create()
    return pool, heap


def test_external_sort_orders_multiset_and_uses_work_runs(tmp_path):
    pool, source = make_source(tmp_path, work_frames=4)
    rows = [(i, (37 - i) % 9, f"row-{i}-" + "x" * 12) for i in range(38)]
    for row in rows:
        source.insert(row)
    pool.force_write()
    pool.clear(Area.DATA)

    sort = ExternalSort(source, ("group", "id"), "sort_test")
    sort.open()
    result = []
    while row := sort.next():
        result.append(row)

    assert result == sorted(rows, key=lambda row: (row[1], row[0]))
    assert Counter(result) == Counter(rows)
    assert sort.max_merge_inputs <= pool.frames(Area.WORK) - 1
    assert sort.phases["run_generation"].writes > 0
    assert sort.phases["merge"].reads > 0
    assert pool.pool_stats(Area.WORK).requests > 0
    sort.close()
    source.close()


def test_external_sort_handles_single_run(tmp_path):
    _, source = make_source(tmp_path, work_frames=4)
    rows = [(3, 2, "c"), (1, 1, "a"), (2, 1, "b")]
    for row in rows:
        source.insert(row)

    sort = ExternalSort(source, ("group", "id"), "sort_single")
    sort.open()

    assert [sort.next(), sort.next(), sort.next(), sort.next()] == [
        (1, 1, "a"),
        (2, 1, "b"),
        (3, 2, "c"),
        None,
    ]
    assert sort.phases["merge"].reads == 0
    sort.close()
    source.close()


def test_external_sort_preserves_order_with_variable_length_rows(tmp_path):
    _, source = make_source(tmp_path, work_frames=4)
    rows = [(i, (73 - i) % 11, "x" * ((i * 17) % 29 + 1)) for i in range(90)]
    for row in rows:
        source.insert(row)

    sort = ExternalSort(source, ("group", "id"), "sort_variable")
    sort.open()
    result = []
    while row := sort.next():
        result.append(row)

    assert result == sorted(rows, key=lambda row: (row[1], row[0]))
    sort.close()
    source.close()


def test_external_sort_handles_nullable_fields(tmp_path):
    schema = Schema(
        "nullable_sample",
        (
            Field("id", FieldType.INT),
            Field("advisor", FieldType.INT, nullable=True),
        ),
        key=("id",),
    )
    frames = {area: 3 for area in Area}
    pool = BufferPool(tmp_path, 128, frames, {area: LRU() for area in Area})
    source = HeapFile(pool, "nullable.heap", schema)
    source.create()
    rows = [(3, 10), (1, None), (4, 5), (2, None)]
    for row in rows:
        source.insert(row)

    sort = ExternalSort(source, ("advisor", "id"), "sort_null")
    sort.open()
    result = []
    while row := sort.next():
        result.append(row)

    assert result == [(1, None), (2, None), (4, 5), (3, 10)]
    sort.close()
    source.close()


def test_external_sort_multi_block_pages_keep_reads_and_reduce_misses(tmp_path):
    rows = [(100 - i, i % 7, f"row-{i:03d}-" + "x" * 12) for i in range(60)]
    snapshots = {}
    for k in (1, 2):
        sub = tmp_path / f"k{k}"
        frames = {area: 4 for area in Area}
        pool = BufferPool(sub, 128, frames, {area: LRU() for area in Area}, blocks_per_page=k)
        source = HeapFile(pool, "sample.heap", SCHEMA)
        source.create()
        for row in rows:
            source.insert(row)
        pool.force_write()
        pool.clear(Area.DATA)

        sort = ExternalSort(source, ("group", "id"), f"sort_k{k}")
        sort.open()
        assert [row for row in iter(sort.next, None)] == sorted(rows, key=lambda r: (r[1], r[0]))
        snapshots[k] = sort.phases["merge"]
        sort.close()
        source.close()

    assert snapshots[2].reads <= snapshots[1].reads
    assert snapshots[2].misses < snapshots[1].misses
    assert snapshots[2].seeks < snapshots[1].seeks
