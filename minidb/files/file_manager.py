"""Gerente de arquivos: lê e grava blocos inteiros e conta os acessos físicos."""

import io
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
        """Total de seeks, de leitura e de gravação."""
        return self.read_seeks + self.write_seeks

    @property
    def transfers(self) -> int:
        """Total de blocos lidos e gravados."""
        return self.reads + self.writes

    def __sub__(self, other: "IOStats") -> "IOStats":
        return IOStats(
            self.reads - other.reads,
            self.writes - other.writes,
            self.read_seeks - other.read_seeks,
            self.write_seeks - other.write_seeks,
        )


class FileManager:
    """Único ponto do código que abre arquivos de dados; usado só pelo BufferPool."""

    def __init__(self, directory: Path, block_size: int) -> None:
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)
        self.block_size = block_size
        self.total = IOStats()
        self.per_file: dict[int, IOStats] = {}
        self._files: dict[int, io.FileIO] = {}  # file_id -> arquivo, só dos abertos
        self._ids: dict[str, int] = {}  # nome -> file_id, só dos abertos
        # último acesso físico ao disco inteiro, para separar sequencial de seek
        self._last: BlockId | None = None

    def create(self, name: str) -> int:
        """Cria o arquivo, esvaziando-o se já existir, e devolve seu file_id."""
        return self._open(name, "w+b")

    def open(self, name: str) -> int:
        """Abre um arquivo existente e devolve seu file_id."""
        return self._open(name, "r+b")

    def _open(self, name: str, mode: str) -> int:
        if name in self._ids:
            raise ValueError(f"arquivo {name!r} já está aberto")
        # per_file nunca encolhe, então um file_id nunca é reusado
        file_id = len(self.per_file)
        # modo binário e sem buffer do Python: cada read e write é um acesso ao SO
        self._files[file_id] = open(self.directory / name, mode, buffering=0)
        self._ids[name] = file_id
        self.per_file[file_id] = IOStats()
        return file_id

    def read(self, block: BlockId, buf: memoryview) -> None:
        """Copia o bloco do disco para buf, que tem block_size bytes."""
        file = self._seek(block, buf)
        n = file.readinto(buf)
        # bloco além do fim do arquivo ainda não foi gravado: lê como zeros
        buf[n:] = bytes(self.block_size - n)
        self._count(block, write=False)

    def write(self, block: BlockId, buf: memoryview) -> None:
        """Grava buf, de block_size bytes, na posição do bloco."""
        if self._seek(block, buf).write(buf) != self.block_size:
            raise OSError(f"gravação incompleta de {block}")
        self._count(block, write=True)

    def close(self, file_id: int | None = None) -> None:
        """Fecha o arquivo, ou todos; os contadores do arquivo fechado continuam em per_file."""
        if file_id is not None and file_id not in self._files:
            raise ValueError(f"arquivo {file_id} não está aberto")
        for i in list(self._files) if file_id is None else [file_id]:
            self._files.pop(i).close()
        self._ids = {name: i for name, i in self._ids.items() if i in self._files}

    def _seek(self, block: BlockId, buf: memoryview) -> io.FileIO:
        """Confere o bloco e o buffer e posiciona o arquivo no início do bloco."""
        if len(buf) != self.block_size:
            raise ValueError(f"buffer de {len(buf)} bytes, bloco tem {self.block_size}")
        file = self._files.get(block.file_id)
        if block.block_no < 0 or file is None:
            raise ValueError(f"bloco inválido: {block}")
        file.seek(block.block_no * self.block_size)
        return file

    def _count(self, block: BlockId, write: bool) -> None:
        seek = self._last != BlockId(block.file_id, block.block_no - 1)
        self._last = block
        for stats in (self.total, self.per_file[block.file_id]):
            if write:
                stats.writes += 1
                if seek:
                    stats.write_seeks += 1
            else:
                stats.reads += 1
                if seek:
                    stats.read_seeks += 1
