"""Gerente de arquivos: lê e grava blocos inteiros e conta os acessos físicos."""

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class BlockId:
    """Endereço de um bloco no disco simulado."""

    file_id: int
    block_no: int


@dataclass
class IOStats:
    """Contadores de acessos físicos; leituras sequenciais = reads - read_seeks, idem gravações."""

    reads: int = 0
    writes: int = 0
    read_seeks: int = 0
    write_seeks: int = 0

    @property
    def seeks(self) -> int:
        """Total de seeks, o S de b * tT + S * tS (Silberschatz, seção 15.2, p. 692)."""
        return self.read_seeks + self.write_seeks


class FileManager:
    """Único ponto do código que abre arquivos de dados; usado só pelo BufferPool."""

    def __init__(self, directory: Path, block_size: int) -> None:
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)
        self.block_size = block_size
        self.total = IOStats()
        self.per_file: dict[int, IOStats] = {}
        self._fds: dict[int, int] = {}  # file_id -> descritor, só dos abertos
        self._ids: dict[str, int] = {}  # nome -> file_id, só dos abertos
        # último acesso físico ao disco inteiro, para separar sequencial de seek
        self._last: BlockId | None = None

    def create(self, name: str) -> int:
        """Cria o arquivo, esvaziando-o se já existir, e devolve seu file_id."""
        return self._open(name, os.O_CREAT | os.O_TRUNC)

    def open(self, name: str) -> int:
        """Abre um arquivo existente e devolve seu file_id."""
        return self._open(name, 0)

    def _open(self, name: str, flags: int) -> int:
        if name in self._ids:
            raise ValueError(f"arquivo {name!r} já está aberto")
        # per_file nunca encolhe, então um file_id nunca é reusado
        file_id = len(self.per_file)
        self._fds[file_id] = os.open(self.directory / name, os.O_RDWR | flags)
        self._ids[name] = file_id
        self.per_file[file_id] = IOStats()
        return file_id

    def read(self, block: BlockId, buf: memoryview) -> None:
        """Copia o bloco do disco para buf, que tem block_size bytes."""
        fd = self._check(block, buf)
        data = os.pread(fd, self.block_size, block.block_no * self.block_size)
        # bloco além do fim do arquivo ainda não foi gravado: lê como zeros
        buf[: len(data)] = data
        buf[len(data) :] = bytes(self.block_size - len(data))
        self._count(block, write=False)

    def write(self, block: BlockId, buf: memoryview) -> None:
        """Grava buf, de block_size bytes, na posição do bloco."""
        fd = self._check(block, buf)
        if os.pwrite(fd, buf, block.block_no * self.block_size) != self.block_size:
            raise OSError(f"gravação incompleta de {block}")
        self._count(block, write=True)

    def close(self, file_id: int | None = None) -> None:
        """Fecha o arquivo, ou todos; os contadores do arquivo fechado continuam em per_file."""
        if file_id is not None and file_id not in self._fds:
            raise ValueError(f"arquivo {file_id} não está aberto")
        for i in list(self._fds) if file_id is None else [file_id]:
            os.close(self._fds.pop(i))
        self._ids = {name: i for name, i in self._ids.items() if i in self._fds}

    def _check(self, block: BlockId, buf: memoryview) -> int:
        if len(buf) != self.block_size:
            raise ValueError(f"buffer de {len(buf)} bytes, bloco tem {self.block_size}")
        fd = self._fds.get(block.file_id)
        if block.block_no < 0 or fd is None:
            raise ValueError(f"bloco inválido: {block}")
        return fd

    def _count(self, block: BlockId, write: bool) -> None:
        seek = self._last != BlockId(block.file_id, block.block_no - 1)
        self._last = block
        for stats in (self.total, self.per_file[block.file_id]):
            stats.reads += not write
            stats.writes += write
            stats.read_seeks += seek and not write
            stats.write_seeks += seek and write
