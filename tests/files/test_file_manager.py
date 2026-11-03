import pytest

from minidb.files import BlockId, FileManager

BS = 64


@pytest.fixture
def fm(tmp_path):
    fm = FileManager(tmp_path, BS)
    yield fm
    fm.close()


def test_scan_is_one_seek_and_seek_counts_across_files(fm):
    a, b = fm.create("a"), fm.create("b")
    buf = memoryview(bytearray(BS))
    for n in range(5):
        fm.write(BlockId(a, n), buf)
    assert (fm.total.writes, fm.total.write_seeks) == (5, 1)
    # alternar entre arquivos quebra a sequência mesmo com blocos consecutivos
    fm.read(BlockId(a, 0), buf)
    fm.read(BlockId(b, 0), buf)
    fm.read(BlockId(a, 1), buf)
    assert fm.per_file[a].seeks == 3
    assert (fm.total.reads, fm.total.read_seeks, fm.total.seeks) == (3, 3, 4)


def test_roundtrip_and_unwritten_block_reads_as_zeros(fm):
    f = fm.create("f")
    fm.write(BlockId(f, 2), memoryview(bytes(range(BS))))
    buf = memoryview(bytearray(b"\xff" * BS))
    fm.read(BlockId(f, 2), buf)
    assert bytes(buf) == bytes(range(BS))
    fm.read(BlockId(f, 9), buf)
    assert bytes(buf) == bytes(BS)


def test_rejects_wrong_buffer_size_and_bad_block(fm):
    f = fm.create("f")
    with pytest.raises(ValueError):
        fm.write(BlockId(f, 0), memoryview(bytearray(BS + 1)))
    with pytest.raises(ValueError):
        fm.read(BlockId(f, -1), memoryview(bytearray(BS)))


def test_closing_one_file_keeps_its_counters_and_never_reuses_its_id(fm):
    buf = memoryview(bytearray(BS))
    a = fm.create("run_0")
    fm.write(BlockId(a, 1), buf)
    fm.close(a)
    b = fm.create("run_0")
    fm.write(BlockId(b, 1), buf)
    assert b != a
    assert fm.per_file[a].writes == fm.per_file[b].writes == 1
    assert sum(s.writes for s in fm.per_file.values()) == fm.total.writes
    with pytest.raises(ValueError):
        fm.read(BlockId(a, 1), buf)
    with pytest.raises(ValueError):
        fm.close(a)
