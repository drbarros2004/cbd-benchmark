"""Gerente de arquivos: lê e grava blocos inteiros e conta os acessos físicos."""

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class BlockId:
    """Endereço de um bloco no disco simulado."""

    file_id: int
    block_no: int


@dataclass
class IOStats:
    """Contadores de acessos físicos; sequenciais = reads + writes - seeks."""

    reads: int = 0
    writes: int = 0
    seeks: int = 0


class FileManager:
    """Único ponto do código que abre arquivos de dados; usado só pelo BufferPool."""

    def __init__(self, directory: Path, block_size: int) -> None:
        self.block_size = block_size
        self.total = IOStats()
        self.per_file: dict[int, IOStats] = {}

    def create(self, name: str) -> int:
        """Cria um arquivo vazio e devolve seu file_id."""
        raise NotImplementedError

    def open(self, name: str) -> int:
        """Abre um arquivo existente e devolve seu file_id."""
        raise NotImplementedError

    def read(self, block: BlockId, buf: memoryview) -> None:
        """Copia o bloco do disco para buf, que tem block_size bytes."""
        raise NotImplementedError

    def write(self, block: BlockId, buf: memoryview) -> None:
        """Grava buf, de block_size bytes, na posição do bloco."""
        raise NotImplementedError

    def close(self) -> None:
        """Fecha todos os arquivos abertos."""
        raise NotImplementedError
