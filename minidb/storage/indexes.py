"""Índices secundários armazenados na área de índice do buffer pool."""

from collections.abc import Iterator
from struct import Struct

from minidb.buffer import Area, BufferPool
from minidb.storage.bplus import BPlusFile
from minidb.storage.page import (
    RecordId,
    free_space,
    initialize_page,
    insert_record,
    max_record_size,
    records,
)
from minidb.storage.record import decode_record, encode_record
from minidb.storage.schema import Field, FieldType, Schema
from minidb.storage.static_hash import HashFile

_LINK = Struct("<I")
_POSTING_HEADER = Struct("<II")  # próximo bloco e cauda (somente na cabeça)
_POINTER = Struct("<II")
type Reference = RecordId | tuple


def _entry_schema(schema: Schema, fields: tuple[str, ...], *payload_names: str) -> Schema:
    by_name = {field.name: field for field in schema.fields}
    payload = tuple(Field(name, FieldType.INT) for name in payload_names)
    return Schema(schema.name, (*[by_name[name] for name in fields], *payload), fields)


class _Index[File: (BPlusFile, HashFile)]:
    def __init__(self, file: File) -> None:
        self._file = file

    def create(self) -> None:
        """Cria um índice vazio."""
        self._file.create()

    def open(self) -> None:
        """Abre um índice existente."""
        self._file.open()

    def close(self) -> None:
        """Fecha o índice e grava suas páginas."""
        self._file.close()

    @property
    def data_blocks(self) -> int:
        """Devolve o número de blocos usados pelo índice."""
        return self._file.data_blocks

    @property
    def fields(self) -> tuple[str, ...]:
        """Campos indexados."""
        return self._file.key_schema.key

    @property
    def file_id(self) -> int:
        """Identificador do arquivo do índice no pool."""
        return self._file.file_id


class HashIndex(_Index[HashFile]):
    """Índice UNIQUE para ponteiros físicos de um heap."""

    def __init__(
        self,
        pool: BufferPool,
        name: str,
        schema: Schema,
        fields: tuple[str, ...],
        *,
        buckets: int,
    ) -> None:
        entries = self.entry_schema(schema, fields)
        super().__init__(
            HashFile(pool, name, entries, fields, unique=True, buckets=buckets, area=Area.INDEX)
        )

    @staticmethod
    def entry_schema(schema: Schema, fields: tuple[str, ...]) -> Schema:
        """Esquema da entrada: os campos indexados e o ponteiro (bloco, slot) no heap."""
        return _entry_schema(schema, fields, "$block", "$slot")

    def insert(self, key: object, reference: RecordId) -> None:
        """Associa uma chave única a um ponteiro físico."""
        values = self._file._normalize_key(key)
        self._file.insert((*values, reference.block_no, reference.slot_no))

    def find_all(self, key: object) -> list[RecordId]:
        """Devolve o ponteiro da chave, quando presente."""
        return [RecordId(*row[-2:]) for _, row in self._file.find_all(key)]

    def delete(self, key: object, reference: RecordId) -> None:
        """Remove a entrada que corresponde à chave e ao ponteiro."""
        item = self._file.find(key)
        if item is None or RecordId(*item[1][-2:]) != reference:
            raise KeyError((key, reference))
        self._file.delete(item[0])


class BPlusIndex(_Index[BPlusFile]):
    """Índice NOT UNIQUE com uma cadeia de referências por valor."""

    def __init__(
        self,
        pool: BufferPool,
        name: str,
        schema: Schema,
        fields: tuple[str, ...],
        *,
        primary: BPlusFile | None = None,
    ) -> None:
        entries = _entry_schema(schema, fields, "$head")
        super().__init__(BPlusFile(pool, name, entries, fields, unique=True, area=Area.INDEX))
        self.pool = pool
        self._reference_schema = None if primary is None else primary.reference_schema

    @property
    def height(self) -> int:
        """Níveis da árvore do índice, da raiz até uma folha."""
        return self._file.height

    def level_blocks(self) -> list[int]:
        """Blocos de cada nível da árvore, sem os blocos das listas de ponteiros."""
        return self._file.level_blocks()

    def range_blocks(
        self, lower=None, upper=None, *, include_lower: bool = True, include_upper: bool = True
    ) -> int:
        """Folhas e blocos de listas que a faixa percorre, sem a descida."""
        leaves, lists = set(), 0
        for record_id, row in self._file.find_ordered(
            lower, upper, include_lower=include_lower, include_upper=include_upper
        ):
            leaves.add(record_id.block_no)
            lists += sum(1 for _ in self._postings(row[-1]))
        return len(leaves) + lists

    def _encode(self, reference: Reference) -> bytes:
        if self._reference_schema is None:
            if not isinstance(reference, RecordId):
                raise TypeError("o índice exige um ponteiro físico")
            return _POINTER.pack(reference.block_no, reference.slot_no)
        if not isinstance(reference, tuple):
            raise TypeError("o índice exige uma referência lógica")
        return encode_record(self._reference_schema, reference)

    def _decode(self, data: bytes) -> Reference:
        if self._reference_schema is None:
            return RecordId(*_POINTER.unpack(data))
        return decode_record(self._reference_schema, data)

    def _new_posting(self, data: bytes) -> int:
        number = self._file._allocate()
        with self.pool.page(self._file._block(number), write=True) as page:
            with page[_POSTING_HEADER.size :] as payload:
                initialize_page(payload)
                insert_record(payload, data)
        return number

    def insert(self, key: object, reference: Reference) -> None:
        """Acrescenta a referência ao fim da lista da chave."""
        data = self._encode(reference)
        if len(data) > max_record_size(self.pool.block_size - _POSTING_HEADER.size):
            raise ValueError("referência não cabe no bloco do índice")
        values = self._file._normalize_key(key)
        item = self._file.find(values)
        if item is None:
            self._file.insert((*values, self._new_posting(data)))
            return

        head = item[1][-1]
        with self.pool.page(self._file._block(head)) as page:
            tail = _POSTING_HEADER.unpack_from(page)[1] or head
        with self.pool.page(self._file._block(tail), write=True) as page:
            with page[_POSTING_HEADER.size :] as payload:
                if free_space(payload) >= len(data):
                    insert_record(payload, data)
                    return

        new = self._new_posting(data)
        with self.pool.page(self._file._block(tail), write=True) as page:
            _LINK.pack_into(page, 0, new)
        with self.pool.page(self._file._block(head), write=True) as page:
            _LINK.pack_into(page, _LINK.size, new)

    def _postings(self, head: int) -> Iterator[tuple[int, int, list[bytes]]]:
        number = head
        while number:
            with self.pool.page(self._file._block(number)) as page:
                following = _LINK.unpack_from(page)[0]
                with page[_POSTING_HEADER.size :] as payload:
                    rows = [data for _, data in records(payload)]
            yield number, following, rows
            number = following

    def _references(self, head: int) -> Iterator[Reference]:
        for _, _, rows in self._postings(head):
            for data in rows:
                yield self._decode(data)

    def find_all(self, key: object) -> Iterator[Reference]:
        """Percorre todas as referências da chave em ordem de inserção."""
        item = self._file.find(key)
        if item is not None:
            yield from self._references(item[1][-1])

    def find_ordered(
        self, lower=None, upper=None, *, include_lower: bool = True, include_upper: bool = True
    ) -> Iterator[tuple[object, Reference]]:
        """Percorre as chaves da faixa e todas as suas referências."""
        for _, row in self._file.find_ordered(
            lower, upper, include_lower=include_lower, include_upper=include_upper
        ):
            for reference in self._references(row[-1]):
                yield row[:-1], reference

    def delete(self, key: object, reference: Reference) -> None:
        """Remove a referência e libera a entrada quando sua lista se esvazia."""
        item = self._file.find(key)
        if item is None:
            raise KeyError((key, reference))
        record_id, row = item
        head = row[-1]
        previous = None
        for number, following, rows in self._postings(head):
            for index, data in enumerate(rows):
                if self._decode(data) == reference:
                    del rows[index]
                    self._remove_posting(record_id, head, previous, number, following, rows)
                    return
            previous = number
        raise KeyError((key, reference))

    def _remove_posting(
        self,
        record_id: RecordId,
        head: int,
        previous: int | None,
        number: int,
        following: int,
        rows: list[bytes],
    ) -> None:
        if rows or previous is None and following:
            with self.pool.page(self._file._block(number), write=True) as page:
                with page[_POSTING_HEADER.size :] as payload:
                    initialize_page(payload)
                    for data in rows:
                        insert_record(payload, data)
            return

        if previous is None:
            self._file.delete(record_id)
        else:
            with self.pool.page(self._file._block(previous), write=True) as page:
                _LINK.pack_into(page, 0, following)
            if not following:
                empty_head = False
                with self.pool.page(self._file._block(head), write=True) as page:
                    _LINK.pack_into(page, _LINK.size, 0 if previous == head else previous)
                    if previous == head:
                        with page[_POSTING_HEADER.size :] as payload:
                            empty_head = not records(payload)
                if empty_head:
                    self._file.delete(record_id)
                    self.pool.free(self._file._block(head))
        self.pool.free(self._file._block(number))
