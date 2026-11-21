import sqlite3
from collections import Counter
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from small_pool import make_pool, temporary_pool

from bench import costs
from minidb.buffer import Area
from minidb.monitor import BlockNestedLoopJoin, PartitionHashJoin, SortMergeJoin
from minidb.storage import BPlusFile, BPlusIndex, Field, FieldType, HashFile, HeapFile, Schema

MASTER = Schema(
    "master", (Field("id", FieldType.INT), Field("name", FieldType.VARCHAR, 30)), ("id",)
)
DETAIL = Schema(
    "detail",
    (
        Field("seq", FieldType.INT),
        Field("id", FieldType.INT, nullable=True),
        Field("note", FieldType.VARCHAR, 30),
    ),
    ("seq",),
)
SQL = (
    "SELECT master.id, master.name, detail.seq, detail.note "
    "FROM master JOIN detail ON master.id = detail.id"
)


def load(pool, masters, details, master_file=None, detail_file=None):
    master = master_file or HeapFile(pool, "master.heap", MASTER)
    detail = detail_file or HeapFile(pool, "detail.heap", DETAIL)
    for relation, data in ((master, masters), (detail, details)):
        relation.create()
        for row in data:
            relation.insert(row)
    pool.force_write()
    pool.clear(Area.DATA, Area.WORK)
    return master, detail


def sqlite_join(masters, details):
    db = sqlite3.connect(":memory:")
    db.execute("CREATE TABLE master(id INTEGER PRIMARY KEY, name TEXT)")
    db.execute("CREATE TABLE detail(seq INTEGER PRIMARY KEY, id INTEGER, note TEXT)")
    db.executemany("INSERT INTO master VALUES (?, ?)", masters)
    db.executemany("INSERT INTO detail VALUES (?, ?, ?)", details)
    return Counter(db.execute(SQL).fetchall())


def run(join, to_query=lambda row: row):
    """Executa a junção e devolve o multiconjunto com as colunas na ordem da consulta."""
    join.open()
    try:
        return Counter(to_query(row) for row in iter(join.next, None))
    finally:
        join.close()


def detail_first(row):
    # (seq, id, note) da detalhe seguido de (name) da mestre
    seq, id_, note, name = row
    return id_, name, seq, note


# com a mestre à esquerda, a linha já sai como master.id, master.name, detail.seq, detail.note
JOINS = {
    "nested-loop": (lambda m, d: BlockNestedLoopJoin(m, d, ("id",), ("id",)), None),
    "sort-merge": (lambda m, d: SortMergeJoin(m, d, ("id",), ("id",)), None),
    "partition-hash": (lambda m, d: PartitionHashJoin(m, d, ("id",), ("id",)), None),
    # a detalhe como construção passa de M - 1 blocos e exercita o reparticionamento
    "partition-hash, detail build": (
        lambda m, d: PartitionHashJoin(d, m, ("id",), ("id",)),
        detail_first,
    ),
}


@pytest.mark.parametrize("name", JOINS)
@settings(max_examples=25, deadline=None)
@given(
    ids=st.sets(st.integers(0, 60), max_size=40),
    fks=st.lists(st.one_of(st.none(), st.integers(0, 70)), max_size=150),
    work=st.integers(3, 5),
)
def test_join_matches_sqlite(name, ids, fks, work):
    masters = [(i, "m" * (i % 25)) for i in sorted(ids)]
    details = [(seq, fk, "d" * (seq % 25)) for seq, fk in enumerate(fks)]
    make_join, to_query = JOINS[name]
    with temporary_pool(work=work) as pool:
        master, detail = load(pool, masters, details)
        result = run(make_join(master, detail), to_query or (lambda row: row))
        assert result == sqlite_join(masters, details)


def temp_files(directory, name):
    return len(list(Path(directory).glob(f"{name}*")))


def measured(pool, join):
    pool.force_write()
    pool.clear(Area.DATA, Area.INDEX, Area.WORK)
    before = pool.io_stats()
    join.open()
    after_open = pool.io_stats()
    while join.next() is not None:
        pass
    join.close()
    pool.force_write()
    return after_open - before, pool.io_stats() - after_open


# registros de tamanho fixo: com tamanho variável, as runs e as partições, gravadas em
# sequência, podem ocupar alguns blocos a mais que o heap de entrada
MASTERS = [(i, "m" * 12) for i in range(300)]
DETAILS = [(seq, seq % 300, "d" * 12) for seq in range(1200)]
WORK = 6


@pytest.fixture
def relations(tmp_path):
    pool = make_pool(tmp_path, work=WORK)
    master, detail = load(pool, MASTERS, DETAILS)
    return tmp_path, pool, master, detail


def test_nested_loop_costs_the_formula(relations):
    _, pool, master, detail = relations
    opened, consumed = measured(pool, BlockNestedLoopJoin(master, detail, ("id",), ("id",)))
    expected = costs.block_nested_loop(master.data_blocks, detail.data_blocks, WORK)
    assert (opened.reads, consumed.reads, consumed.writes) == (0, expected.reads, 0)


def test_sort_merge_open_costs_the_sorts_and_next_reads_the_runs(relations):
    directory, pool, master, detail = relations
    opened, consumed = measured(pool, SortMergeJoin(master, detail, ("id",), ("id",)))
    left = costs.external_sort(master.data_blocks, WORK)
    right = costs.external_sort(detail.data_blocks, WORK)
    # cada run é um arquivo, e o cabeçalho dela é uma gravação a mais que a fórmula
    assert opened.reads == left.reads + right.reads
    assert opened.writes == left.writes + right.writes + temp_files(directory, "__sort_merge")
    assert consumed.reads == master.data_blocks + detail.data_blocks


def test_partition_hash_writes_each_partition_block_once(tmp_path):
    work = 10  # a mestre cabe em uma passada de particionamento: partições de até M - 1 blocos
    pool = make_pool(tmp_path, work=work)
    master, detail = load(pool, MASTERS, DETAILS)
    assert master.data_blocks <= (work - 1) ** 2
    opened, consumed = measured(pool, PartitionHashJoin(master, detail, ("id",), ("id",)))
    blocks = master.data_blocks + detail.data_blocks
    headers = temp_files(tmp_path, "__partition_hash")
    # Silberschatz, p. 716: no máximo um bloco parcial por partição em cada relação
    partial = 2 * (work - 1)
    assert opened.reads == blocks
    assert blocks + headers <= opened.writes <= blocks + partial + headers
    assert blocks <= consumed.reads <= blocks + partial
    assert consumed.writes == 0


def test_partition_hash_falls_back_to_nested_loop_on_repeated_keys(tmp_path):
    # todos os registros da construção com a mesma chave: o hash não os separa
    masters = [(7, "m")]
    details = [(seq, 7, "d" * 20) for seq in range(200)]
    pool = make_pool(tmp_path, work=3)
    master, detail = load(pool, masters, details)
    assert detail.data_blocks > pool.frames(Area.WORK) - 1
    result = run(PartitionHashJoin(detail, master, ("id",), ("id",)), detail_first)
    assert result == sqlite_join(masters, details)


def test_sort_merge_reads_primary_bplus_in_order_without_sorting_it(tmp_path):
    pool = make_pool(tmp_path, work=WORK)
    tree = BPlusFile(pool, "master.bplus", MASTER, ("id",), unique=True)
    master, detail = load(pool, list(reversed(MASTERS)), DETAILS, master_file=tree)
    join = SortMergeJoin(master, detail, ("id",), ("id",), left_ordered=True)
    opened, _ = measured(pool, join)
    assert opened.reads == costs.external_sort(detail.data_blocks, WORK).reads
    assert run(join) == sqlite_join(MASTERS, DETAILS)


def test_sort_merge_reads_detail_through_secondary_index_without_sorting_it(tmp_path):
    pool = make_pool(tmp_path, work=WORK)
    details = [(seq, None if seq % 7 == 0 else fk, note) for seq, fk, note in DETAILS]
    master, detail = load(pool, MASTERS, details)
    index = BPlusIndex(pool, "detail.idx.id", DETAIL, ("id",))
    index.create()
    detail.reset()
    for record_id, row in iter(detail.scan, None):
        index.insert(row[1], record_id)
    join = SortMergeJoin(master, detail, ("id",), ("id",), right_index=index)
    opened, _ = measured(pool, join)
    # só a mestre é ordenada: a detalhe sai do índice, em ordem de chave
    assert opened.reads == costs.external_sort(master.data_blocks, WORK).reads
    assert temp_files(tmp_path, "__sort_merge_right") == 0
    assert run(join) == sqlite_join(MASTERS, details)


def test_partition_hash_without_partitions_when_build_fits_in_memory(tmp_path):
    pool = make_pool(tmp_path, work=WORK)
    masters = MASTERS[:40]
    master, detail = load(pool, masters, DETAILS)
    assert master.data_blocks <= WORK - 1
    opened, consumed = measured(pool, PartitionHashJoin(master, detail, ("id",), ("id",)))
    # n_h = 0: a construção vai para a tabela em memória e a sondagem é lida uma vez
    assert (opened.reads, opened.writes) == (master.data_blocks, 0)
    assert (consumed.reads, consumed.writes) == (detail.data_blocks, 0)
    assert temp_files(tmp_path, "__partition_hash") == 0
    result = run(PartitionHashJoin(master, detail, ("id",), ("id",)))
    assert result == sqlite_join(masters, DETAILS)


def test_partition_hash_reuses_primary_hash_buckets(tmp_path):
    pool = make_pool(tmp_path, work=WORK)
    master = HashFile(pool, "master.hash", MASTER, ("id",), unique=True, buckets=40)
    detail = HashFile(pool, "detail.hash", DETAIL, ("id",), unique=False, buckets=40)
    details = [row for row in DETAILS if row[1] is not None]
    master, detail = load(pool, MASTERS, details, master, detail)
    join = PartitionHashJoin(master, detail, ("id",), ("id",), reuse_primary_hash=True)
    opened, consumed = measured(pool, join)
    # os buckets são lidos uma vez; o diretório de cada hash não é bucket
    directory = 1
    expected = costs.partition_hash_join(
        master.data_blocks - directory,
        detail.data_blocks - directory,
        WORK,
        reused_primary_hash=True,
    )
    assert (opened.reads, opened.writes) == (0, 0)
    assert (consumed.reads, consumed.writes) == (expected.reads, 0)
    assert run(join) == sqlite_join(MASTERS, details)
