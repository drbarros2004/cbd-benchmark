"""Hash externo estático com encadeamento de blocos de overflow."""

from collections.abc import Iterator
from struct import Struct
from zlib import crc32

from minidb.buffer import Area, BufferPool
from minidb.storage.organized import Item, OrganizedFile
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
from minidb.storage.schema import Schema

_LINK = Struct("<I")
_FIRST_BUCKET = 2  # o bloco 1 é o diretório


class HashFile(OrganizedFile):
    """Arquivo de dados com buckets fixos e registros em slotted pages."""

    def __init__(
        self,
        pool: BufferPool,
        name: str,
        schema: Schema,
        fields: tuple[str, ...],
        *,
        unique: bool,
        buckets: int,
        area: Area = Area.DATA,
    ) -> None:
        super().__init__(pool, name, schema, fields, unique=unique, area=area)
        if type(buckets) is not int or not 1 <= buckets < 2**32 - 1:
            raise ValueError("número de buckets inválido")
        if not 12 <= pool.block_size - _LINK.size <= 65535:
            raise ValueError("tamanho de bucket inválido")
        self.buckets = buckets

    def create(self) -> None:
        """Cria o diretório e os blocos iniciais dos buckets."""
        self._start(create=True)
        metadata = self._allocate()
        with self.pool.page(self._block(metadata), write=True) as page:
            _LINK.pack_into(page, 0, self.buckets)
        for _ in range(self.buckets):
            self._new_bucket()

    def open(self) -> None:
        """Reabre a tabela com o tamanho de diretório gravado no arquivo."""
        self._start(create=False)
        try:
            with self.pool.page(self._block(1)) as page:
                buckets = _LINK.unpack_from(page)[0]
            if not 1 <= buckets <= self.pool.num_blocks(self._block(0).file_id) - 2:
                raise ValueError("diretório de hash inválido")
        except Exception:
            self.close()
            raise
        self.buckets = buckets

    def _new_bucket(self) -> int:
        number = self._allocate()
        with self.pool.page(self._block(number), write=True) as page:
            with page[_LINK.size :] as payload:
                initialize_page(payload)
        return number

    def _head(self, key: tuple) -> int:
        return _FIRST_BUCKET + crc32(self._encode_key(key)) % self.buckets

    def _chain(self, head: int) -> Iterator[tuple[int, int, list[tuple[int, bytes]], int]]:
        number = head
        while number:
            with self.pool.page(self._block(number), area=self._scan_area) as page:
                following = _LINK.unpack_from(page)[0]
                with page[_LINK.size :] as payload:
                    rows = records(payload)
                    available = free_space(payload)
            yield number, following, rows, available
            number = following

    def insert(self, row: tuple) -> RecordId:
        """Insere no primeiro bloco com espaço ou estende a cadeia."""
        encoded = encode_record(self.schema, row)
        if len(encoded) > max_record_size(self.pool.block_size - _LINK.size):
            raise ValueError("registro não cabe em um bucket")
        key = self._key(decode_record(self.schema, encoded))
        available_block = None
        for number, _, rows, available in self._chain(self._head(key)):
            if self.unique and any(
                self._key(decode_record(self.schema, data)) == key for _, data in rows
            ):
                raise ValueError("chave duplicada")
            if available_block is None and available >= len(encoded):
                available_block = number
                if not self.unique:
                    break

        if available_block is None:
            available_block = self._new_bucket()
            with self.pool.page(self._block(number), write=True) as page:
                _LINK.pack_into(page, 0, available_block)

        with self.pool.page(self._block(available_block), write=True) as page:
            with page[_LINK.size :] as payload:
                slot = insert_record(payload, encoded)
        self.reset()
        return RecordId(available_block, slot)

    def read(self, record_id: RecordId) -> tuple:
        """Lê um registro pelo seu ponteiro físico."""
        if record_id.block_no < 2:
            raise KeyError(record_id)
        with self.pool.page(self._block(record_id.block_no)) as page:
            with page[_LINK.size :] as payload:
                encoded = read_record(payload, record_id.slot_no)
        if encoded is None:
            raise KeyError(record_id)
        return decode_record(self.schema, encoded)

    def delete(self, record_id: RecordId) -> None:
        """Remove o registro pela cadeia do seu bucket e libera overflow vazio."""
        row = self.read(record_id)
        head = self._head(self._key(row))
        previous = None
        for number, following, rows, _ in self._chain(head):
            if number == record_id.block_no:
                with self.pool.page(self._block(number), write=True) as page:
                    with page[_LINK.size :] as payload:
                        delete_record(payload, record_id.slot_no)
                if previous is not None and len(rows) == 1:
                    with self.pool.page(self._block(previous), write=True) as page:
                        _LINK.pack_into(page, 0, following)
                    self.pool.free(self._block(number))
                self.reset()
                return
            previous = number
        raise KeyError(record_id)

    def _rows(self, head: int) -> Iterator[Item]:
        for number, _, rows, _ in self._chain(head):
            for slot, data in rows:
                yield RecordId(number, slot), decode_record(self.schema, data)

    def _matching(self, key: tuple) -> Iterator[Item]:
        for item in self._rows(self._head(key)):
            if self._key(item[1]) == key:
                yield item

    def bucket(self, index: int) -> Iterator[Item]:
        """Percorre os registros de um bucket e de toda a sua cadeia de overflow."""
        if not 0 <= index < self.buckets:
            raise ValueError(f"bucket inexistente: {index}")
        return self._rows(_FIRST_BUCKET + index)

    def _entries(self) -> Iterator[Item]:
        for index in range(self.buckets):
            yield from self.bucket(index)
