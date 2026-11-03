"""Buffer pool com pin/unpin pelo `with`, dirty por `write=True` e write-back na expulsão."""

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Protocol

from minidb.files import BlockId, IOStats


class Area(StrEnum):
    """Áreas do pool; cada arquivo pertence a uma delas."""

    DATA = "data"
    INDEX = "index"
    CATALOG = "catalog"
    WORK = "work"


@dataclass
class PoolStats:
    """Métricas do buffer pool pedidas no enunciado."""

    requests: int = 0
    hits: int = 0
    misses: int = 0
    eviction_writes: int = 0
    forced_writes: int = 0

    @property
    def hit_rate(self) -> float:
        return self.hits / self.requests if self.requests else 0.0


class ReplacementPolicy(Protocol):
    """Escolhe qual frame expulsar dentro de uma área; frames pinados nunca são candidatos."""

    def access(self, frame: int) -> None:
        """Registra o uso do frame, chamado no unpin: a página é a usada por último."""

    def evict(self, candidates: set[int]) -> int:
        """Escolhe o frame a expulsar entre os não pinados; quem o esvazia é o pool."""


class BufferPool:
    """Pool de páginas; uma página tem blocks_per_page blocos consecutivos de um arquivo."""

    def __init__(
        self,
        directory: Path,
        block_size: int,
        frames: Mapping[Area, int],
        policies: Mapping[Area, ReplacementPolicy],
        blocks_per_page: int = 1,
    ) -> None:
        self.block_size = block_size
        self.stats = PoolStats()

    def create_file(self, name: str, area: Area) -> int:
        """Cria o arquivo com o cabeçalho no bloco 0 e devolve seu file_id."""
        raise NotImplementedError

    def open_file(self, name: str, area: Area) -> int:
        """Abre um arquivo existente e devolve seu file_id."""
        raise NotImplementedError

    def allocate(self, file_id: int) -> BlockId:
        """Aloca um bloco zerado, reaproveitando a lista de blocos livres."""
        raise NotImplementedError

    def free(self, block: BlockId) -> None:
        """Devolve o bloco para a lista de blocos livres do arquivo."""
        raise NotImplementedError

    def num_blocks(self, file_id: int) -> int:
        """Número de blocos do arquivo, contando o cabeçalho e os livres."""
        raise NotImplementedError

    @contextmanager
    def page(self, block: BlockId, write: bool = False) -> Iterator[memoryview]:
        """Pina o bloco e o entrega como memoryview, solto no unpin; quem altera usa write=True."""
        raise NotImplementedError
        yield

    def force_write(self, file_id: int | None = None) -> None:
        """Gravação forçada das páginas dirty do arquivo, ou de todas."""
        raise NotImplementedError

    def io_stats(self, file_id: int | None = None) -> IOStats:
        """Cópia dos contadores físicos do arquivo, ou os globais."""
        raise NotImplementedError

    def close(self) -> None:
        """Grava as páginas dirty e fecha os arquivos."""
        raise NotImplementedError
