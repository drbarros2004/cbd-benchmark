import sqlite3
from tempfile import TemporaryDirectory

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from small_pool import make_pool

from bench import costs
from bench.runner import counter_snapshot
from minidb.buffer import Area
from minidb.monitor import ExternalSort
from minidb.storage import Field, FieldType, HeapFile, Schema

SCHEMA = Schema(
    "student",
    (
        Field("id", FieldType.INT),
        Field("cr", FieldType.REAL, nullable=True),
        Field("name", FieldType.VARCHAR, 30),
    ),
    ("id",),
)


def load(pool, rows):
    heap = HeapFile(pool, "student.heap", SCHEMA)
    heap.create()
    for row in rows:
        heap.insert(row)
    pool.force_write()
    pool.clear(Area.DATA, Area.WORK)
    return heap


def sorted_rows(heap):
    sort = ExternalSort(heap, ("cr", "id"))
    sort.open()
    try:
        return list(iter(sort.next, None))
    finally:
        sort.close()


@settings(max_examples=25, deadline=None)
@given(
    crs=st.lists(st.one_of(st.none(), st.floats(0, 10, allow_nan=False)), max_size=200),
    work=st.integers(3, 5),
    blocks_per_page=st.integers(1, 2),
)
def test_sort_matches_sqlite_order(crs, work, blocks_per_page):
    rows = [(i, cr, "x" * (i % 30)) for i, cr in enumerate(crs)]
    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE student(id INTEGER PRIMARY KEY, cr REAL, name TEXT)")
    db.executemany("INSERT INTO student VALUES (?, ?, ?)", rows)
    # no SQLite, como na ordenação externa, NULL vem antes dos demais valores
    expected = db.execute("SELECT * FROM student ORDER BY cr, id").fetchall()
    with TemporaryDirectory() as directory:
        pool = make_pool(directory, work=work, blocks_per_page=blocks_per_page)
        assert sorted_rows(load(pool, rows)) == expected


@pytest.mark.parametrize("rows", [40, 1200])  # uma run só e várias passadas de intercalação
def test_sort_costs_the_formula_with_the_final_run_written(tmp_path, rows):
    work = 3
    pool = make_pool(tmp_path, work=work)
    # tamanho fixo: com registros variáveis, as runs podem ter alguns blocos a mais que a entrada
    heap = load(pool, [(i, (i * 7) % 100 / 10, "x" * 12) for i in range(rows)])
    before = counter_snapshot(pool)
    sort = ExternalSort(heap, ("cr", "id"))
    sort.open()
    opened = counter_snapshot(pool) - before
    sort.close()
    expected = costs.external_sort(heap.data_blocks, work)
    # cada run é um arquivo, e o cabeçalho dela é uma gravação a mais que a fórmula
    runs = len(list(tmp_path.glob("__sort_*")))
    assert (opened.reads, opened.writes) == (expected.reads, expected.writes + runs)
