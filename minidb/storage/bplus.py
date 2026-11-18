"""Árvore B+ externa com folhas encadeadas e divisão e fusão por ocupação."""

from bisect import bisect_left, bisect_right
from collections.abc import Iterator
from dataclasses import dataclass
from itertools import accumulate
from struct import Struct

from minidb.buffer import Area, BufferPool
from minidb.storage.heap import RecordId
from minidb.storage.organized import Item, OrganizedFile
from minidb.storage.page import initialize_page, insert_record, records
from minidb.storage.record import decode_record, encode_record, max_encoded_size
from minidb.storage.schema import Schema

_HEADER = Struct("<BI")
_CHILD = Struct("<I")
_ROOT = 1


def _order(key: tuple) -> tuple:
    return tuple((value is not None, value) for value in key)


@dataclass
class _Node:
    leaf: bool
    link: int  # próxima folha ou primeiro filho
    rows: list[bytes]

    def children(self) -> list[int]:
        return [self.link, *(_CHILD.unpack_from(row)[0] for row in self.rows)]


class BPlusFile(OrganizedFile):
    """Organiza os registros nas folhas pela chave configurada."""

    def __init__(
        self,
        pool: BufferPool,
        name: str,
        schema: Schema,
        fields: tuple[str, ...],
        *,
        unique: bool,
        area: Area = Area.DATA,
    ) -> None:
        super().__init__(pool, name, schema, fields, unique=unique, area=area)
        sort_fields = fields
        if not unique:
            if not schema.key:
                raise ValueError("organização NOT UNIQUE exige chave primária para desempate")
            sort_fields += tuple(name for name in schema.key if name not in fields)
        self._sort_positions = tuple(schema.names.index(name) for name in sort_fields)
        self.reference_schema = Schema(
            name, tuple(schema.fields[i] for i in self._sort_positions), sort_fields
        )
        space = pool.block_size - _HEADER.size - 4  # cabeçalho do nó e da slotted page
        self._leaf_capacity = space
        self._internal_capacity = space // (
            max_encoded_size(self.reference_schema) + _CHILD.size + 4
        )
        if self._leaf_capacity < 8 or self._internal_capacity < 2 or pool.block_size > 65535:
            raise ValueError("bloco pequeno para o esquema da árvore ou fora do limite da página")

    def create(self) -> None:
        """Cria a árvore com uma folha vazia."""
        self._start(create=True)
        self._write_node(self._allocate(), _Node(True, 0, []))

    def open(self) -> None:
        """Abre uma árvore existente."""
        self._start(create=False)
        try:
            self._read_node(_ROOT)
        except Exception:
            self.close()
            raise

    def _read_node(self, number: int) -> _Node:
        with self.pool.page(self._block(number)) as page:
            leaf, link = _HEADER.unpack_from(page)
            if leaf not in (0, 1) or (not leaf and not link):
                raise ValueError("cabeçalho de nó inválido")
            with page[_HEADER.size :] as payload:
                return _Node(bool(leaf), link, [row for _, row in records(payload)])

    def _write_node(self, number: int, node: _Node) -> None:
        with self.pool.page(self._block(number), write=True) as page:
            _HEADER.pack_into(page, 0, node.leaf, node.link)
            with page[_HEADER.size :] as payload:
                initialize_page(payload)
                for row in node.rows:
                    insert_record(payload, row)

    def _sort_key(self, row: tuple) -> tuple:
        return tuple(row[i] for i in self._sort_positions)

    def reference(self, row: tuple) -> tuple:
        """Devolve a chave completa estável usada pelos índices secundários."""
        canonical = decode_record(self.schema, encode_record(self.schema, row))
        return self._sort_key(canonical)

    def _encode_reference(self, key: tuple) -> bytes:
        self._encode_key(key[: len(self.positions)])
        return encode_record(self.reference_schema, key)

    def _keys(self, node: _Node, length: int | None = None) -> list[tuple]:
        if node.leaf:
            keys = [self._sort_key(decode_record(self.schema, row)) for row in node.rows]
        else:
            keys = [decode_record(self.reference_schema, row[_CHILD.size :]) for row in node.rows]
        return [_order(key[:length]) for key in keys]

    def _capacity(self, node: _Node) -> int:
        return self._leaf_capacity if node.leaf else self._internal_capacity

    def _minimum(self, node: _Node) -> int:
        capacity = self._capacity(node)
        return (capacity + node.leaf) // 2

    def _used(self, node: _Node) -> int:
        return sum(len(row) + 4 for row in node.rows) if node.leaf else len(node.rows)

    def _leaf_groups(self, rows: list[bytes]) -> list[list[bytes]]:
        offsets = list(accumulate((len(row) + 4 for row in rows), initial=0))
        total = offsets[-1]
        capacity = self._leaf_capacity
        candidates = [
            i
            for i in range(1, len(rows))
            if offsets[i] <= capacity and total - offsets[i] <= capacity
        ]
        if candidates:
            middle = min(candidates, key=lambda i: abs(total - 2 * offsets[i]))
            return [rows[:middle], rows[middle:]]
        # Um registro grande entre dois grupos pode exigir três folhas.
        groups = []
        start = 0
        while start < len(rows):
            end = bisect_right(offsets, offsets[start] + capacity) - 1
            groups.append(rows[start:end])
            start = end
        return groups

    def _descend(
        self, key: tuple | None, *, right: bool = False
    ) -> tuple[int, _Node, list[tuple[int, _Node, int]]]:
        number = _ROOT
        path = []
        node = self._read_node(number)
        locate = bisect_right if right else bisect_left
        while not node.leaf:
            index = 0 if key is None else locate(self._keys(node, len(key)), _order(key))
            path.append((number, node, index))
            number = node.children()[index]
            node = self._read_node(number)
        return number, node, path

    def _split(self, node: _Node, right_number: int) -> tuple[bytes, _Node]:
        middle = len(node.rows) // 2
        if node.leaf:
            left_rows, right_rows = self._leaf_groups(node.rows)
            middle = len(left_rows)
            right = _Node(True, node.link, right_rows)
            key = self._sort_key(decode_record(self.schema, right.rows[0]))
            separator = self._encode_reference(key)
            node.link = right_number
        else:
            pivot = node.rows[middle]
            right = _Node(False, _CHILD.unpack_from(pivot)[0], node.rows[middle + 1 :])
            separator = pivot[_CHILD.size :]
        node.rows = node.rows[:middle]
        return _CHILD.pack(right_number) + separator, right

    def insert(self, row: tuple) -> RecordId:
        """Insere o registro e propaga as divisões até a raiz."""
        encoded = encode_record(self.schema, row)
        if len(encoded) + 4 > self._leaf_capacity:
            raise ValueError("registro não cabe em uma folha")
        key = self._sort_key(decode_record(self.schema, encoded))
        self._encode_reference(key)
        number, node, path = self._descend(key, right=True)
        keys = self._keys(node)
        slot = bisect_right(keys, _order(key))
        if slot and keys[slot - 1] == _order(key):
            raise ValueError("chave duplicada")
        node.rows.insert(slot, encoded)
        inserted = RecordId(number, slot)

        if self._used(node) <= self._leaf_capacity:
            self._write_node(number, node)
            self.reset()
            return inserted

        groups = self._leaf_groups(node.rows)
        numbers = [self._allocate() if number == _ROOT else number]
        numbers.extend(self._allocate() for _ in groups[1:])
        separators = []
        offset = 0
        for i, (leaf_number, rows) in enumerate(zip(numbers, groups, strict=True)):
            following = numbers[i + 1] if i + 1 < len(numbers) else node.link
            self._write_node(leaf_number, _Node(True, following, rows))
            if offset <= slot < offset + len(rows):
                inserted = RecordId(leaf_number, slot - offset)
            offset += len(rows)
            if i:
                separator = self._encode_reference(
                    self._sort_key(decode_record(self.schema, rows[0]))
                )
                separators.append(_CHILD.pack(leaf_number) + separator)
        if not path:
            self._write_node(_ROOT, _Node(False, numbers[0], separators))
            self.reset()
            return inserted
        number, node, child_index = path.pop()
        node.rows[child_index:child_index] = separators
        while self._used(node) > self._internal_capacity:
            right_number = self._allocate()
            separator, right = self._split(node, right_number)
            self._write_node(right_number, right)
            if not path:
                left_number = self._allocate()
                self._write_node(left_number, node)
                self._write_node(_ROOT, _Node(False, left_number, [separator]))
                break
            self._write_node(number, node)
            number, node, child_index = path.pop()
            node.rows.insert(child_index, separator)
        else:
            self._write_node(number, node)
        self.reset()
        return inserted

    def _locate_reference(
        self, reference: tuple
    ) -> tuple[int, _Node, list[tuple[int, _Node, int]], int]:
        key = decode_record(self.reference_schema, self._encode_reference(reference))
        number, node, path = self._descend(key, right=True)
        keys = self._keys(node)
        slot = bisect_left(keys, _order(key))
        if slot == len(keys) or keys[slot] != _order(key):
            raise KeyError(reference)
        return number, node, path, slot

    def read(self, record_id: RecordId | tuple) -> tuple:
        """Lê por chave completa ou pelo ponteiro físico atual da folha."""
        if isinstance(record_id, tuple):
            _, node, _, slot = self._locate_reference(record_id)
            return decode_record(self.schema, node.rows[slot])
        if record_id.block_no < _ROOT or record_id.slot_no < 0:
            raise KeyError(record_id)
        node = self._read_node(record_id.block_no)
        if not node.leaf or record_id.slot_no >= len(node.rows):
            raise KeyError(record_id)
        return decode_record(self.schema, node.rows[record_id.slot_no])

    def delete(self, record_id: RecordId | tuple) -> None:
        """Remove o registro e restaura a ocupação por redistribuição ou fusão."""
        reference = (
            record_id if isinstance(record_id, tuple) else self._sort_key(self.read(record_id))
        )
        number, node, path, slot = self._locate_reference(reference)
        if isinstance(record_id, RecordId) and record_id != RecordId(number, slot):
            raise KeyError(record_id)
        del node.rows[slot]
        while path and self._used(node) < self._minimum(node):
            parent_number, parent, index = path.pop()
            children = parent.children()
            left_index = max(index - 1, 0)
            left_number, right_number = children[left_index : left_index + 2]
            left = node if left_number == number else self._read_node(left_number)
            right = node if right_number == number else self._read_node(right_number)
            if left.leaf:
                left.link = right.link
            else:
                bridge = parent.rows[left_index][_CHILD.size :]
                left.rows.append(_CHILD.pack(right.link) + bridge)
            left.rows.extend(right.rows)
            if self._used(left) > self._capacity(left):
                parent.rows[left_index], right = self._split(left, right_number)
                self._write_node(left_number, left)
                self._write_node(right_number, right)
                self._write_node(parent_number, parent)
                break
            del parent.rows[left_index]
            self._write_node(left_number, left)
            self.pool.free(self._block(right_number))
            number, node = parent_number, parent
        else:
            if number == _ROOT and not node.leaf and not node.rows:
                child = node.link
                self._write_node(_ROOT, self._read_node(child))
                self.pool.free(self._block(child))
            else:
                self._write_node(number, node)
        self.reset()

    def find_ordered(
        self, lower=None, upper=None, *, include_lower: bool = True, include_upper: bool = True
    ) -> Iterator[Item]:
        """Percorre a faixa pela cadeia de folhas, em ordem da chave."""
        low = None if lower is None else self._normalize_key(lower)
        high = None if upper is None else self._normalize_key(upper)
        yield from self._range(low, high, include_lower, include_upper)

    def _range(
        self, low: tuple | None, high: tuple | None, include_low: bool, include_high: bool
    ) -> Iterator[Item]:
        number, node, _ = self._descend(low)
        start = 0
        if low is not None:
            locate = bisect_left if include_low else bisect_right
            start = locate(self._keys(node, len(low)), _order(low))
        high_order = None if high is None else _order(high)
        low_order = None if low is None else _order(low)
        while True:
            for slot in range(start, len(node.rows)):
                row = decode_record(self.schema, node.rows[slot])
                key = _order(self._key(row))
                if low_order is not None and (
                    key < low_order or key == low_order and not include_low
                ):
                    continue
                if high_order is not None and (
                    key > high_order or key == high_order and not include_high
                ):
                    return
                yield RecordId(number, slot), row
            number = node.link
            if not number:
                return
            node = self._read_node(number)
            start = 0

    def _matching(self, key: tuple) -> Iterator[Item]:
        if not self.unique:
            yield from self._range(key, key, True, True)
            return
        number, node, _ = self._descend(key, right=True)
        order = _order(key)
        keys = self._keys(node)
        slot = bisect_left(keys, order)
        if slot < len(keys) and keys[slot] == order:
            yield RecordId(number, slot), decode_record(self.schema, node.rows[slot])

    def _entries(self) -> Iterator[Item]:
        yield from self.find_ordered()

    @property
    def height(self) -> int:
        """Conta os níveis desde a raiz até uma folha."""
        _, _, path = self._descend(None)
        return len(path) + 1
