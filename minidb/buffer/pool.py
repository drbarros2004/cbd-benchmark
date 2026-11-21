"""Buffer pool com pin/unpin pelo `with`, dirty por `write=True` e gravação na expulsão."""

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, replace
from enum import StrEnum
from pathlib import Path
from typing import Protocol

from minidb.files import (
    BlockId,
    FileManager,
    Header,
    IOStats,
    read_header,
    read_next_free,
    write_header,
    write_next_free,
)


class Area(StrEnum):
    """Áreas do pool; cada arquivo tem uma área padrão, e o operador pode pedir outra."""

    DATA = "data"
    INDEX = "index"
    CATALOG = "catalog"
    WORK = "work"


@dataclass
class PoolStats:
    """Métricas do buffer pool pedidas no enunciado."""

    # um campo novo também precisa entrar na soma de BufferPool.pool_stats()
    requests: int = 0
    hits: int = 0
    misses: int = 0
    eviction_writes: int = 0
    forced_writes: int = 0

    @property
    def hit_rate(self) -> float:
        """Acertos sobre requisições; 0 sem requisições."""
        return self.hits / self.requests if self.requests else 0.0

    def __sub__(self, other: "PoolStats") -> "PoolStats":
        return PoolStats(
            self.requests - other.requests,
            self.hits - other.hits,
            self.misses - other.misses,
            self.eviction_writes - other.eviction_writes,
            self.forced_writes - other.forced_writes,
        )


class ReplacementPolicy(Protocol):
    """Escolhe qual frame expulsar dentro de uma área; frames pinados nunca são candidatos."""

    def access(self, frame: int) -> None:
        """Registra o uso do frame, chamado no unpin: a página é a usada por último."""

    def evict(self, candidates: set[int]) -> int:
        """Escolhe o frame a expulsar entre os não pinados; quem o esvazia é o pool."""


@dataclass
class _Frame:
    """Posição do pool; page é o primeiro bloco da página que ele guarda, ou None se vazio."""

    area: Area
    buf: bytearray
    page: BlockId | None = None
    # contador, não sim ou não: a mesma página pode estar aberta duas vezes
    pins: int = 0
    dirty: bool = False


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
        if missing := frames.keys() - policies.keys():
            raise ValueError(f"área sem política de substituição: {missing}")
        self.block_size = block_size
        self._stats = {area: PoolStats() for area in Area}
        self._fm = FileManager(directory, block_size)
        self.blocks_per_page = blocks_per_page
        self.policies = policies
        self._frames = [
            _Frame(area, bytearray(block_size * blocks_per_page))
            for area, n in frames.items()
            for _ in range(n)
        ]
        self._table: dict[BlockId, int] = {}  # primeiro bloco da página -> frame
        self._area: dict[int, Area] = {}  # área padrão de cada arquivo aberto
        # cabeçalho de cada arquivo aberto, fora dos frames: lido ao abrir, gravado
        # na gravação forçada se mudou
        self._headers: dict[int, Header] = {}
        self._dirty_headers: set[int] = set()

    def create_file(self, name: str, area: Area) -> int:
        """Cria o arquivo, com cabeçalho no bloco 0 e area como padrão, e devolve seu file_id."""
        file_id = self._fm.create(name)
        self._area[file_id] = area
        # cabeçalho novo, sem leitura
        header = Header(num_blocks=1, first_free=0, free_count=0, block_size=self.block_size)
        self._set_header(file_id, header)
        return file_id

    def open_file(self, name: str, area: Area) -> int:
        """Abre um arquivo existente, com area como padrão, e devolve seu file_id."""
        file_id = self._fm.open(name)
        self._area[file_id] = area
        buf = memoryview(bytearray(self.block_size))
        self._fm.read(BlockId(file_id, 0), buf)
        # a leitura do cabeçalho conta como falta: toda leitura física vem de uma falta
        self._count_request(area, hit=False)
        self._headers[file_id] = header = read_header(buf)
        if header.block_size != self.block_size:
            self.close(file_id)
            raise ValueError(f"{name!r} tem blocos de {header.block_size} bytes")
        return file_id

    def allocate(self, file_id: int) -> BlockId:
        """Aloca um bloco zerado, reaproveitando a lista de blocos livres."""
        header = self._headers[file_id]
        if header.first_free:
            # o bloco reaproveitado guarda o próximo livre: é pedido como qualquer página
            block = BlockId(file_id, header.first_free)
            with self.page(block, write=True) as free_view:
                next_free = read_next_free(free_view)
                free_view[:] = bytes(self.block_size)
            header = header._replace(first_free=next_free, free_count=header.free_count - 1)
        else:
            block = BlockId(file_id, header.num_blocks)
            self._new_block(block)
            header = header._replace(num_blocks=header.num_blocks + 1)
        self._set_header(file_id, header)
        return block

    def free(self, block: BlockId) -> None:
        """Devolve o bloco para a lista de blocos livres do arquivo."""
        self._check(block)
        header = self._headers[block.file_id]
        with self.page(block, write=True) as free_view:
            write_next_free(free_view, header.first_free)
        self._set_header(
            block.file_id,
            header._replace(first_free=block.block_no, free_count=header.free_count + 1),
        )

    def num_blocks(self, file_id: int) -> int:
        """Número de blocos do arquivo, contando o cabeçalho e os livres."""
        return self._headers[file_id].num_blocks

    def free_blocks(self, file_id: int) -> int:
        """Número de blocos livres do arquivo, lido do cabeçalho."""
        return self._headers[file_id].free_count

    @contextmanager
    def page(
        self, block: BlockId, write: bool = False, area: Area | None = None
    ) -> Iterator[memoryview]:
        """Pina a página e entrega o bloco (memoryview solto no unpin); alterar exige write=True."""
        # sem area, vale a área padrão do arquivo; uma página que já está no pool fica onde está
        self._check(block)
        first = self._first(block)
        i = self._table.get(first)
        hit = i is not None
        if i is None:
            i = self._load(first, area or self._area[block.file_id])
        frame = self._frames[i]
        self._count_request(frame.area, hit)
        frame.pins += 1
        view = self._view(frame, block.block_no - first.block_no)
        if not write:
            view = view.toreadonly()
        try:
            yield view
        finally:
            view.release()
            frame.pins -= 1
            # o dirty é ligado no unpin, não no pin: uma gravação forçada com a
            # página ainda pinada não perde o que for alterado depois dela
            frame.dirty |= write
            self.policies[frame.area].access(i)

    def force_write(self, file_id: int | None = None) -> None:
        """Gravação forçada das páginas e dos cabeçalhos dirty do arquivo, ou de todos."""
        for frame in self._frames:
            if frame.dirty and (file_id is None or frame.page.file_id == file_id):
                self._write(frame)
                self._stats[frame.area].forced_writes += 1
        for i in sorted(self._dirty_headers):
            if file_id is None or i == file_id:
                buf = memoryview(bytearray(self.block_size))
                write_header(buf, self._headers[i])
                self._fm.write(BlockId(i, 0), buf)
                self._stats[self._area[i]].forced_writes += 1
                self._dirty_headers.discard(i)

    def clear(self, *areas: Area) -> None:
        """Esvazia as áreas; erro se alguma página delas estiver pinada ou dirty."""
        frames = [f for f in self._frames if f.page is not None and f.area in areas]
        if any(f.pins or f.dirty for f in frames):
            raise RuntimeError(f"página pinada ou dirty em {areas}")
        self._drop(frames)

    def set_policy(self, area: Area, policy: ReplacementPolicy) -> None:
        """Troca a política da área, que é esvaziada: a política nova não conhece os frames dela."""
        self.clear(area)
        self.policies = {**self.policies, area: policy}

    def frames(self, area: Area) -> int:
        """Número de frames da área; o da área de trabalho é o M das fórmulas de custo."""
        return sum(f.area == area for f in self._frames)

    def pool_stats(self, area: Area | None = None) -> PoolStats:
        """Cópia das métricas da área, ou a soma de todas."""
        if area is not None:
            return replace(self._stats[area])
        all_stats = self._stats.values()
        return PoolStats(
            requests=sum(s.requests for s in all_stats),
            hits=sum(s.hits for s in all_stats),
            misses=sum(s.misses for s in all_stats),
            eviction_writes=sum(s.eviction_writes for s in all_stats),
            forced_writes=sum(s.forced_writes for s in all_stats),
        )

    def io_stats(self, file_id: int | None = None) -> IOStats:
        """Cópia dos contadores físicos do arquivo, ou os globais."""
        return replace(self._fm.total if file_id is None else self._fm.per_file[file_id])

    def close(self, file_id: int | None = None) -> None:
        """Gravação forçada das páginas do arquivo, ou de todos, que saem do pool, e fecha."""
        frames = [
            f
            for f in self._frames
            if f.page is not None and (file_id is None or f.page.file_id == file_id)
        ]
        if any(f.pins for f in frames):
            raise RuntimeError(f"página pinada no arquivo {file_id}")
        self.force_write(file_id)
        self._drop(frames)
        self._fm.close(file_id)
        for i in list(self._area) if file_id is None else [file_id]:
            del self._area[i], self._headers[i]

    def _set_header(self, file_id: int, header: Header) -> None:
        """Atualiza o cabeçalho em memória; ele vai para o disco na gravação forçada."""
        self._headers[file_id] = header
        self._dirty_headers.add(file_id)

    def _check(self, block: BlockId) -> None:
        """Erro se o bloco não é de dados alocado num arquivo aberto, antes de expulsar."""
        header = self._headers.get(block.file_id)
        # o bloco 0 é o cabeçalho, que fica com o arquivo aberto e nunca é página
        if header is None or not 1 <= block.block_no < header.num_blocks:
            raise ValueError(f"bloco fora dos blocos de dados alocados: {block}")

    def _count_request(self, area: Area, hit: bool) -> None:
        """Conta uma requisição à área, como acerto ou como falta."""
        stats = self._stats[area]
        stats.requests += 1
        if hit:
            stats.hits += 1
        else:
            stats.misses += 1

    def _first(self, block: BlockId) -> BlockId:
        """Primeiro bloco da página; as páginas contam do bloco 1, depois do cabeçalho."""
        return BlockId(block.file_id, block.block_no - (block.block_no - 1) % self.blocks_per_page)

    def _blocks(self, first: BlockId) -> list[BlockId]:
        """Blocos já alocados da página; só eles são lidos na falta e gravados."""
        end = min(first.block_no + self.blocks_per_page, self.num_blocks(first.file_id))
        return [BlockId(first.file_id, n) for n in range(first.block_no, end)]

    def _view(self, frame: _Frame, j: int) -> memoryview:
        """Janela do j-ésimo bloco da página no frame."""
        return memoryview(frame.buf)[j * self.block_size : (j + 1) * self.block_size]

    def _write(self, frame: _Frame) -> None:
        """Grava os blocos alocados da página e limpa o dirty."""
        for j, block in enumerate(self._blocks(frame.page)):
            self._fm.write(block, self._view(frame, j))
        frame.dirty = False

    def _load(self, first: BlockId, area: Area) -> int:
        """Traz a página para um frame da área, lendo só os blocos alocados."""
        i = self._victim(area)
        frame = self._frames[i]
        frame.buf[:] = bytes(len(frame.buf))  # blocos ainda não alocados ficam zerados
        for j, block in enumerate(self._blocks(first)):
            self._fm.read(block, self._view(frame, j))
        frame.page = first
        self._table[first] = i
        return i

    def _victim(self, area: Area) -> int:
        """Um frame vazio da área ou, sem nenhum, o que a política expulsa."""
        frames = [i for i, f in enumerate(self._frames) if f.area == area]
        empty = [i for i in frames if self._frames[i].page is None]
        if empty:
            return empty[0]
        candidates = {i for i in frames if not self._frames[i].pins}
        if not candidates:
            raise RuntimeError(f"todos os frames da área {area} estão pinados")
        i = self.policies[area].evict(candidates)
        frame = self._frames[i]
        if frame.dirty:
            self._write(frame)
            self._stats[area].eviction_writes += 1
        self._drop([frame])
        return i

    def _drop(self, frames: list[_Frame]) -> None:
        """Esvazia os frames, sem gravar."""
        for frame in frames:
            del self._table[frame.page]
            frame.page = None

    def _new_block(self, block: BlockId) -> None:
        """Põe o bloco novo no pool zerado e dirty, sem lê-lo do disco."""
        first = self._first(block)
        i = self._table.get(first)
        if i is None:
            i = self._load(first, self._area[block.file_id])
            if first != block:
                # a página já tem blocos alocados: lê-los conta como falta
                self._count_request(self._frames[i].area, hit=False)
        frame = self._frames[i]
        self._view(frame, block.block_no - first.block_no)[:] = bytes(self.block_size)
        frame.dirty = True
        # a alocação conta como uso para a política, já que não há unpin
        self.policies[frame.area].access(i)
