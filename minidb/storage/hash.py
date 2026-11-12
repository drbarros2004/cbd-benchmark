"""Hash externo estático com buckets encadeados por overflow."""

import hashlib
import struct

from minidb.buffer import Area, BufferPool
from minidb.files import BlockId
from minidb.storage.heap import RecordId
from minidb.storage.keys import encode_key, key_fields, normalize_key, row_key
from minidb.storage.page import (
    delete_record,
    free_space,
    initialize_page,
    insert_record,
    read_record,
    records,
)
from minidb.storage.record import decode_record, encode_record
from minidb.storage.schema import Schema

_NEXT = struct.Struct("<I")


class HashFile:
    """Organização primária por hash estático sobre um ou mais campos."""

    def __init__(
        self,
        pool: BufferPool,
        name: str,
        schema: Schema,
        fields: tuple[str, ...],
        bucket_count: int,
        unique: bool = False,
    ) -> None:
        if bucket_count < 1:
            raise ValueError("hash exige ao menos um bucket")
        self.pool = pool
        self.name = name
        self.schema = schema
        self.fields = fields
        self.bucket_count = bucket_count
        self.unique = unique
        self._key_fields = key_fields(schema, fields)
        self._file_id: int | None = None
        self.reset()

    def create(self) -> None:
        """Cria os buckets-base vazios."""
        self._require_closed()
        self._file_id = self.pool.create_file(self.name, Area.DATA)
        for _ in range(self.bucket_count):
            block = self.pool.allocate(self._file_id)
            with self.pool.page(block, write=True) as page:
                _initialize_bucket(page)
        self.reset()

    def open(self) -> None:
        """Abre uma organização hash existente."""
        self._require_closed()
        self._file_id = self.pool.open_file(self.name, Area.DATA)
        if self.pool.num_blocks(self._file_id) < self.bucket_count + 1:
            self.close()
            raise ValueError("arquivo menor que o diretório de buckets")
        self.reset()

    def close(self) -> None:
        """Fecha o arquivo hash."""
        file_id = self._require_open()
        self.pool.close(file_id)
        self._file_id = None
        self.reset()

    def insert(self, row: tuple) -> RecordId:
        """Insere a linha no bucket da sua chave, criando overflow quando necessário."""
        encoded = encode_record(self.schema, row)
        if len(encoded) + 12 > self.pool.block_size:
            raise ValueError("registro não cabe em um bucket")
        key = row_key(self.schema, self.fields, row)
        if self.unique and self.find(key) is not None:
            raise ValueError(f"chave duplicada: {key}")
        return self._insert_encoded(key, encoded)

    def read(self, record_id: RecordId) -> tuple:
        """Lê uma linha pelo ponteiro de registro."""
        file_id = self._require_open()
        with self.pool.page(BlockId(file_id, record_id.block_no)) as page:
            encoded = read_record(page, record_id.slot_no)
        if encoded is None:
            raise KeyError(record_id)
        return decode_record(self.schema, encoded)

    def delete(self, record_id: RecordId) -> None:
        """Remove a linha indicada sem quebrar a cadeia de overflow."""
        file_id = self._require_open()
        block = BlockId(file_id, record_id.block_no)
        with self.pool.page(block) as page:
            encoded = read_record(page, record_id.slot_no)
            if encoded is None or record_id.slot_no == 0:
                raise KeyError(record_id)
        with self.pool.page(block, write=True) as page:
            delete_record(page, record_id.slot_no)

    def find(self, key: object) -> tuple[RecordId, tuple] | None:
        """Posiciona a busca na chave e devolve a primeira linha."""
        values = normalize_key(self._key_fields, key)
        self._find_key = values
        self._find_block = self._bucket(values)
        self._find_pending = []
        self._find_index = 0
        return self.find_next()

    def find_next(self) -> tuple[RecordId, tuple] | None:
        """Devolve a próxima linha da chave posicionada por find."""
        file_id = self._require_open()
        if self._find_key is None:
            return None
        while True:
            if self._find_index < len(self._find_pending):
                record_id, row = self._find_pending[self._find_index]
                self._find_index += 1
                return record_id, row
            if self._find_block == 0:
                return None

            block_no = self._find_block
            with self.pool.page(BlockId(file_id, block_no)) as page:
                next_block = _next_bucket(page)
                copied = records(page)[1:]
            self._find_block = next_block
            self._find_pending = []
            for slot_no, encoded in copied:
                row = decode_record(self.schema, encoded)
                if row_key(self.schema, self.fields, row) == self._find_key:
                    self._find_pending.append((RecordId(block_no, slot_no), row))
            self._find_index = 0

    def find_all(self, key: object) -> list[tuple[RecordId, tuple]]:
        """Devolve todas as linhas da chave."""
        result = []
        item = self.find(key)
        while item is not None:
            result.append(item)
            item = self.find_next()
        return result

    def reset(self) -> None:
        """Posiciona o cursor sequencial antes do primeiro bucket."""
        self._scan_block = 1
        self._scan_pending: list[tuple[RecordId, bytes]] = []
        self._scan_index = 0
        self._find_key: tuple | None = None
        self._find_block = 0
        self._find_pending: list[tuple[RecordId, tuple]] = []
        self._find_index = 0

    def scan(self) -> tuple[RecordId, tuple] | None:
        """Varre todos os blocos de bucket e overflow uma vez."""
        file_id = self._require_open()
        while True:
            if self._scan_index < len(self._scan_pending):
                record_id, encoded = self._scan_pending[self._scan_index]
                self._scan_index += 1
                return record_id, decode_record(self.schema, encoded)
            if self._scan_block >= self.pool.num_blocks(file_id):
                return None

            block_no = self._scan_block
            self._scan_block += 1
            with self.pool.page(BlockId(file_id, block_no)) as page:
                copied = records(page)[1:]
            self._scan_pending = [
                (RecordId(block_no, slot_no), encoded) for slot_no, encoded in copied
            ]
            self._scan_index = 0

    def _insert_encoded(self, key: tuple, encoded: bytes) -> RecordId:
        file_id = self._require_open()
        block_no = self._bucket(key)
        while True:
            block = BlockId(file_id, block_no)
            with self.pool.page(block) as page:
                available = free_space(page)
                next_block = _next_bucket(page)
            if available >= len(encoded):
                with self.pool.page(block, write=True) as page:
                    slot_no = insert_record(page, encoded)
                return RecordId(block_no, slot_no)
            if next_block:
                block_no = next_block
                continue

            overflow = self.pool.allocate(file_id)
            with self.pool.page(overflow, write=True) as page:
                _initialize_bucket(page)
                slot_no = insert_record(page, encoded)
            with self.pool.page(block, write=True) as page:
                _set_next_bucket(page, overflow.block_no)
            return RecordId(overflow.block_no, slot_no)

    def _bucket(self, key: tuple) -> int:
        encoded = encode_key(self._key_fields, key)
        digest = hashlib.blake2b(encoded, digest_size=8).digest()
        return 1 + int.from_bytes(digest, "little") % self.bucket_count

    def _require_open(self) -> int:
        if self._file_id is None:
            raise RuntimeError("hash fechado")
        return self._file_id

    def _require_closed(self) -> None:
        if self._file_id is not None:
            raise RuntimeError("hash já está aberto")


def _initialize_bucket(page: memoryview) -> None:
    initialize_page(page)
    insert_record(page, _NEXT.pack(0))


def _next_bucket(page: memoryview) -> int:
    metadata = read_record(page, 0)
    if metadata is None or len(metadata) != _NEXT.size:
        raise ValueError("metadado de bucket inválido")
    return _NEXT.unpack(metadata)[0]


def _set_next_bucket(page: memoryview, block_no: int) -> None:
    delete_record(page, 0)
    if insert_record(page, _NEXT.pack(block_no)) != 0:
        raise RuntimeError("slot de metadado do bucket mudou")
