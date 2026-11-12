import pytest

from minidb.buffer import LRU, Area, BufferPool
from minidb.storage import Field, FieldType, HashFile, HashIndex, RecordId, Schema

SCHEMA = Schema(
    "sample",
    (
        Field("id", FieldType.INT),
        Field("group", FieldType.INT),
        Field("name", FieldType.VARCHAR, 80),
    ),
    key=("id",),
)


def make_hash(tmp_path, block_size=256, buckets=2, unique=False):
    pool = BufferPool(
        tmp_path,
        block_size,
        {area: 3 for area in Area},
        {area: LRU() for area in Area},
    )
    return pool, HashFile(pool, "sample.hash", SCHEMA, ("group",), buckets, unique)


def test_hash_finds_all_duplicates_across_overflow(tmp_path):
    pool, hashed = make_hash(tmp_path, buckets=1)
    hashed.create()
    rows = [(i, 7, f"row-{i}-" + "x" * 45) for i in range(8)]
    ids = [hashed.insert(row) for row in rows]

    found = hashed.find_all(7)

    assert [row for _, row in found] == rows
    assert len({record_id.block_no for record_id, _ in found}) > 1
    assert [hashed.read(record_id) for record_id in ids] == rows
    hashed.close()


def test_hash_delete_in_overflow_keeps_later_chain_visible(tmp_path):
    _, hashed = make_hash(tmp_path, buckets=1)
    hashed.create()
    rows = [(i, 5, f"row-{i}-" + "x" * 45) for i in range(8)]
    ids = [hashed.insert(row) for row in rows]
    assert ids[-1].block_no > ids[0].block_no

    hashed.delete(ids[3])

    assert [row for _, row in hashed.find_all(5)] == [row for i, row in enumerate(rows) if i != 3]
    hashed.close()


def test_hash_delete_key_traverses_entire_overflow_chain(tmp_path):
    _, hashed = make_hash(tmp_path, buckets=1)
    hashed.create()
    rows = [(i, 5, f"row-{i}-" + "x" * 45) for i in range(8)]
    for row in rows:
        hashed.insert(row)

    assert hashed.delete_key(5) == len(rows)
    assert hashed.find_all(5) == []
    hashed.close()


def test_hash_unique_rejects_duplicate_key(tmp_path):
    _, hashed = make_hash(tmp_path, unique=True)
    hashed.create()
    hashed.insert((1, 9, "first"))

    with pytest.raises(ValueError, match="chave duplicada"):
        hashed.insert((2, 9, "second"))
    hashed.close()


def test_hash_reopen_preserves_buckets_and_overflow(tmp_path):
    pool, hashed = make_hash(tmp_path, buckets=1)
    hashed.create()
    rows = [(i, 3, f"row-{i}-" + "x" * 45) for i in range(7)]
    for row in rows:
        hashed.insert(row)
    hashed.close()

    reopened = HashFile(pool, "sample.hash", SCHEMA, ("group",), 1)
    reopened.open()

    assert [row for _, row in reopened.find_all(3)] == rows
    reopened.close()


def test_hash_scan_visits_each_record_once(tmp_path):
    _, hashed = make_hash(tmp_path, buckets=3)
    hashed.create()
    rows = [(i, i % 3, f"row-{i}") for i in range(20)]
    for row in rows:
        hashed.insert(row)

    scanned = []
    while item := hashed.scan():
        scanned.append(item[1])

    assert sorted(scanned) == sorted(rows)
    hashed.close()


def test_unique_hash_index_finds_and_deletes_pointer_in_overflow(tmp_path):
    pool, _ = make_hash(tmp_path, block_size=128, buckets=1)
    index = HashIndex(pool, "sample.idx", SCHEMA, ("id",), 1, unique=True)
    index.create()
    rows = [(i, i % 2, "x" * 20) for i in range(12)]
    pointers = [RecordId(10 + i, i) for i in range(len(rows))]
    for row, record_id in zip(rows, pointers, strict=True):
        index.insert(row, record_id)

    assert index.find(11) == pointers[11]
    index.delete(11, pointers[11])
    assert index.find(11) is None
    index.close()
