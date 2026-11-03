"""Disco simulado: um arquivo do SO por estrutura, dividido em blocos de tamanho fixo."""

from minidb.files.file_manager import BlockId, FileManager, IOStats
from minidb.files.header import (
    Header,
    read_header,
    read_next_free,
    write_header,
    write_next_free,
)

__all__ = [
    "BlockId",
    "FileManager",
    "Header",
    "IOStats",
    "read_header",
    "read_next_free",
    "write_header",
    "write_next_free",
]
