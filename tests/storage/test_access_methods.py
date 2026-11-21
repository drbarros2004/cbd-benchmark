from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from test_record_heap import make_pool

from minidb.buffer import Area
from minidb.storage import BPlusFile, BPlusIndex, Field, FieldType, HashFile, HashIndex, Schema
from minidb.storage.record import max_encoded_size

SCHEMA = Schema("sample", (Field("id", FieldType.INT), Field("group", FieldType.INT)), ("id",))


def check_tree(tree):
    leaves = []

    def visit(number, depth, lower=None, upper=None):
        node = tree._read_node(number)
        keys = tree._keys(node)
        if node.leaf:
            used = sum(len(row) + 4 for row in node.rows)
            capacity = tree.pool.block_size - 9
            assert used <= capacity
            if depth:
                # A divisão respeita registros inteiros de tamanho variável.
                largest = max_encoded_size(tree.schema) + 4
                assert node.rows
                assert used >= max(0, (capacity - largest) // 2)
        else:
            assert len(keys) <= tree._capacity(node)
            if depth:
                assert len(keys) >= tree._minimum(node)
        assert keys == sorted(keys)
        assert all(lower is None or lower <= key for key in keys)
        assert all(upper is None or key <= upper for key in keys)
        if node.leaf:
            leaves.append((number, node.link, depth))
        else:
            assert keys
            limits = [lower, *keys, upper]
            for i, child in enumerate(node.children()):
                visit(child, depth + 1, limits[i], limits[i + 1])

    visit(1, 0)
    assert len({depth for _, _, depth in leaves}) == 1
    assert [link for _, link, _ in leaves] == [number for number, _, _ in leaves[1:]] + [0]


@given(st.lists(st.integers(-5, 5), min_size=45, max_size=75))
@settings(max_examples=20, deadline=None)
def test_bplus_occupancy_links_and_range_after_insert_and_delete(keys):
    with TemporaryDirectory() as directory:
        pool = make_pool(Path(directory), block_size=64)
        tree = BPlusFile(pool, "tree", SCHEMA, ("group",), unique=False)
        tree.create()
        rows = [(i, key) for i, key in enumerate(keys)]
        for row in rows:
            tree.insert(row)
        assert tree.height >= 3
        check_tree(tree)

        expected = {row for row in rows if -2 <= row[1] <= 2}
        assert {row for _, row in tree.find_ordered(-2, 2)} == expected
        ordered_keys = [row[1] for _, row in tree.find_ordered()]
        assert ordered_keys == sorted(keys)

        remaining = set(rows)
        for key in set(keys):
            while (item := tree.find(key)) is not None:
                tree.delete(item[0])
                remaining.remove(item[1])
                check_tree(tree)
                assert {row for _, row in tree.find_ordered()} == remaining
        assert list(tree.find_ordered()) == []
        assert tree.height == 1
        tree.close()


def test_hash_search_and_delete_through_overflow(tmp_path):
    pool = make_pool(tmp_path, block_size=64)
    table = HashFile(pool, "hash", SCHEMA, ("group",), buckets=1, unique=False)
    table.create()
    ids = [table.insert((i, i % 2)) for i in range(25)]
    assert ids[-1].block_no > ids[0].block_no
    table.close()

    table.open()
    assert [row for _, row in table.find_all(0)] == [(i, 0) for i in range(0, 25, 2)]
    table.delete(ids[-1])
    assert [row for _, row in table.find_all(0)] == [(i, 0) for i in range(0, 24, 2)]
    assert table.read(ids[-2]) == (23, 1)
    table.close()


@pytest.mark.parametrize("kind", [HashFile, BPlusFile])
def test_primary_unique_rejects_duplicate_keys(tmp_path, kind):
    pool = make_pool(tmp_path)
    parameters = {"buckets": 1} if kind is HashFile else {}
    table = kind(pool, "unique", SCHEMA, ("id",), unique=True, **parameters)
    table.create()
    table.insert((1, 2))
    with pytest.raises(ValueError, match="duplicada"):
        table.insert((1, 3))
    assert [row for _, row in table.find_all(1)] == [(1, 2)]
    table.close()


def test_bplus_index_lists_every_reference_in_insertion_order(tmp_path):
    from minidb.storage import RecordId

    pool = make_pool(tmp_path, block_size=64)
    index = BPlusIndex(pool, "idx", SCHEMA, ("group",))
    index.create()
    pointers = [RecordId(i % 4 + 1, i) for i in range(27)]
    for i, pointer in enumerate(pointers):
        index.insert(7, pointer)
        index.insert(20 + i, pointer)
    index.close()

    index.open()
    assert list(index.find_ordered(7, 7)) == [((7,), pointer) for pointer in pointers]
    index.delete(7, pointers[12])
    assert list(index.find_all(7)) == pointers[:12] + pointers[13:]
    index.close()


def test_bplus_counts_levels_and_index_range_counts_leaves_and_lists(tmp_path):
    from minidb.storage import RecordId

    pool = make_pool(tmp_path, block_size=64)
    tree = BPlusFile(pool, "tree", SCHEMA, ("id",), unique=True)
    index = BPlusIndex(pool, "idx", SCHEMA, ("group",))
    tree.create()
    index.create()
    for i in range(40):
        tree.insert((i, i % 20))
        index.insert(i % 20, RecordId(1, i))
    levels = index.level_blocks()
    assert sum(tree.level_blocks()) == tree.data_blocks
    assert len(levels) == index.height >= 3
    # cada um dos 20 valores tem a sua lista de ponteiros, com duas referências num bloco
    assert sum(levels) + 20 == index.data_blocks
    assert index.range_blocks() == levels[-1] + 20
    leaves = {record_id.block_no for record_id, _ in index._file.find_ordered(5, 9)}
    assert index.range_blocks(5, 9) == len(leaves) + 5


def test_hash_index_resolves_heap_pointers_in_index_area(tmp_path):
    from minidb.storage import HeapFile

    pool = make_pool(tmp_path, block_size=64)
    heap = HeapFile(pool, "heap", SCHEMA)
    heap.create()
    index = HashIndex(pool, "idx", SCHEMA, ("id",), buckets=1)
    index.create()
    for i in range(20):
        index.insert(i, heap.insert((i, 3)))
    pool.force_write()
    pool.clear(Area.INDEX)
    before = pool.pool_stats(Area.INDEX).misses
    assert heap.read(index.find_all(19)[0]) == (19, 3)
    assert pool.pool_stats(Area.INDEX).misses - before > 1
    index.delete(19, index.find_all(19)[0])
    assert index.find_all(19) == []
    index.close()
    heap.close()


@pytest.mark.parametrize("unique", [True, False])
def test_bplus_index_logical_reference_survives_primary_leaf_splits(tmp_path, unique):
    pool = make_pool(tmp_path, block_size=64)
    fields = ("id",) if unique else ("group",)
    tree = BPlusFile(pool, "primary", SCHEMA, fields, unique=unique)
    other_field = "group" if unique else "id"
    index = BPlusIndex(pool, "secondary", SCHEMA, (other_field,), primary=tree)
    tree.create()
    index.create()
    for i in reversed(range(30)):
        tree.insert((i, 3))
        secondary = 3 if unique else i
        reference = tree.reference((i, 3))
        index.insert(secondary, reference)
    tree.close()
    index.close()
    tree.open()
    index.open()
    references = list(index.find_all(3 if unique else 29))
    assert len(references) == (30 if unique else 1)
    for reference in references:
        assert tree.read(reference) == (reference[-1], 3)
    index.close()
    tree.close()


def test_hash_reopens_with_persisted_bucket_count(tmp_path):
    pool = make_pool(tmp_path, block_size=64)
    table = HashFile(pool, "hash", SCHEMA, ("id",), buckets=7, unique=True)
    table.create()
    for i in range(-20, 25):
        table.insert((i, 2))
    table.close()
    reopened = HashFile(pool, "hash", SCHEMA, ("id",), buckets=1, unique=True)
    reopened.open()
    assert reopened.buckets == 7
    for i in range(-20, 25):
        assert reopened.find(i)[1] == (i, 2)
    rows = []
    reopened.reset()
    while item := reopened.scan():
        rows.append(item[1])
    assert sorted(rows) == [(i, 2) for i in range(-20, 25)]
    reopened.close()


@pytest.mark.parametrize("kind", [HashFile, HashIndex])
def test_hash_requires_explicit_bucket_count(tmp_path, kind):
    parameters = {"unique": True} if kind is HashFile else {}
    with pytest.raises(TypeError, match="buckets"):
        kind(make_pool(tmp_path), "hash", SCHEMA, ("id",), **parameters)


def test_bplus_index_releases_empty_posting_chain(tmp_path):
    from minidb.storage import RecordId

    pool = make_pool(tmp_path, block_size=64)
    index = BPlusIndex(pool, "idx", SCHEMA, ("group",))
    index.create()
    references = [RecordId(1, i) for i in range(20)]
    for reference in references:
        index.insert(1, reference)
    for reference in references:
        index.delete(1, reference)
    assert list(index.find_all(1)) == []
    assert index.data_blocks == 1
    index.insert(1, references[-1])
    assert list(index.find_all(1)) == references[-1:]
    index.close()


def test_bplus_index_resolves_hash_pointers_after_overflow_and_slot_reuse(tmp_path):
    pool = make_pool(tmp_path, block_size=64)
    table = HashFile(pool, "hash", SCHEMA, ("id",), buckets=1, unique=True)
    index = BPlusIndex(pool, "idx", SCHEMA, ("group",))
    table.create()
    index.create()
    pointers = []
    for i in range(25):
        pointer = table.insert((i, i % 3))
        pointers.append(pointer)
        index.insert(i % 3, pointer)
    table.delete(pointers[1])
    index.delete(1, pointers[1])
    replaced = table.insert((25, 1))
    assert replaced == pointers[1]
    index.insert(1, replaced)
    assert [table.read(pointer) for pointer in index.find_all(1)] == [
        (i, 1) for i in range(4, 26, 3)
    ]
    assert list(index.find_ordered(0, 2, include_lower=False, include_upper=False)) == [
        ((1,), pointer) for pointer in index.find_all(1)
    ]
    index.close()
    table.close()


def test_bplus_short_records_use_available_leaf_bytes(tmp_path):
    schema = Schema(
        "variable", (Field("id", FieldType.INT), Field("text", FieldType.VARCHAR, 40)), ("id",)
    )
    pool = make_pool(tmp_path, block_size=128)
    tree = BPlusFile(pool, "tree", schema, ("id",), unique=True)
    tree.create()
    rows = [(i, "x") for i in range(8)]
    for row in rows:
        pointer = tree.insert(row)
        assert tree.read(pointer) == row
    assert tree.height == 1
    assert [row for _, row in tree.find_ordered()] == rows
    tree.close()


def test_bplus_rejects_oversized_row_without_changing_tree(tmp_path):
    schema = Schema(
        "variable", (Field("id", FieldType.INT), Field("text", FieldType.VARCHAR, 200)), ("id",)
    )
    pool = make_pool(tmp_path, block_size=128)
    tree = BPlusFile(pool, "tree", schema, ("id",), unique=True)
    tree.create()
    tree.insert((1, "small"))
    with pytest.raises(ValueError, match="não cabe"):
        tree.insert((2, "x" * 60))  # maior que meia folha, menor que a folha inteira
    assert [row for _, row in tree.find_ordered()] == [(1, "small")]
    assert tree.data_blocks == 1
    tree.close()


@given(st.lists(st.integers(0, 78), min_size=35, max_size=55))
@settings(max_examples=30, deadline=None)
def test_bplus_variable_leaf_splits_and_merges_preserve_rows(lengths):
    # 78 bytes de texto: o maior registro ocupa meia folha de um bloco de 192 bytes
    schema = Schema(
        "variable", (Field("id", FieldType.INT), Field("text", FieldType.VARCHAR, 78)), ("id",)
    )
    with TemporaryDirectory() as directory:
        pool = make_pool(Path(directory), block_size=192)
        tree = BPlusFile(pool, "tree", schema, ("id",), unique=True)
        tree.create()
        rows = [(i, "x" * size) for i, size in enumerate(lengths)]
        for row in rows[::2] + rows[1::2]:
            assert tree.read(tree.insert(row)) == row
            check_tree(tree)
        tree.close()
        tree.open()
        assert [row for _, row in tree.find_ordered()] == rows
        remaining = dict(rows)
        for i, _ in rows[1::2] + rows[::2]:
            tree.delete(tree.find(i)[0])
            del remaining[i]
            check_tree(tree)
            assert [row for _, row in tree.find_ordered()] == list(remaining.items())
        assert tree.height == 1
        tree.close()


def test_bplus_nonunique_reads_complete_reference_in_one_descent(tmp_path):
    pool = make_pool(tmp_path, block_size=64)
    tree = BPlusFile(pool, "tree", SCHEMA, ("group",), unique=False)
    tree.create()
    for i in reversed(range(150)):
        tree.insert((i, 7))
    height = tree.height
    pool.force_write()
    pool.clear(Area.DATA)
    before = pool.pool_stats(Area.DATA)
    assert tree.read((7, 149)) == (149, 7)
    after = pool.pool_stats(Area.DATA)
    assert after.requests - before.requests == height
    assert after.misses - before.misses == height
    assert [row[0] for _, row in tree.find_all(7)] == list(range(150))
    assert list(tree.find_ordered(7, 7, include_lower=False)) == []
    tree.delete((7, 149))
    with pytest.raises(KeyError):
        tree.read((7, 149))
    assert tree.read((7, 148)) == (148, 7)
    tree.close()


def test_bplus_nonunique_tiebreaks_with_remaining_composite_primary_key(tmp_path):
    schema = Schema(
        "composite",
        (Field("group", FieldType.INT), Field("id", FieldType.INT), Field("value", FieldType.INT)),
        ("group", "id"),
    )
    pool = make_pool(tmp_path, block_size=128)
    tree = BPlusFile(pool, "tree", schema, ("group",), unique=False)
    tree.create()
    rows = [(7, i, 2) for i in reversed(range(30))]
    for row in rows:
        tree.insert(row)
    assert tree.reference_schema.names == ("group", "id")
    assert tree.reference((7, 29, 2)) == (7, 29)
    assert tree.read((7, 29)) == (7, 29, 2)
    with pytest.raises(ValueError, match="duplicada"):
        tree.insert((7, 29, 4))
    assert [row for _, row in tree.find_all(7)] == sorted(rows)
    tree.close()
