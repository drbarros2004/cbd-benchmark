import tempfile
from pathlib import Path

from hypothesis import given, settings
from hypothesis import strategies as st

from minidb.buffer import LRU, Area, BufferPool
from minidb.storage import BPlusFile, Field, FieldType, Schema

SCHEMA = Schema(
    "sample",
    (
        Field("id", FieldType.INT),
        Field("group", FieldType.INT),
        Field("name", FieldType.VARCHAR, 20),
    ),
    key=("id",),
)


def make_tree(tmp_path, unique=False):
    pool = BufferPool(
        tmp_path,
        256,
        {area: 4 for area in Area},
        {area: LRU() for area in Area},
    )
    return pool, BPlusFile(pool, "sample.bpt", SCHEMA, ("group",), unique)


@settings(max_examples=25, deadline=None)
@given(st.lists(st.integers(min_value=-100, max_value=100), min_size=1, max_size=60, unique=True))
def test_bplus_insert_find_and_scan_keep_keys_ordered(values):
    with tempfile.TemporaryDirectory(dir=Path.cwd()) as directory:
        _, tree = make_tree(Path(directory))
        tree.create()
        rows = [(i, value, f"r{i}") for i, value in enumerate(values)]
        for row in rows:
            tree.insert(row)

        scanned = []
        while item := tree.scan():
            scanned.append(item[1])

        assert [row[1] for row in scanned] == sorted(values)
        for value in values:
            assert [row for _, row in tree.find_all(value)] == [
                row for row in rows if row[1] == value
            ]
        tree.close()


def test_bplus_repeated_key_can_cross_leaf_boundary(tmp_path):
    _, tree = make_tree(tmp_path)
    tree.create()
    rows = [(i, 7, f"r{i}") for i in range(30)]
    for row in rows:
        tree.insert(row)

    found = tree.find_all(7)

    assert [row for _, row in found] == rows
    assert len({record_id.block_no for record_id, _ in found}) > 1
    tree.close()


def test_bplus_range_and_root_split_survive_reopen(tmp_path):
    pool, tree = make_tree(tmp_path)
    tree.create()
    rows = [(i, i, f"r{i}") for i in range(80)]
    for row in reversed(rows):
        tree.insert(row)
    assert tree.height >= 3
    tree.close()

    reopened = BPlusFile(pool, "sample.bpt", SCHEMA, ("group",))
    reopened.open()

    assert [row[1] for _, row in reopened.find_range(20, 29)] == list(range(20, 30))
    assert reopened.height >= 3
    reopened.close()


@settings(max_examples=20, deadline=None)
@given(
    st.lists(st.integers(min_value=-200, max_value=200), min_size=20, max_size=70, unique=True),
    st.data(),
)
def test_bplus_delete_preserves_occupancy_and_leaf_chain(values, data):
    with tempfile.TemporaryDirectory(dir=Path.cwd()) as directory:
        _, tree = make_tree(Path(directory), unique=True)
        tree.create()
        for i, value in enumerate(values):
            tree.insert((i, value, f"r{i}"))
        tree.check_invariants()

        removed = set(data.draw(st.lists(st.sampled_from(values), unique=True)))
        for value in removed:
            found = tree.find(value)
            assert found is not None
            tree.delete(found[0])
            tree.check_invariants()

        scanned = []
        while item := tree.scan():
            scanned.append(item[1][1])
        assert scanned == sorted(set(values) - removed)
        tree.close()


def test_bplus_delete_key_removes_duplicates_across_leaves(tmp_path):
    _, tree = make_tree(tmp_path)
    tree.create()
    for i in range(30):
        tree.insert((i, 7, f"r{i}"))
    tree.insert((100, 8, "other"))

    assert tree.delete_key(7) == 30
    assert tree.find_all(7) == []
    assert tree.find(8)[1] == (100, 8, "other")
    tree.check_invariants()
    tree.close()


def test_bplus_delete_rows_batches_duplicate_keys_and_preserves_invariants(tmp_path):
    _, tree = make_tree(tmp_path)
    tree.create()
    rows = [(i, i % 5, f"r{i}-" + "x" * (i % 10)) for i in range(120)]
    for row in rows:
        tree.insert(row)
    removed = rows[:18]

    record_ids = tree.delete_rows(removed)

    assert set(record_ids) == {(row[0],) for row in removed}
    tree.check_invariants()
    remaining = []
    while item := tree.scan():
        remaining.append(item[1])
    assert sorted(remaining) == sorted(rows[18:])
    tree.close()


def test_bplus_orders_nullable_keys_and_ranges_skip_null(tmp_path):
    schema = Schema(
        "nullable_sample",
        (Field("id", FieldType.INT), Field("score", FieldType.REAL, nullable=True)),
        key=("id",),
    )
    pool = BufferPool(
        tmp_path,
        256,
        {area: 4 for area in Area},
        {area: LRU() for area in Area},
    )
    tree = BPlusFile(pool, "nullable_sample.bpt", schema, ("score",))
    tree.create()
    rows = [(1, None), (2, 2.0), (3, 1.0), (4, None), (5, 3.0)]
    for row in rows:
        tree.insert(row)

    scanned = []
    while item := tree.scan():
        scanned.append(item[1][1])
    assert scanned == [None, None, 1.0, 2.0, 3.0]
    assert [row for _, row in tree.find_all(None)] == [(1, None), (4, None)]
    assert [row[1] for _, row in tree.find_range(1.0, 2.0)] == [1.0, 2.0]
    tree.check_invariants()
    tree.close()
