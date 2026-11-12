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
