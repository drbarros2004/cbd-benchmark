"""Heap file com mapa de espaço livre e varredura registro a registro."""

from dataclasses import dataclass

from minidb.buffer import Area, BufferPool
from minidb.files import BlockId
from minidb.storage.page import (
    delete_record,
    free_space,
    initialize_page,
    insert_record,
    read_record,
    records,
)
from minidb.storage.record import decode_record, encode_record
from minidb.storage.schema import Schema, check_value


@dataclass(frozen=True)
class RecordId:
    """Ponteiro de registro dentro de um arquivo de dados."""

    block_no: int
    slot_no: int


class HeapFile:
    """Organização heap mínima para carga inicial, leitura e scan."""

    def __init__(self, pool: BufferPool, name: str, schema: Schema) -> None:
        self.pool = pool
        self.name = name
        self.schema = schema
        self._file_id: int | None = None
        self._free_space: dict[int, int] = {}
        self.reset()

    def create(self) -> None:
        """Cria o arquivo heap vazio."""
        self._require_closed()
        self._file_id = self.pool.create_file(self.name, Area.DATA)
        self._free_space = {}
        self.reset()

    def open(self) -> None:
        """Abre um heap existente."""
        self._require_closed()
        self._file_id = self.pool.open_file(self.name, Area.DATA)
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
        """Insere no último bloco com espaço ou acrescenta um bloco."""
        file_id = self._require_open()
        encoded = encode_record(self.schema, row)
        if len(encoded) + 8 > self.pool.block_size:
            raise ValueError("registro não cabe em um bloco")

        block_no = next(
            (
                block_no
                for block_no, available in self._free_space.items()
                if available >= len(encoded)
            ),
            None,
        )
        if block_no is not None:
            block = BlockId(file_id, block_no)
            with self.pool.page(block, write=True) as page:
                slot_no = insert_record(page, encoded)
                self._free_space[block_no] = free_space(page)
            return RecordId(block_no, slot_no)

        block = self.pool.allocate(file_id)
        with self.pool.page(block, write=True) as page:
            initialize_page(page)
            slot_no = insert_record(page, encoded)
            self._free_space[block.block_no] = free_space(page)
        return RecordId(block.block_no, slot_no)

    def read(self, record_id: RecordId) -> tuple:
        """Lê um registro pelo par bloco e slot."""
        file_id = self._require_open()
        if record_id.block_no < 1:
            raise ValueError("RecordId não aponta para bloco de dados")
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
            if tuple(item[1][position] for position in positions) == self._find_key:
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
            raise ValueError("RecordId não aponta para bloco de dados")
        block = BlockId(file_id, record_id.block_no)
        with self.pool.page(block) as page:
            if read_record(page, record_id.slot_no) is None:
                raise KeyError(record_id)
        with self.pool.page(block, write=True) as page:
            delete_record(page, record_id.slot_no)
            self._free_space[record_id.block_no] = free_space(page)

    def reset(self) -> None:
        """Posiciona o cursor antes do primeiro registro."""
        self._next_block = 1
        self._pending: list[tuple[RecordId, bytes]] = []
        self._pending_index = 0
        self._find_key: tuple | None = None

    def scan(self) -> tuple[RecordId, tuple] | None:
        """Devolve o próximo registro do scan, ou None ao chegar ao fim."""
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
            with self.pool.page(BlockId(file_id, block_no)) as page:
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
