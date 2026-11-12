import sqlite3
from collections import Counter

from minidb.buffer import LRU, Area, BufferPool
from minidb.monitor import EqualitySelection, RangeSelection
from minidb.storage import (
    BPlusFile,
    BPlusIndex,
    Field,
    FieldType,
    HashFile,
    HashIndex,
    HeapFile,
    Schema,
)

SCHEMA = Schema(
    "sample",
    (
        Field("id", FieldType.INT),
        Field("code", FieldType.INT),
        Field("grp", FieldType.INT),
        Field("name", FieldType.VARCHAR, 20),
    ),
    key=("id",),
    unique=("code",),
)
ROWS = [(i, 1000 + i, i % 5, f"r{i}") for i in range(30)]


def make_pool(tmp_path):
    return BufferPool(
        tmp_path,
        256,
        {area: 4 for area in Area},
        {area: LRU() for area in Area},
    )


def collect(operator):
    result = []
    while (row := operator.next()) is not None:
        result.append(row)
    return result


def sqlite_select(where, params):
    conn = sqlite3.connect(":memory:")
    conn.execute(
        "CREATE TABLE sample(id INTEGER PRIMARY KEY, code INTEGER UNIQUE, grp INTEGER, name TEXT)"
    )
    conn.executemany("INSERT INTO sample VALUES (?, ?, ?, ?)", ROWS)
    result = conn.execute(
        f"SELECT id, code, grp, name FROM sample WHERE {where}", params
    ).fetchall()
    conn.close()
    return result


def load_heap(pool):
    heap = HeapFile(pool, "sample.heap", SCHEMA)
    heap.create()
    for row in reversed(ROWS):
        heap.insert(row)
    pool.force_write()
    pool.clear(Area.DATA)
    return heap


def test_equality_scan_and_secondary_hash_match_sqlite(tmp_path):
    pool = make_pool(tmp_path)
    heap = load_heap(pool)
    expected = sqlite_select("code = ?", (1017,))

    scan = EqualitySelection(heap, ("code",), 1017)
    scan.open()
    assert Counter(collect(scan)) == Counter(expected)
    assert scan.phases["select"].reads > 0
    scan.close()

    index = HashIndex(pool, "code_hash.idx", SCHEMA, ("code",), 7, unique=True)
    index.create()
    heap.reset()
    while item := heap.scan():
        index.insert(item[1], item[0])
    pool.force_write()
    pool.clear(Area.DATA)
    pool.clear(Area.INDEX)

    indexed = EqualitySelection(heap, ("code",), 1017, index=index)
    indexed.open()
    assert collect(indexed) == expected
    indexed.close()
    index.close()
    heap.close()


def test_equality_unique_scan_stops_after_first_match(tmp_path):
    pool = make_pool(tmp_path)
    heap = load_heap(pool)
    selection = EqualitySelection(heap, ("code",), 1029)

    selection.open()
    assert collect(selection) == sqlite_select("code = ?", (1029,))
    assert selection.phases["select"].reads == 1
    selection.close()
    heap.close()


def test_equality_uses_primary_hash_on_unique_field(tmp_path):
    pool = make_pool(tmp_path)
    primary = HashFile(pool, "sample.hash", SCHEMA, ("code",), 7, unique=True)
    primary.create()
    for row in ROWS:
        primary.insert(row)
    pool.force_write()
    pool.clear(Area.DATA)

    selection = EqualitySelection(primary, ("code",), 1022)
    selection.open()
    assert collect(selection) == sqlite_select("code = ?", (1022,))
    selection.close()
    primary.close()


def test_range_scan_and_primary_bplus_match_sqlite(tmp_path):
    pool = make_pool(tmp_path)
    heap = load_heap(pool)
    expected_group = sqlite_select("grp > ? AND grp < ?", (1, 4))
    scan = RangeSelection(
        heap,
        ("grp",),
        1,
        4,
        low_inclusive=False,
        high_inclusive=False,
    )
    scan.open()
    assert Counter(collect(scan)) == Counter(expected_group)
    scan.close()
    heap.close()

    primary = BPlusFile(pool, "sample.bpt", SCHEMA, ("code",), unique=True)
    primary.create()
    for row in reversed(ROWS):
        primary.insert(row)
    pool.force_write()
    pool.clear(Area.DATA)
    selection = RangeSelection(primary, ("code",), 1010, 1015)
    selection.open()
    assert collect(selection) == sqlite_select("code BETWEEN ? AND ?", (1010, 1015))
    selection.close()
    primary.close()


def test_range_primary_hash_falls_back_to_scan(tmp_path):
    pool = make_pool(tmp_path)
    primary = HashFile(pool, "sample.hash", SCHEMA, ("code",), 7, unique=True)
    primary.create()
    for row in ROWS:
        primary.insert(row)
    pool.force_write()
    pool.clear(Area.DATA)

    selection = RangeSelection(primary, ("code",), 1012, 1018)
    selection.open()
    assert Counter(collect(selection)) == Counter(
        sqlite_select("code BETWEEN ? AND ?", (1012, 1018))
    )
    assert selection.phases["select"].reads > 0
    selection.close()
    primary.close()


def test_range_secondary_bplus_handles_non_unique_field(tmp_path):
    pool = make_pool(tmp_path)
    heap = load_heap(pool)
    index = BPlusIndex(pool, "grp_bplus.idx", SCHEMA, ("grp",))
    index.create()
    heap.reset()
    while item := heap.scan():
        index.insert(item[1], item[0])
    pool.force_write()
    pool.clear(Area.DATA)
    pool.clear(Area.INDEX)

    selection = RangeSelection(heap, ("grp",), 2, 3, index=index)
    selection.open()
    assert Counter(collect(selection)) == Counter(sqlite_select("grp BETWEEN ? AND ?", (2, 3)))
    selection.close()
    index.close()
    heap.close()


def test_range_secondary_bplus_resolves_logical_postings(tmp_path):
    pool = make_pool(tmp_path)
    primary = BPlusFile(pool, "sample.bpt", SCHEMA, ("code",), unique=True)
    primary.create()
    index = BPlusIndex(pool, "grp_bplus.idx", SCHEMA, ("grp",), logical_fields=("code",))
    index.create()
    for row in reversed(ROWS):
        record_id = primary.insert(row)
        index.insert(row, record_id)
    pool.force_write()
    pool.clear(Area.DATA)
    pool.clear(Area.INDEX)

    selection = RangeSelection(primary, ("grp",), 1, 3, index=index)
    selection.open()
    assert Counter(collect(selection)) == Counter(sqlite_select("grp BETWEEN ? AND ?", (1, 3)))
    selection.close()
    index.close()
    primary.close()


def test_range_scan_ignores_null_values(tmp_path):
    schema = Schema(
        "nullable_sample",
        (Field("id", FieldType.INT), Field("score", FieldType.REAL, nullable=True)),
        key=("id",),
    )
    pool = make_pool(tmp_path)
    heap = HeapFile(pool, "nullable_sample.heap", schema)
    heap.create()
    rows = [(1, None), (2, 4.5), (3, 7.0)]
    for row in rows:
        heap.insert(row)
    pool.force_write()
    pool.clear(Area.DATA)

    selection = RangeSelection(heap, ("score",), high=5.0, high_inclusive=False)
    selection.open()
    assert collect(selection) == [(2, 4.5)]
    selection.close()
    heap.close()
