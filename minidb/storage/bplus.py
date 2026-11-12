"""B+ tree persistente com folhas encadeadas e divisões propagadas."""

import bisect
import struct

from minidb.buffer import Area, BufferPool
from minidb.files import BlockId
from minidb.storage.heap import RecordId
from minidb.storage.keys import (
    decode_key,
    encode_key,
    key_fields,
    max_record_size,
    normalize_key,
    row_key,
)
from minidb.storage.page import initialize_page, insert_record, read_record, records
from minidb.storage.record import decode_record, encode_record
from minidb.storage.schema import Schema

_TREE = struct.Struct("<III")  # raiz, capacidade da folha, máximo de chaves internas
_NODE = struct.Struct("<BI")  # tipo, próximo da folha ou primeiro filho interno
_KEY_SIZE = struct.Struct("<H")
_CHILD = struct.Struct("<I")
_LEAF = 1
_INTERNAL = 2


class BPlusFile:
    """Organização primária B+ tree sobre um ou mais campos."""

    def __init__(
        self,
        pool: BufferPool,
        name: str,
        schema: Schema,
        fields: tuple[str, ...],
        unique: bool = False,
    ) -> None:
        self.pool = pool
        self.name = name
        self.schema = schema
        self.fields = fields
        self.unique = unique
        self._key_fields = key_fields(schema, fields)
        key_schema = Schema(
            "_key", self._key_fields, key=tuple(field.name for field in self._key_fields)
        )
        self._leaf_capacity = (pool.block_size - 13) // (max_record_size(schema) + 4)
        internal_entry = max_record_size(key_schema) + _KEY_SIZE.size + _CHILD.size
        self._internal_capacity = (pool.block_size - 13) // (internal_entry + 4)
        if self._leaf_capacity < 2 or self._internal_capacity < 2:
            raise ValueError("bloco pequeno demais para B+ tree")
        self._file_id: int | None = None
        self._root = 0
        self.reset()

    def create(self) -> None:
        """Cria a árvore com uma folha-raiz vazia."""
        self._require_closed()
        self._file_id = self.pool.create_file(self.name, Area.DATA)
        metadata = self.pool.allocate(self._file_id)
        root = self.pool.allocate(self._file_id)
        self._root = root.block_no
        with self.pool.page(metadata, write=True) as page:
            page[:] = bytes(len(page))
            _TREE.pack_into(page, 0, self._root, self._leaf_capacity, self._internal_capacity)
        self._write_leaf(self._root, [], 0)
        self.reset()

    def open(self) -> None:
        """Abre uma árvore existente e lê sua raiz pelo buffer pool."""
        self._require_closed()
        self._file_id = self.pool.open_file(self.name, Area.DATA)
        if self.pool.num_blocks(self._file_id) < 3:
            self.close()
            raise ValueError("arquivo B+ tree incompleto")
        with self.pool.page(BlockId(self._file_id, 1)) as page:
            root, leaf_capacity, internal_capacity = _TREE.unpack_from(page)
        if (leaf_capacity, internal_capacity) != (self._leaf_capacity, self._internal_capacity):
            self.close()
            raise ValueError("capacidades da B+ tree incompatíveis com esquema ou bloco")
        self._root = root
        self.reset()

    def close(self) -> None:
        """Fecha a B+ tree."""
        file_id = self._require_open()
        self.pool.close(file_id)
        self._file_id = None
        self._root = 0
        self.reset()

    def insert(self, row: tuple) -> RecordId:
        """Insere uma linha e propaga divisões até a raiz quando necessário."""
        encoded = encode_record(self.schema, row)
        key = row_key(self.schema, self.fields, row)
        if self.unique and self.find(key) is not None:
            raise ValueError(f"chave duplicada: {key}")

        leaf, path = self._find_leaf(key, right=True)
        rows, next_leaf = self._read_leaf(leaf)
        keys = [
            row_key(self.schema, self.fields, decode_record(self.schema, item)) for item in rows
        ]
        position = bisect.bisect_right(keys, key)
        rows.insert(position, encoded)
        if len(rows) <= self._leaf_capacity:
            self._write_leaf(leaf, rows, next_leaf)
            return RecordId(leaf, position + 1)

        split = (len(rows) + 1) // 2
        left_rows, right_rows = rows[:split], rows[split:]
        right = self.pool.allocate(self._require_open()).block_no
        self._write_leaf(leaf, left_rows, right)
        self._write_leaf(right, right_rows, next_leaf)
        separator = row_key(self.schema, self.fields, decode_record(self.schema, right_rows[0]))
        self._insert_parent(path, leaf, separator, right)
        if position < split:
            return RecordId(leaf, position + 1)
        return RecordId(right, position - split + 1)

    def read(self, record_id: RecordId) -> tuple:
        """Lê uma linha pelo bloco de folha e slot atuais."""
        file_id = self._require_open()
        if record_id.slot_no < 1:
            raise KeyError(record_id)
        with self.pool.page(BlockId(file_id, record_id.block_no)) as page:
            kind, _ = _node_metadata(page)
            if kind != _LEAF:
                raise KeyError(record_id)
            encoded = read_record(page, record_id.slot_no)
        if encoded is None:
            raise KeyError(record_id)
        return decode_record(self.schema, encoded)

    def find(self, key: object) -> tuple[RecordId, tuple] | None:
        """Devolve a primeira linha de uma chave."""
        found = self.find_all(key)
        return found[0] if found else None

    def find_all(self, key: object) -> list[tuple[RecordId, tuple]]:
        """Devolve todas as linhas da chave, mesmo quando cruzam folhas."""
        values = normalize_key(self._key_fields, key)
        leaf, _ = self._find_leaf(values, right=False)
        result = []
        while leaf:
            rows, next_leaf = self._read_leaf(leaf)
            stop = False
            for slot_no, encoded in enumerate(rows, start=1):
                row = decode_record(self.schema, encoded)
                current = row_key(self.schema, self.fields, row)
                if current == values:
                    result.append((RecordId(leaf, slot_no), row))
                elif current > values:
                    stop = True
                    break
            if stop or not next_leaf:
                break
            if rows:
                last = row_key(self.schema, self.fields, decode_record(self.schema, rows[-1]))
                if last > values:
                    break
            leaf = next_leaf
        return result

    def find_range(
        self, low: object | None = None, high: object | None = None
    ) -> list[tuple[RecordId, tuple]]:
        """Devolve o intervalo inclusivo em ordem de chave."""
        low_key = normalize_key(self._key_fields, low) if low is not None else None
        high_key = normalize_key(self._key_fields, high) if high is not None else None
        if low_key is not None and high_key is not None and low_key > high_key:
            return []
        leaf = (
            self._leftmost_leaf() if low_key is None else self._find_leaf(low_key, right=False)[0]
        )
        result = []
        while leaf:
            rows, next_leaf = self._read_leaf(leaf)
            for slot_no, encoded in enumerate(rows, start=1):
                row = decode_record(self.schema, encoded)
                key = row_key(self.schema, self.fields, row)
                if low_key is not None and key < low_key:
                    continue
                if high_key is not None and key > high_key:
                    return result
                result.append((RecordId(leaf, slot_no), row))
            leaf = next_leaf
        return result

    def reset(self) -> None:
        """Posiciona a varredura ordenada antes da primeira folha."""
        self._scan_leaf = 0
        self._scan_started = False
        self._scan_pending: list[tuple[RecordId, bytes]] = []
        self._scan_index = 0

    def scan(self) -> tuple[RecordId, tuple] | None:
        """Varre as folhas encadeadas em ordem de chave."""
        self._require_open()
        while True:
            if self._scan_index < len(self._scan_pending):
                record_id, encoded = self._scan_pending[self._scan_index]
                self._scan_index += 1
                return record_id, decode_record(self.schema, encoded)
            if not self._scan_started:
                self._scan_leaf = self._leftmost_leaf()
                self._scan_started = True
            elif self._scan_leaf == 0:
                return None

            leaf = self._scan_leaf
            rows, next_leaf = self._read_leaf(leaf)
            self._scan_pending = [
                (RecordId(leaf, slot_no), encoded) for slot_no, encoded in enumerate(rows, start=1)
            ]
            self._scan_index = 0
            self._scan_leaf = next_leaf
            if not self._scan_pending and next_leaf == 0:
                return None

    @property
    def height(self) -> int:
        """Número de níveis da raiz até as folhas."""
        block = self._root
        height = 0
        while block:
            height += 1
            kind, first, _ = self._read_node(block)
            if kind == _LEAF:
                return height
            block = first
        return height

    def _find_leaf(self, key: tuple, right: bool) -> tuple[int, list[tuple[int, int]]]:
        block = self._root
        path = []
        while True:
            kind, first, entries = self._read_node(block)
            if kind == _LEAF:
                return block, path
            keys = [entry[0] for entry in entries]
            child_index = bisect.bisect_right(keys, key) if right else bisect.bisect_left(keys, key)
            children = [first] + [child for _, child in entries]
            path.append((block, child_index))
            block = children[child_index]

    def _leftmost_leaf(self) -> int:
        block = self._root
        while True:
            kind, first, _ = self._read_node(block)
            if kind == _LEAF:
                return block
            block = first

    def _insert_parent(
        self, path: list[tuple[int, int]], left: int, key: tuple, right: int
    ) -> None:
        if not path:
            root = self.pool.allocate(self._require_open()).block_no
            self._write_internal(root, left, [(key, right)])
            self._set_root(root)
            return

        parent, child_index = path.pop()
        kind, first, entries = self._read_node(parent)
        if kind != _INTERNAL:
            raise ValueError("pai da B+ tree não é interno")
        keys = [entry[0] for entry in entries]
        children = [first] + [child for _, child in entries]
        if children[child_index] != left:
            raise ValueError("caminho da B+ tree ficou inconsistente")
        keys.insert(child_index, key)
        children.insert(child_index + 1, right)
        if len(keys) <= self._internal_capacity:
            self._write_internal(parent, children[0], list(zip(keys, children[1:], strict=True)))
            return

        middle = len(keys) // 2
        promoted = keys[middle]
        left_keys = keys[:middle]
        right_keys = keys[middle + 1 :]
        left_children = children[: middle + 1]
        right_children = children[middle + 1 :]
        sibling = self.pool.allocate(self._require_open()).block_no
        self._write_internal(
            parent,
            left_children[0],
            list(zip(left_keys, left_children[1:], strict=True)),
        )
        self._write_internal(
            sibling,
            right_children[0],
            list(zip(right_keys, right_children[1:], strict=True)),
        )
        self._insert_parent(path, parent, promoted, sibling)

    def _read_node(self, block_no: int):
        file_id = self._require_open()
        with self.pool.page(BlockId(file_id, block_no)) as page:
            kind, first = _node_metadata(page)
            copied = records(page)[1:]
        if kind == _LEAF:
            return kind, first, copied
        if kind != _INTERNAL:
            raise ValueError("tipo de nó B+ inválido")
        entries = [_decode_internal(self._key_fields, encoded) for _, encoded in copied]
        return kind, first, entries

    def _read_leaf(self, block_no: int) -> tuple[list[bytes], int]:
        kind, next_leaf, copied = self._read_node(block_no)
        if kind != _LEAF:
            raise ValueError("bloco não é folha da B+ tree")
        return [encoded for _, encoded in copied], next_leaf

    def _write_leaf(self, block_no: int, rows: list[bytes], next_leaf: int) -> None:
        file_id = self._require_open()
        with self.pool.page(BlockId(file_id, block_no), write=True) as page:
            initialize_page(page)
            insert_record(page, _NODE.pack(_LEAF, next_leaf))
            for encoded in rows:
                insert_record(page, encoded)

    def _write_internal(self, block_no: int, first: int, entries: list[tuple[tuple, int]]) -> None:
        file_id = self._require_open()
        with self.pool.page(BlockId(file_id, block_no), write=True) as page:
            initialize_page(page)
            insert_record(page, _NODE.pack(_INTERNAL, first))
            for key, child in entries:
                insert_record(page, _encode_internal(self._key_fields, key, child))

    def _set_root(self, block_no: int) -> None:
        file_id = self._require_open()
        self._root = block_no
        with self.pool.page(BlockId(file_id, 1), write=True) as page:
            _TREE.pack_into(page, 0, self._root, self._leaf_capacity, self._internal_capacity)

    def _require_open(self) -> int:
        if self._file_id is None:
            raise RuntimeError("B+ tree fechada")
        return self._file_id

    def _require_closed(self) -> None:
        if self._file_id is not None:
            raise RuntimeError("B+ tree já está aberta")


def _node_metadata(page: memoryview) -> tuple[int, int]:
    metadata = read_record(page, 0)
    if metadata is None or len(metadata) != _NODE.size:
        raise ValueError("metadado de nó B+ inválido")
    return _NODE.unpack(metadata)


def _encode_internal(fields, key: tuple, child: int) -> bytes:
    encoded = encode_key(fields, key)
    return _KEY_SIZE.pack(len(encoded)) + encoded + _CHILD.pack(child)


def _decode_internal(fields, data: bytes) -> tuple[tuple, int]:
    if len(data) < _KEY_SIZE.size + _CHILD.size:
        raise ValueError("entrada interna B+ truncada")
    size = _KEY_SIZE.unpack_from(data)[0]
    end = _KEY_SIZE.size + size
    if end + _CHILD.size != len(data):
        raise ValueError("entrada interna B+ com tamanho inválido")
    key = decode_key(fields, data[_KEY_SIZE.size : end])
    child = _CHILD.unpack_from(data, end)[0]
    return key, child
