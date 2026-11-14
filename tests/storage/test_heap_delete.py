import pytest

from minidb.buffer import LRU, Area, BufferPool
from minidb.storage import Field, FieldType, HeapFile, Schema

SCHEMA = Schema(
    "sample",
    (Field("id", FieldType.INT), Field("name", FieldType.VARCHAR, 40)),
    key=("id",),
)


def make_heap(path, block_size=128):
    frames = {area: 4 for area in Area}
    pool = BufferPool(path, block_size, frames, {area: LRU() for area in Area})
    heap = HeapFile(pool, "sample.heap", SCHEMA)
    return pool, heap


def test_delete_compacts_page_without_moving_other_record_ids(tmp_path):
    _, heap = make_heap(tmp_path)
    heap.create()
    first = heap.insert((1, "a" * 20))
    removed = heap.insert((2, "b" * 20))
    last = heap.insert((3, "c" * 20))

    heap.delete(removed)

    assert heap.read(first) == (1, "a" * 20)
    assert heap.read(last) == (3, "c" * 20)
    with pytest.raises(KeyError):
        heap.read(removed)


def test_insert_reuses_deleted_slot_and_block(tmp_path):
    _, heap = make_heap(tmp_path)
    heap.create()
    first = heap.insert((1, "a" * 30))
    removed = heap.insert((2, "b" * 30))
    assert first.block_no == removed.block_no
    before_blocks = heap.data_blocks

    heap.delete(removed)
    replacement = heap.insert((3, "c" * 30))

    assert replacement == removed
    assert heap.data_blocks == before_blocks
    assert heap.read(replacement) == (3, "c" * 30)


def test_reopen_rebuilds_free_space_map(tmp_path):
    pool, heap = make_heap(tmp_path)
    heap.create()
    first = heap.insert((1, "a" * 30))
    removed = heap.insert((2, "b" * 30))
    heap.delete(removed)
    heap.close()

    pool, reopened = make_heap(tmp_path)
    reopened.open()
    replacement = reopened.insert((3, "c" * 30))

    assert replacement == removed
    assert reopened.read(first) == (1, "a" * 30)
    assert reopened.read(replacement) == (3, "c" * 30)
    reopened.close()


def test_delete_requests_its_block_once(tmp_path):
    pool, heap = make_heap(tmp_path)
    heap.create()
    record_id = heap.insert((1, "a" * 20))
    pool.force_write()
    pool.clear(Area.DATA)
    before = pool.pool_stats(Area.DATA)

    heap.delete(record_id)

    after = pool.pool_stats(Area.DATA)
    assert (after.requests - before.requests, after.misses - before.misses) == (1, 1)
    with pytest.raises(KeyError):
        heap.delete(record_id)
