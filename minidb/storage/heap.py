"""Heap file com mapa de espaço livre e varredura registro a registro."""

from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager

from minidb.buffer import Area, BufferPool
from minidb.files import BlockId
from minidb.storage.page import (
    RecordId,
    delete_record,
    free_space,
    initialize_page,
    insert_record,
    max_record_size,
    read_record,
    records,
)
from minidb.storage.record import decode_record, encode_record
from minidb.storage.schema import Schema, check_value


class HeapFile:
    """Organização heap com mapa de espaço livre e cursor registro a registro."""

    def __init__(self, pool: BufferPool, name: str, schema: Schema, area: Area = Area.DATA) -> None:
        self.pool = pool
        self.name = name
        self.schema = schema
        self.area = area
        self._file_id: int | None = None
        self._free_space: dict[int, int] = {}
        self.reset()

    def create(self) -> None:
        """Cria o arquivo heap vazio."""
        self._require_closed()
        self._file_id = self.pool.create_file(self.name, self.area)
        self._free_space = {}
        self.reset()

    def open(self) -> None:
        """Abre um heap existente."""
        self._require_closed()
        self._file_id = self.pool.open_file(self.name, self.area)
        self._rebuild_free_space()
        self.reset()

    def close(self) -> None:
        """Fecha o heap e remove suas páginas do pool."""
        file_id = self._require_open()
        self.pool.close(file_id)
        self._file_id = None
        self._free_space = {}
        self.reset()

    @property
    def data_blocks(self) -> int:
        """Número de blocos de dados, sem o bloco de cabeçalho do arquivo."""
        return self.pool.num_blocks(self._require_open()) - 1

    def insert(self, row: tuple) -> RecordId:
        """Insere no primeiro bloco com espaço ou acrescenta um bloco."""
        file_id = self._require_open()
        encoded = self._encode(row)
        block_no = self._block_with_space(len(encoded))
        new_block = block_no is None
        block = self.pool.allocate(file_id) if new_block else BlockId(file_id, block_no)
        with self.pool.page(block, write=True) as page:
            if new_block:
                initialize_page(page)
            slot_no = insert_record(page, encoded)
            self._free_space[block.block_no] = free_space(page)
        return RecordId(block.block_no, slot_no)

    def append(self, row: tuple) -> RecordId:
        """Insere no último bloco de dados, ou acrescenta um bloco novo no fim."""
        file_id = self._require_open()
        encoded = self._encode(row)
        last = self.pool.num_blocks(file_id) - 1
        if last < 1 or self._free_space.get(last, 0) < len(encoded):
            with self.appender() as add:
                return add(row)
        with self.pool.page(BlockId(file_id, last), write=True) as page:
            slot_no = insert_record(page, encoded)
            self._free_space[last] = free_space(page)
        return RecordId(last, slot_no)

    @contextmanager
    def appender(self) -> Iterator[Callable[[tuple], RecordId]]:
        """Acrescenta em blocos novos no fim; o último bloco fica pinado até sair do with."""
        file_id = self._require_open()
        block = page = None

        def add(row: tuple) -> RecordId:
            nonlocal block, page
            encoded = self._encode(row)
            if page is None or free_space(page) < len(encoded):
                # o bloco cheio é solto antes da alocação, e é ele que a política expulsa
                release()
                block = self.pool.allocate(file_id)
                page = tail.enter_context(self.pool.page(block, write=True))
                initialize_page(page)
            return RecordId(block.block_no, insert_record(page, encoded))

        def release() -> None:
            nonlocal page
            if page is not None:
                self._free_space[block.block_no] = free_space(page)
                page = None
                tail.close()

        with ExitStack() as tail:
            yield add
            release()

    def read(self, record_id: RecordId) -> tuple:
        """Lê um registro pelo par bloco e slot."""
        file_id = self._require_open()
        if record_id.block_no < 1:
            raise ValueError("ponteiro de registro não aponta para bloco de dados")
        with self.pool.page(BlockId(file_id, record_id.block_no)) as page:
            encoded = read_record(page, record_id.slot_no)
        if encoded is None:
            raise KeyError(record_id)
        return decode_record(self.schema, encoded)

    def find(self, key: object) -> tuple[RecordId, tuple] | None:
        """Posiciona a busca na chave primária e devolve a primeira linha."""
        self.reset()
        self._find_key = self._normalize_key(key)
        return self.find_next()

    def find_next(self) -> tuple[RecordId, tuple] | None:
        """Devolve a próxima linha da chave posicionada por find."""
        if self._find_key is None:
            return None
        positions = tuple(self.schema.names.index(name) for name in self.schema.key)
        while item := self.scan():
            _, row = item
            if tuple(row[position] for position in positions) == self._find_key:
                return item
        self._find_key = None
        return None

    def find_all(self, key: object) -> list[tuple[RecordId, tuple]]:
        """Devolve todas as linhas da chave primária por varredura do heap."""
        result = []
        item = self.find(key)
        while item is not None:
            result.append(item)
            item = self.find_next()
        return result

    def delete(self, record_id: RecordId) -> None:
        """Remove um registro, compacta sua página e atualiza o mapa de espaço livre."""
        file_id = self._require_open()
        if record_id.block_no < 1:
            raise ValueError("ponteiro de registro não aponta para bloco de dados")
        block = BlockId(file_id, record_id.block_no)
        # um pin só: um segundo pedido contaria um acerto a mais em toda remoção medida
        with self.pool.page(block, write=True) as page:
            delete_record(page, record_id.slot_no)
            self._free_space[record_id.block_no] = free_space(page)

    def reset(self) -> None:
        """Posiciona o cursor antes do primeiro registro."""
        self._next_block = 1
        self._pending: list[tuple[RecordId, bytes]] = []
        self._pending_index = 0
        self._find_key: tuple | None = None

    @property
    def has_pending_in_block(self) -> bool:
        """Indica se ainda há registros copiados da página corrente no cursor."""
        return self._pending_index < len(self._pending)

    def scan(self, area: Area | None = None) -> tuple[RecordId, tuple] | None:
        """Devolve o próximo registro do scan, com as páginas lidas em area, se dada."""
        file_id = self._require_open()
        while True:
            if self._pending_index < len(self._pending):
                record_id, encoded = self._pending[self._pending_index]
                self._pending_index += 1
                return record_id, decode_record(self.schema, encoded)

            if self._next_block >= self.pool.num_blocks(file_id):
                return None

            block_no = self._next_block
            self._next_block += 1
            with self.pool.page(BlockId(file_id, block_no), area=area) as page:
                copied = records(page)
            self._pending = [(RecordId(block_no, slot_no), data) for slot_no, data in copied]
            self._pending_index = 0

    def _require_open(self) -> int:
        if self._file_id is None:
            raise RuntimeError("heap fechado")
        return self._file_id

    def _require_closed(self) -> None:
        if self._file_id is not None:
            raise RuntimeError("heap já está aberto")

    def _encode(self, row: tuple) -> bytes:
        encoded = encode_record(self.schema, row)
        if len(encoded) > max_record_size(self.pool.block_size):
            raise ValueError("registro não cabe em um bloco")
        return encoded

    def _block_with_space(self, size: int) -> int | None:
        for block_no, available in self._free_space.items():
            if available >= size:
                return block_no
        return None

    def _rebuild_free_space(self) -> None:
        file_id = self._require_open()
        self._free_space = {}
        for block_no in range(1, self.pool.num_blocks(file_id)):
            with self.pool.page(BlockId(file_id, block_no)) as page:
                self._free_space[block_no] = free_space(page)

    def _normalize_key(self, key: object) -> tuple:
        values = key if isinstance(key, tuple) else (key,)
        if len(values) != len(self.schema.key):
            raise ValueError(f"chave com {len(values)} valores para {len(self.schema.key)} campos")
        by_name = {field.name: field for field in self.schema.fields}
        for name, value in zip(self.schema.key, values, strict=True):
            if name not in by_name:
                raise ValueError(f"campo de chave inexistente: {name}")
            check_value(by_name[name], value)
        return tuple(values)
