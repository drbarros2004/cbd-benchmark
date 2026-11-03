import struct

import pytest

from minidb.files import Header, read_header, read_next_free, write_header, write_next_free


def test_fields_roundtrip_and_are_checked_against_the_block():
    block = memoryview(bytearray(64))
    write_header(block, Header(num_blocks=7, first_free=3, free_count=2, block_size=64))
    assert read_header(block) == Header(7, 3, 2, 64)
    write_next_free(block, 5)
    assert read_next_free(block) == 5
    # o cabeçalho tem 16 bytes: num bloco de 8 o campo passaria do fim
    with pytest.raises(struct.error):
        read_header(memoryview(bytearray(8)))
    with pytest.raises(struct.error):
        write_header(memoryview(bytearray(8)), Header(1, 0, 0, 8))
    with pytest.raises(struct.error):
        write_next_free(memoryview(bytearray(2)), 1)
