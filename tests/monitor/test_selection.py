import sqlite3
from collections import Counter

import pytest
from small_pool import make_pool

from bench import costs
from bench.runner import counter_snapshot
from minidb.buffer import Area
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
    "student",
    (
        Field("dre", FieldType.INT),
        Field("cr", FieldType.INT, nullable=True),
        Field("name", FieldType.VARCHAR, 20),
    ),
    ("dre",),
)
# cr NULL em alguns alunos, e valores repetidos: um campo NOT UNIQUE
ROWS = [(dre, None if dre % 11 == 0 else dre % 10, "n" * (dre % 20)) for dre in range(400)]
BUCKETS = 8  # poucos buckets para haver cadeias de overflow


def build(pool, organization):
    """Carrega a tabela na organização pedida e devolve a relação e seus índices."""
    if organization == "heap":
        source = HeapFile(pool, "student.heap", SCHEMA)
    elif organization == "bplus-dre":
        source = BPlusFile(pool, "student.dre", SCHEMA, ("dre",), unique=True)
    elif organization == "bplus-cr":
        source = BPlusFile(pool, "student.cr", SCHEMA, ("cr",), unique=False)
    else:
        source = HashFile(pool, "student.hash", SCHEMA, ("dre",), unique=True, buckets=BUCKETS)
    source.create()
    for row in ROWS:
        source.insert(row)
    # o índice secundário guarda o ponteiro físico, ou a chave quando a primária é B+
    by_dre = HashIndex(pool, f"{organization}.dre.idx", SCHEMA, ("dre",), buckets=BUCKETS)
    by_cr = BPlusIndex(
        pool,
        f"{organization}.cr.idx",
        SCHEMA,
        ("cr",),
        primary=source if organization == "bplus-dre" else None,
    )
    by_dre.create()
    by_cr.create()
    source.reset()
    while item := source.scan():
        record_id, row = item
        reference = source.reference(row) if organization == "bplus-dre" else record_id
        if organization != "bplus-dre":
            by_dre.insert(row[0], record_id)
        if row[1] is not None:
            by_cr.insert(row[1], reference)
    pool.force_write()
    pool.clear(Area.DATA, Area.INDEX, Area.WORK)
    return source, by_dre, by_cr


def sqlite(where, params):
    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE student(dre INTEGER PRIMARY KEY, cr INTEGER, name TEXT)")
    db.executemany("INSERT INTO student VALUES (?, ?, ?)", ROWS)
    return Counter(db.execute(f"SELECT * FROM student WHERE {where}", params).fetchall())


def run(selection):
    selection.open()
    try:
        return Counter(iter(selection.next, None))
    finally:
        selection.close()


@pytest.mark.parametrize("organization", ["heap", "bplus-dre", "hash"])
@pytest.mark.parametrize("use_index", [False, True])
def test_equality_matches_sqlite(tmp_path, organization, use_index):
    pool = make_pool(tmp_path)
    source, by_dre, _ = build(pool, organization)
    index = by_dre if use_index and organization == "heap" else None
    for dre in (0, 137, 399, 1000):
        assert run(EqualitySelection(source, ("dre",), dre, index)) == sqlite("dre = ?", (dre,))


def reads(pool, selection):
    pool.clear(Area.DATA, Area.INDEX, Area.WORK)
    before = counter_snapshot(pool)
    run(selection)
    return (counter_snapshot(pool) - before).reads


def test_equality_costs(tmp_path):
    pool = make_pool(tmp_path)
    heap, _, _ = build(pool, "heap")
    tree, _, _ = build(pool, "bplus-dre")
    table, _, _ = build(pool, "hash")
    # o scan UNIQUE para no bloco do registro encontrado
    heap.reset()
    first_block = next(rid.block_no for rid, row in iter(heap.scan, None) if row[0] == 137)
    assert reads(pool, EqualitySelection(heap, ("dre",), 137)) == first_block
    assert (
        reads(pool, EqualitySelection(tree, ("dre",), 137))
        == costs.bplus_primary_unique(tree.height).reads
    )
    # no hash, a busca percorre a cadeia de overflow inteira do bucket
    bucket = next(i for i in range(BUCKETS) if any(r[0] == 137 for _, r in table.bucket(i)))
    chain = {rid.block_no for rid, _ in table.bucket(bucket)}
    assert reads(pool, EqualitySelection(table, ("dre",), 137)) == len(chain)


BOUNDS = [
    (3, 6, True, True, "cr >= ? AND cr <= ?"),
    (3, 6, False, False, "cr > ? AND cr < ?"),
    (None, 2, True, False, "? IS NULL AND cr < ?"),
    (8, None, False, True, "cr > ? AND ? IS NULL"),
]


@pytest.mark.parametrize("organization", ["heap", "bplus-dre", "bplus-cr", "hash"])
@pytest.mark.parametrize("use_index", [False, True])
@pytest.mark.parametrize(("low", "high", "low_inclusive", "high_inclusive", "where"), BOUNDS)
def test_range_matches_sqlite(
    tmp_path, organization, use_index, low, high, low_inclusive, high_inclusive, where
):
    pool = make_pool(tmp_path)
    source, _, by_cr = build(pool, organization)
    selection = RangeSelection(
        source,
        ("cr",),
        low,
        high,
        low_inclusive=low_inclusive,
        high_inclusive=high_inclusive,
        index=by_cr if use_index else None,
    )
    assert run(selection) == sqlite(where, (low, high))
