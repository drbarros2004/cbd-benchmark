import struct
from datetime import date

import pytest

from minidb.buffer import LRU, Area, BufferPool
from minidb.storage import Field, FieldType, HeapFile, Schema, decode_record, encode_record


def make_pool(path, block_size=128, data_frames=2):
    frames = {area: data_frames if area == Area.DATA else 2 for area in Area}
    return BufferPool(path, block_size, frames, {area: LRU() for area in Area})


def test_record_roundtrip_with_fixed_variable_null_and_multivalued_fields():
    schema = Schema(
        "sample",
        (
            Field("id", FieldType.INT),
            Field("score", FieldType.REAL),
            Field("born", FieldType.DATE),
            Field("code", FieldType.CHAR, 6),
            Field("name", FieldType.VARCHAR, 30),
            Field("note", FieldType.VARCHAR, 20, nullable=True),
            Field("emails", FieldType.VARCHAR, 30, max_items=3),
            Field("tags", FieldType.CHAR, 4, max_items=2),
        ),
        key=("id",),
    )
    row = (
        17,
        8.75,
        date(2004, 2, 29),
        "COS480",
        "João",
        None,
        ["a@x.br", "b@x.br"],
        ["BD", "IA"],
    )

    assert decode_record(schema, encode_record(schema, row)) == row


def test_record_rejects_variable_field_outside_record():
    schema = Schema("sample", (Field("name", FieldType.VARCHAR, 20),), key=("name",))
    encoded = bytearray(encode_record(schema, ("abc",)))
    struct.pack_into("<HH", encoded, 0, len(encoded) - 1, 4)

    with pytest.raises(ValueError, match="deslocamento fora"):
        decode_record(schema, encoded)


def test_heap_scan_reads_each_data_block_once(tmp_path):
    schema = Schema(
        "sample",
        (Field("id", FieldType.INT), Field("name", FieldType.VARCHAR, 40)),
        key=("id",),
    )
    rows = [(i, f"registro-{i:02d}-" + "x" * 18) for i in range(12)]
    pool = make_pool(tmp_path)
    heap = HeapFile(pool, "sample.heap", schema)
    heap.create()
    record_ids = [heap.insert(row) for row in rows]
    assert heap.data_blocks > 1
    assert [heap.read(record_id) for record_id in record_ids] == rows

    pool.force_write()
    pool.clear(Area.DATA)
    before_io = pool.io_stats()
    before_pool = pool.pool_stats(Area.DATA)

    heap.reset()
    scanned = []
    while item := heap.scan():
        scanned.append(item)

    after_io = pool.io_stats()
    after_pool = pool.pool_stats(Area.DATA)
    assert [row for _, row in scanned] == rows
    assert after_io.reads - before_io.reads == heap.data_blocks
    assert after_pool.misses - before_pool.misses == heap.data_blocks
    # o scan terminado não guarda cópia de bloco fora do pool: na intercalação da ordenação,
    # as runs já lidas ficam abertas até o fim da passada
    assert heap._pending == []
    heap.close()


def test_full_clean_page_is_not_marked_dirty_when_heap_grows(tmp_path):
    schema = Schema(
        "sample",
        (Field("id", FieldType.INT), Field("name", FieldType.VARCHAR, 40)),
        key=("id",),
    )
    pool = make_pool(tmp_path, data_frames=4)
    heap = HeapFile(pool, "sample.heap", schema)
    heap.create()
    heap.insert((1, "x" * 30))
    heap.insert((2, "x" * 30))
    assert heap.data_blocks == 1

    pool.force_write()
    before = pool.pool_stats(Area.DATA)
    heap.insert((3, "x" * 30))
    assert heap.data_blocks == 2
    pool.force_write()
    after = pool.pool_stats(Area.DATA)

    # Só o cabeçalho e o bloco novo foram alterados; o bloco cheio permaneceu limpo.
    assert after.forced_writes - before.forced_writes == 2
    heap.close()


def test_heap_find_and_find_all_use_primary_key(tmp_path):
    schema = Schema(
        "sample",
        (Field("id", FieldType.INT), Field("name", FieldType.VARCHAR, 40)),
        key=("id",),
    )
    pool = make_pool(tmp_path)
    heap = HeapFile(pool, "sample.heap", schema)
    heap.create()
    rows = [(1, "um"), (2, "dois"), (3, "três")]
    record_ids = [heap.insert(row) for row in rows]

    assert heap.find(2) == (record_ids[1], rows[1])
    assert heap.find_next() is None
    assert heap.find_all(3) == [(record_ids[2], rows[2])]
    assert heap.find(99) is None
    heap.close()


def test_heap_rejects_record_larger_than_one_block(tmp_path):
    schema = Schema(
        "sample",
        (Field("id", FieldType.INT), Field("name", FieldType.VARCHAR, 80)),
        key=("id",),
    )
    pool = make_pool(tmp_path, block_size=64)
    heap = HeapFile(pool, "sample.heap", schema)
    heap.create()

    with pytest.raises(ValueError, match="registro não cabe em um bloco"):
        heap.insert((1, "x" * 60))
    heap.close()
