from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from test_record_heap import make_pool

from minidb.buffer import Area
from minidb.storage import BPlusFile, BPlusIndex, Field, FieldType, HashFile, HashIndex, Schema

SCHEMA = Schema("sample", (Field("id", FieldType.INT), Field("group", FieldType.INT)), ("id",))


def check_tree(tree):
    leaves = []

    def visit(number, depth, lower=None, upper=None):
        node = tree._read_node(number)
        keys = tree._keys(node)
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
    assert list(index.find_ordered(7, 7)) == [(7, pointer) for pointer in pointers]
    index.delete(7, pointers[12])
    assert list(index.find_all(7)) == pointers[:12] + pointers[13:]
    index.close()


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
    reference_fields = ("id",) if unique else ("group", "id")
    index = BPlusIndex(pool, "secondary", SCHEMA, (other_field,), reference_fields=reference_fields)
    tree.create()
    index.create()
    for i in reversed(range(30)):
        tree.insert((i, 3))
        secondary = 3 if unique else i
        reference = (i,) if unique else (3, i)
        index.insert(secondary, reference)
    tree.close()
    index.close()
    tree.open()
    index.open()
    references = list(index.find_all(3 if unique else 29))
    assert len(references) == (30 if unique else 1)
    for reference in references:
        matches = tree.find_all(reference[0])
        assert [row for _, row in matches if row[0] == reference[-1]] == [(reference[-1], 3)]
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
        (1, pointer) for pointer in index.find_all(1)
    ]
    index.close()
    table.close()
