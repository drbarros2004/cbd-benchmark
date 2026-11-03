"""Formato do cabeçalho (bloco 0) e do ponteiro da lista de blocos livres."""

import struct
from typing import NamedTuple

# DECISÃO: inteiros sem sinal de 32 bits, little-endian, no início do bloco.
# unpack_from e pack_into levantam struct.error se o campo passar do fim do bloco
# ou se o valor não couber no campo: é a checagem contra o tamanho do bloco.
_HEADER = struct.Struct("<4I")
_NEXT_FREE = struct.Struct("<I")


class Header(NamedTuple):
    """Os quatro campos do cabeçalho do arquivo."""

    num_blocks: int  # contando o cabeçalho e os livres
    first_free: int  # 0 marca a lista vazia, já que o bloco 0 nunca fica livre
    free_count: int
    block_size: int  # com que o arquivo foi criado, conferido ao abrir


def read_header(block: memoryview) -> Header:
    """Lê o cabeçalho do bloco 0."""
    return Header(*_HEADER.unpack_from(block))


def write_header(block: memoryview, header: Header) -> None:
    """Grava o cabeçalho no bloco 0."""
    _HEADER.pack_into(block, 0, *header)


def read_next_free(block: memoryview) -> int:
    """Lê o ponteiro para o próximo bloco livre, guardado no início do bloco livre."""
    return _NEXT_FREE.unpack_from(block)[0]


def write_next_free(block: memoryview, next_free: int) -> None:
    """Grava o ponteiro para o próximo bloco livre no início do bloco livre."""
    _NEXT_FREE.pack_into(block, 0, next_free)
