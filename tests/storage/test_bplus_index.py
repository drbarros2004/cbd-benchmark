from minidb.buffer import LRU, Area, BufferPool
from minidb.storage import BPlusIndex, Field, FieldType, RecordId, Schema

SCHEMA = Schema(
    "sample",
    (
        Field("id", FieldType.INT),
        Field("group", FieldType.INT),
        Field("name", FieldType.VARCHAR, 20),
    ),
    key=("id",),
)


def make_pool(tmp_path, block_size=128):
    return BufferPool(
        tmp_path,
        block_size,
        {area: 4 for area in Area},
        {area: LRU() for area in Area},
    )


def test_bplus_index_keeps_one_tree_key_and_overflow_postings(tmp_path):
    pool = make_pool(tmp_path)
    index = BPlusIndex(pool, "group_idx", SCHEMA, ("group",))
    index.create()
    rows = [(i, 7, f"r{i}") for i in range(40)]
    pointers = [RecordId(100 + i, i) for i in range(len(rows))]
    for row, pointer in zip(rows, pointers, strict=True):
        index.insert(row, pointer)

    assert index.find_all(7) == pointers
    assert len(index._tree.find_all(7)) == 1
    index.check_invariants()
    index.close()


def test_bplus_index_range_returns_all_postings(tmp_path):
    pool = make_pool(tmp_path, block_size=256)
    index = BPlusIndex(pool, "group_idx", SCHEMA, ("group",))
    index.create()
    expected = []
    for i in range(30):
        row = (i, i % 6, f"r{i}")
        pointer = RecordId(20 + i, i)
        index.insert(row, pointer)
        if 2 <= row[1] <= 4:
            expected.append(((row[1],), pointer))

    assert index.find_range(2, 4) == sorted(expected, key=lambda item: item[0])
    index.close()


def test_bplus_index_delete_last_posting_removes_tree_key(tmp_path):
    pool = make_pool(tmp_path)
    index = BPlusIndex(pool, "group_idx", SCHEMA, ("group",))
    index.create()
    first = RecordId(10, 1)
    second = RecordId(11, 2)
    index.insert((1, 5, "a"), first)
    index.insert((2, 5, "b"), second)

    index.delete(5, first)
    assert index.find_all(5) == [second]
    index.delete(5, second)
    assert index.find_all(5) == []
    index.check_invariants()
    index.close()


def test_bplus_logical_index_survives_primary_record_movement(tmp_path):
    pool = make_pool(tmp_path, block_size=256)
    index = BPlusIndex(pool, "name_idx", SCHEMA, ("name",), logical_fields=("group",))
    index.create()
    row = (1, 9, "same")
    index.insert(row, RecordId(99, 4))

    assert index.find("same") == (9,)
    index.delete("same", (9,))
    assert index.find("same") is None
    index.close()


def test_bplus_index_reopen_preserves_tree_and_postings(tmp_path):
    pool = make_pool(tmp_path, block_size=256)
    index = BPlusIndex(pool, "group_idx", SCHEMA, ("group",))
    index.create()
    pointers = [RecordId(50 + i, i) for i in range(12)]
    for i, pointer in enumerate(pointers):
        index.insert((i, 3, f"r{i}"), pointer)
    index.close()

    reopened = BPlusIndex(pool, "group_idx", SCHEMA, ("group",))
    reopened.open()

    assert reopened.find_all(3) == pointers
    reopened.check_invariants()
    reopened.close()
