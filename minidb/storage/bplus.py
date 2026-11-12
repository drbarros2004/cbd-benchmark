"""B+ tree persistente com folhas encadeadas e divisões propagadas."""

import bisect
import struct
from dataclasses import replace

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
from minidb.storage.page import (
    delete_record,
    free_space,
    initialize_page,
    insert_record,
    read_record,
    records,
)
from minidb.storage.record import decode_record, encode_record
from minidb.storage.schema import Field, FieldType, Schema

_TREE = struct.Struct("<III")  # raiz, capacidade da folha, máximo de chaves internas
_NODE = struct.Struct("<BI")  # tipo, próximo da folha ou primeiro filho interno
_KEY_SIZE = struct.Struct("<H")
_CHILD = struct.Struct("<I")
_LEAF = 1
_INTERNAL = 2


def _order_key(key: tuple) -> tuple[tuple[bool, object], ...]:
    """Define ordem total estável para chaves, com NULL antes dos demais valores."""
    return tuple((value is not None, value) for value in key)


class BPlusFile:
    """Organização primária B+ tree sobre um ou mais campos."""

    def __init__(
        self,
        pool: BufferPool,
        name: str,
        schema: Schema,
        fields: tuple[str, ...],
        unique: bool = False,
        area: Area = Area.DATA,
    ) -> None:
        self.pool = pool
        self.name = name
        self.schema = schema
        self.fields = fields
        self.unique = unique
        self.area = area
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
        self._file_id = self.pool.create_file(self.name, self.area)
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
        self._file_id = self.pool.open_file(self.name, self.area)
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

    @property
    def blocks(self) -> int:
        """Número total de blocos da árvore, incluindo cabeçalho e metadados."""
        return self.pool.num_blocks(self._require_open())

    def insert(self, row: tuple) -> RecordId:
        """Insere uma linha e propaga divisões até a raiz quando necessário."""
        encoded = encode_record(self.schema, row)
        key = row_key(self.schema, self.fields, row)
        if self.unique and self.find(key) is not None:
            raise ValueError(f"chave duplicada: {key}")

        leaf, path = self._find_leaf(key, right=True)
        rows, next_leaf = self._read_leaf(leaf)
        keys = [
            _order_key(row_key(self.schema, self.fields, decode_record(self.schema, item)))
            for item in rows
        ]
        position = bisect.bisect_right(keys, _order_key(key))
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

    def delete(self, record_id: RecordId, *, refresh_separators: bool = True) -> None:
        """Remove uma linha e restaura a ocupação mínima da árvore."""
        row = self.read(record_id)
        path = self._path_to_block(record_id.block_no)
        if path is None:
            raise KeyError(record_id)
        rows, next_leaf = self._read_leaf(record_id.block_no)
        index = record_id.slot_no - 1
        if not 0 <= index < len(rows) or decode_record(self.schema, rows[index]) != row:
            raise KeyError(record_id)
        rows.pop(index)
        self._write_leaf(record_id.block_no, rows, next_leaf)

        if record_id.block_no != self._root:
            if len(rows) < self._min_leaf_entries:
                self._refresh_tree_separators(self._root)
                self._rebalance_leaf(record_id.block_no, path)
                self._refresh_tree_separators(self._root)
            elif refresh_separators:
                self._refresh_tree_separators(self._root)
        self.reset()

    def refresh_separators(self) -> None:
        """Atualiza os separadores depois de uma sequência de remoções sem rebalanceamento."""
        self._refresh_tree_separators(self._root)

    def delete_rows(self, rows: list[tuple]) -> dict[tuple, RecordId]:
        """Remove várias linhas em uma passagem e restaura a ocupação ao final."""
        targets = {}
        for row in rows:
            key = row_key(self.schema, self.schema.key, row)
            if key in targets:
                raise ValueError(f"chave primária repetida na remoção em lote: {key}")
            targets[key] = row
        if not targets:
            return {}

        updates = []
        record_ids = {}
        leaf = self._leftmost_leaf()
        while leaf:
            encoded_rows, next_leaf = self._read_leaf(leaf)
            kept = []
            changed = False
            for slot_no, encoded in enumerate(encoded_rows, start=1):
                row = decode_record(self.schema, encoded)
                key = row_key(self.schema, self.schema.key, row)
                target = targets.get(key)
                if target is not None and row == target:
                    record_ids[key] = RecordId(leaf, slot_no)
                    changed = True
                else:
                    kept.append(encoded)
            if changed:
                updates.append((leaf, kept, next_leaf))
            leaf = next_leaf

        missing = targets.keys() - record_ids.keys()
        if missing:
            raise KeyError(next(iter(missing)))

        parent_map = self._build_parent_map()
        for block_no, kept, next_leaf in updates:
            self._write_leaf(block_no, kept, next_leaf)

        pending = [block_no for block_no, _, _ in updates]
        cursor = 0
        while cursor < len(pending):
            block_no = pending[cursor]
            cursor += 1
            if block_no == self._root or block_no not in parent_map:
                continue
            current, _ = self._read_leaf(block_no)
            if len(current) >= self._min_leaf_entries:
                continue
            path = self._path_from_parent_map(block_no, parent_map)
            survivor = self._rebalance_leaf(
                block_no,
                path,
                refresh_separators=False,
                parent_map=parent_map,
            )
            if survivor != self._root and survivor in parent_map:
                survivor_rows, _ = self._read_leaf(survivor)
                if len(survivor_rows) < self._min_leaf_entries:
                    pending.append(survivor)

        self._refresh_tree_separators(self._root)
        self.reset()
        return record_ids

    def delete_key(self, key: object) -> int:
        """Remove todas as linhas de uma chave usando ponteiros atuais das folhas."""
        removed = 0
        while found := self.find(key):
            self.delete(found[0])
            removed += 1
        return removed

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
                elif _order_key(current) > _order_key(values):
                    stop = True
                    break
            if stop or not next_leaf:
                break
            if rows:
                last = row_key(self.schema, self.fields, decode_record(self.schema, rows[-1]))
                if _order_key(last) > _order_key(values):
                    break
            leaf = next_leaf
        return result

    def find_range(
        self, low: object | None = None, high: object | None = None
    ) -> list[tuple[RecordId, tuple]]:
        """Devolve o intervalo inclusivo em ordem de chave."""
        return list(self.iter_range(low, high))

    def iter_range(self, low: object | None = None, high: object | None = None):
        """Percorre um intervalo inclusivo sem materializar o resultado completo."""
        low_key = normalize_key(self._key_fields, low) if low is not None else None
        high_key = normalize_key(self._key_fields, high) if high is not None else None
        if (
            low_key is not None
            and high_key is not None
            and _order_key(low_key) > _order_key(high_key)
        ):
            return
        leaf = (
            self._leftmost_leaf() if low_key is None else self._find_leaf(low_key, right=False)[0]
        )
        while leaf:
            rows, next_leaf = self._read_leaf(leaf)
            for slot_no, encoded in enumerate(rows, start=1):
                row = decode_record(self.schema, encoded)
                key = row_key(self.schema, self.fields, row)
                if low_key is not None and _order_key(key) < _order_key(low_key):
                    continue
                if high_key is not None and _order_key(key) > _order_key(high_key):
                    return
                yield RecordId(leaf, slot_no), row
            leaf = next_leaf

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

    @property
    def leaf_blocks(self) -> int:
        """Número de folhas encadeadas da organização primária."""
        leaf = self._leftmost_leaf()
        count = 0
        while leaf:
            count += 1
            _, leaf = self._read_leaf(leaf)
        return count

    @property
    def _min_leaf_entries(self) -> int:
        return (self._leaf_capacity + 1) // 2

    @property
    def _min_internal_keys(self) -> int:
        return (self._internal_capacity + 2) // 2 - 1

    def check_invariants(self) -> None:
        """Confere ocupação, separadores, nível das folhas e cadeia encadeada."""
        leaves: list[int] = []
        depths: set[int] = set()

        def visit(block_no: int, depth: int, root: bool) -> tuple[tuple | None, tuple | None]:
            kind, first, copied = self._read_node(block_no)
            if kind == _LEAF:
                rows = [encoded for _, encoded in copied]
                keys = [
                    row_key(self.schema, self.fields, decode_record(self.schema, encoded))
                    for encoded in rows
                ]
                if keys != sorted(keys, key=_order_key):
                    raise ValueError("folha B+ fora de ordem")
                if not root and len(rows) < self._min_leaf_entries:
                    raise ValueError("folha B+ abaixo da ocupação mínima")
                if len(rows) > self._leaf_capacity:
                    raise ValueError("folha B+ acima da capacidade")
                leaves.append(block_no)
                depths.add(depth)
                return (keys[0], keys[-1]) if keys else (None, None)

            entries = copied
            keys = [key for key, _ in entries]
            children = [first] + [child for _, child in entries]
            if not root and len(keys) < self._min_internal_keys:
                raise ValueError("nó interno B+ abaixo da ocupação mínima")
            if root and not keys:
                raise ValueError("raiz interna B+ vazia")
            if len(keys) > self._internal_capacity:
                raise ValueError("nó interno B+ acima da capacidade")

            ranges = [visit(child, depth + 1, False) for child in children]
            expected = [minimum for minimum, _ in ranges[1:]]
            if any(minimum is None for minimum in expected) or keys != expected:
                raise ValueError("separador B+ não corresponde ao filho à direita")
            for (_, left_max), (right_min, _) in zip(ranges, ranges[1:], strict=False):
                if (
                    left_max is not None
                    and right_min is not None
                    and _order_key(left_max) > _order_key(right_min)
                ):
                    raise ValueError("subárvores B+ fora de ordem")
            return ranges[0][0], ranges[-1][1]

        visit(self._root, 1, True)
        if len(depths) != 1:
            raise ValueError("folhas B+ em níveis diferentes")
        chained = []
        leaf = leaves[0]
        while leaf:
            chained.append(leaf)
            _, leaf = self._read_leaf(leaf)
        if chained != leaves:
            raise ValueError("cadeia de folhas B+ inconsistente")

    def _find_leaf(self, key: tuple, right: bool) -> tuple[int, list[tuple[int, int]]]:
        block = self._root
        path = []
        while True:
            kind, first, entries = self._read_node(block)
            if kind == _LEAF:
                return block, path
            keys = [_order_key(entry[0]) for entry in entries]
            ordered = _order_key(key)
            child_index = (
                bisect.bisect_right(keys, ordered) if right else bisect.bisect_left(keys, ordered)
            )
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

    def _path_to_block(self, target: int) -> list[tuple[int, int]] | None:
        stack = [(self._root, [])]
        while stack:
            block_no, path = stack.pop()
            if block_no == target:
                return path
            kind, first, entries = self._read_node(block_no)
            if kind == _INTERNAL:
                children = [first] + [child for _, child in entries]
                for index in range(len(children) - 1, -1, -1):
                    stack.append((children[index], path + [(block_no, index)]))
        return None

    def _build_parent_map(self) -> dict[int, tuple[int, int]]:
        parents = {}
        stack = [self._root]
        while stack:
            block_no = stack.pop()
            kind, first, entries = self._read_node(block_no)
            if kind != _INTERNAL:
                continue
            children = [first] + [child for _, child in entries]
            self._set_parent_links(parents, block_no, children)
            stack.extend(children)
        return parents

    def _path_from_parent_map(
        self, target: int, parent_map: dict[int, tuple[int, int]]
    ) -> list[tuple[int, int]]:
        path = []
        block_no = target
        while block_no != self._root:
            parent, index = parent_map[block_no]
            path.append((parent, index))
            block_no = parent
        path.reverse()
        return path

    @staticmethod
    def _set_parent_links(
        parent_map: dict[int, tuple[int, int]] | None,
        parent: int,
        children: list[int],
    ) -> None:
        if parent_map is None:
            return
        for index, child in enumerate(children):
            parent_map[child] = (parent, index)

    def _rebalance_leaf(
        self,
        block_no: int,
        path: list[tuple[int, int]],
        *,
        refresh_separators: bool = True,
        parent_map: dict[int, tuple[int, int]] | None = None,
    ) -> int:
        parent, index = path[-1]
        _, _, parent_entries = self._read_node(parent)
        keys = [key for key, _ in parent_entries]
        first = self._read_node(parent)[1]
        children = [first] + [child for _, child in parent_entries]
        rows, next_leaf = self._read_leaf(block_no)

        if index > 0:
            left = children[index - 1]
            left_rows, left_next = self._read_leaf(left)
            if len(left_rows) > self._min_leaf_entries:
                rows.insert(0, left_rows.pop())
                self._write_leaf(left, left_rows, left_next)
                self._write_leaf(block_no, rows, next_leaf)
                return block_no
        if index + 1 < len(children):
            right = children[index + 1]
            right_rows, right_next = self._read_leaf(right)
            if len(right_rows) > self._min_leaf_entries:
                rows.append(right_rows.pop(0))
                self._write_leaf(block_no, rows, next_leaf)
                self._write_leaf(right, right_rows, right_next)
                return block_no

        if index > 0:
            left = children[index - 1]
            left_rows, _ = self._read_leaf(left)
            self._write_leaf(left, left_rows + rows, next_leaf)
            keys.pop(index - 1)
            children.pop(index)
            self._write_internal(parent, children[0], list(zip(keys, children[1:], strict=True)))
            self.pool.free(BlockId(self._require_open(), block_no))
            if parent_map is not None:
                parent_map.pop(block_no, None)
                self._set_parent_links(parent_map, parent, children)
            survivor = left
        else:
            right = children[index + 1]
            right_rows, right_next = self._read_leaf(right)
            self._write_leaf(block_no, rows + right_rows, right_next)
            keys.pop(index)
            children.pop(index + 1)
            self._write_internal(parent, children[0], list(zip(keys, children[1:], strict=True)))
            self.pool.free(BlockId(self._require_open(), right))
            if parent_map is not None:
                parent_map.pop(right, None)
                self._set_parent_links(parent_map, parent, children)
            survivor = block_no
        self._rebalance_internal(
            parent,
            path[:-1],
            refresh_separators=refresh_separators,
            parent_map=parent_map,
        )
        return survivor

    def _rebalance_internal(
        self,
        block_no: int,
        path: list[tuple[int, int]],
        *,
        refresh_separators: bool = True,
        parent_map: dict[int, tuple[int, int]] | None = None,
    ) -> None:
        if refresh_separators:
            self._refresh_tree_separators(self._root)
        keys, children = self._read_internal(block_no)
        if block_no == self._root:
            if not keys:
                new_root = children[0]
                self._set_root(new_root)
                self.pool.free(BlockId(self._require_open(), block_no))
                if parent_map is not None:
                    parent_map.pop(new_root, None)
            return
        if len(keys) >= self._min_internal_keys:
            return

        parent, index = path[-1]
        parent_keys, parent_children = self._read_internal(parent)
        if index > 0:
            left = parent_children[index - 1]
            left_keys, left_children = self._read_internal(left)
            if len(left_keys) > self._min_internal_keys:
                separator = parent_keys[index - 1]
                borrowed_child = left_children.pop()
                parent_keys[index - 1] = left_keys.pop()
                children.insert(0, borrowed_child)
                keys.insert(0, separator)
                self._write_internal(
                    left, left_children[0], list(zip(left_keys, left_children[1:], strict=True))
                )
                self._write_internal(
                    block_no, children[0], list(zip(keys, children[1:], strict=True))
                )
                self._write_internal(
                    parent,
                    parent_children[0],
                    list(zip(parent_keys, parent_children[1:], strict=True)),
                )
                self._set_parent_links(parent_map, left, left_children)
                self._set_parent_links(parent_map, block_no, children)
                return
        if index + 1 < len(parent_children):
            right = parent_children[index + 1]
            right_keys, right_children = self._read_internal(right)
            if len(right_keys) > self._min_internal_keys:
                separator = parent_keys[index]
                borrowed_child = right_children.pop(0)
                parent_keys[index] = right_keys.pop(0)
                children.append(borrowed_child)
                keys.append(separator)
                self._write_internal(
                    block_no, children[0], list(zip(keys, children[1:], strict=True))
                )
                self._write_internal(
                    right, right_children[0], list(zip(right_keys, right_children[1:], strict=True))
                )
                self._write_internal(
                    parent,
                    parent_children[0],
                    list(zip(parent_keys, parent_children[1:], strict=True)),
                )
                self._set_parent_links(parent_map, block_no, children)
                self._set_parent_links(parent_map, right, right_children)
                return

        if index > 0:
            left = parent_children[index - 1]
            left_keys, left_children = self._read_internal(left)
            merged_keys = left_keys + [parent_keys[index - 1]] + keys
            merged_children = left_children + children
            self._write_internal(
                left, merged_children[0], list(zip(merged_keys, merged_children[1:], strict=True))
            )
            parent_keys.pop(index - 1)
            parent_children.pop(index)
            self._write_internal(
                parent, parent_children[0], list(zip(parent_keys, parent_children[1:], strict=True))
            )
            self.pool.free(BlockId(self._require_open(), block_no))
            if parent_map is not None:
                parent_map.pop(block_no, None)
                self._set_parent_links(parent_map, left, merged_children)
                self._set_parent_links(parent_map, parent, parent_children)
        else:
            right = parent_children[index + 1]
            right_keys, right_children = self._read_internal(right)
            merged_keys = keys + [parent_keys[index]] + right_keys
            merged_children = children + right_children
            self._write_internal(
                block_no,
                merged_children[0],
                list(zip(merged_keys, merged_children[1:], strict=True)),
            )
            parent_keys.pop(index)
            parent_children.pop(index + 1)
            self._write_internal(
                parent, parent_children[0], list(zip(parent_keys, parent_children[1:], strict=True))
            )
            self.pool.free(BlockId(self._require_open(), right))
            if parent_map is not None:
                parent_map.pop(right, None)
                self._set_parent_links(parent_map, block_no, merged_children)
                self._set_parent_links(parent_map, parent, parent_children)
        self._rebalance_internal(
            parent,
            path[:-1],
            refresh_separators=refresh_separators,
            parent_map=parent_map,
        )

    def _read_internal(self, block_no: int) -> tuple[list[tuple], list[int]]:
        kind, first, entries = self._read_node(block_no)
        if kind != _INTERNAL:
            raise ValueError("bloco não é nó interno da B+ tree")
        return [key for key, _ in entries], [first] + [child for _, child in entries]

    def _refresh_tree_separators(self, block_no: int) -> tuple | None:
        kind, first, entries = self._read_node(block_no)
        if kind == _LEAF:
            if not entries:
                return None
            row = decode_record(self.schema, entries[0][1])
            return row_key(self.schema, self.fields, row)
        children = [first] + [child for _, child in entries]
        minimums = [self._refresh_tree_separators(child) for child in children]
        if any(value is None for value in minimums):
            return minimums[0]
        keys = minimums[1:]
        current = [key for key, _ in entries]
        if current != keys:
            self._write_internal(block_no, children[0], list(zip(keys, children[1:], strict=True)))
        return minimums[0]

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


class BPlusIndex:
    """Índice B+ NOT UNIQUE com uma chave por folha e postings encadeados."""

    def __init__(
        self,
        pool: BufferPool,
        name: str,
        schema: Schema,
        fields: tuple[str, ...],
        logical_fields: tuple[str, ...] | None = None,
    ) -> None:
        self.pool = pool
        self.name = name
        self.schema = schema
        self.fields = fields
        self.logical_fields = logical_fields
        self._key_fields = key_fields(schema, fields)
        tree_fields = tuple(
            replace(field, name=f"key_{index}") for index, field in enumerate(self._key_fields)
        )
        self._head_field = Field("post_head", FieldType.INT)
        self._tree_schema = Schema(
            "_bplus_index",
            tree_fields + (self._head_field,),
            key=tuple(field.name for field in tree_fields),
        )
        self._tree = BPlusFile(
            pool,
            f"{name}.tree",
            self._tree_schema,
            tuple(field.name for field in tree_fields),
            unique=True,
            area=Area.INDEX,
        )
        if logical_fields is None:
            self._posting_schema = Schema(
                "_record_id",
                (Field("block_no", FieldType.INT), Field("slot_no", FieldType.INT)),
                key=("block_no", "slot_no"),
            )
            self._logical_positions = None
        else:
            logical = key_fields(schema, logical_fields)
            posting_fields = tuple(
                replace(field, name=f"value_{index}") for index, field in enumerate(logical)
            )
            self._posting_schema = Schema(
                "_logical_pointer",
                posting_fields,
                key=tuple(field.name for field in posting_fields),
            )
            positions = {name: index for index, name in enumerate(schema.names)}
            self._logical_positions = tuple(positions[name] for name in logical_fields)
        self._post_file_id: int | None = None

    def create(self) -> None:
        """Cria a árvore de chaves e o arquivo de listas de ponteiros."""
        if self._post_file_id is not None:
            raise RuntimeError("índice B+ já está aberto")
        self._tree.create()
        self._post_file_id = self.pool.create_file(f"{self.name}.post", Area.INDEX)

    def open(self) -> None:
        """Abre a árvore de chaves e o arquivo de postings."""
        if self._post_file_id is not None:
            raise RuntimeError("índice B+ já está aberto")
        self._tree.open()
        try:
            self._post_file_id = self.pool.open_file(f"{self.name}.post", Area.INDEX)
        except Exception:
            self._tree.close()
            raise

    def close(self) -> None:
        """Fecha os dois arquivos do índice."""
        file_id = self._require_post_file()
        self._tree.close()
        self.pool.close(file_id)
        self._post_file_id = None

    @property
    def blocks(self) -> int:
        """Número total de blocos da árvore e das listas de postings."""
        return self._tree.blocks + self.pool.num_blocks(self._require_post_file())

    @property
    def height(self) -> int:
        """Altura da árvore de chaves do índice."""
        return self._tree.height

    def insert(self, row: tuple, record_id: RecordId) -> None:
        """Adiciona um ponteiro à lista da chave sem repeti-la na folha."""
        key = row_key(self.schema, self.fields, row)
        found = self._tree.find(key)
        if found is None:
            head = self._new_posting_block()
            self._tree.insert(key + (head,))
        else:
            head = found[1][-1]
        value = self._posting_value(row, record_id)
        self._append_posting(head, encode_record(self._posting_schema, value))

    def find(self, key: object):
        """Devolve o primeiro ponteiro da chave, ou None."""
        found = self.find_all(key)
        return found[0] if found else None

    def find_all(self, key: object) -> list:
        """Devolve todos os ponteiros da chave na ordem de inserção."""
        values = normalize_key(self._key_fields, key)
        entry = self._tree.find(values)
        if entry is None:
            return []
        return self._read_postings(entry[1][-1])

    def find_range(
        self, low: object | None = None, high: object | None = None
    ) -> list[tuple[tuple, object]]:
        """Devolve chaves e postings de um intervalo inclusivo em ordem."""
        return list(self.iter_range(low, high))

    def iter_range(self, low: object | None = None, high: object | None = None):
        """Percorre chaves e postings do intervalo sem materializar tudo em memória."""
        for _, entry in self._tree.iter_range(low, high):
            key = entry[:-1]
            for posting in self._iter_postings(entry[-1]):
                yield key, posting

    def delete(self, key: object, posting: object) -> None:
        """Remove um posting e apaga a chave da árvore quando a lista fica vazia."""
        values = normalize_key(self._key_fields, key)
        entry = self._tree.find(values)
        if entry is None:
            raise KeyError((values, posting))
        tree_record_id, tree_row = entry
        head = tree_row[-1]
        encoded_target = encode_record(self._posting_schema, self._normalize_posting(posting))
        if not self._delete_posting(head, encoded_target):
            raise KeyError((values, posting))
        if not self._has_postings(head):
            self._tree.delete(tree_record_id)

    def check_invariants(self) -> None:
        """Confere a árvore e se cada chave aponta para ao menos um posting."""
        self._tree.check_invariants()
        self._tree.reset()
        while item := self._tree.scan():
            if not self._has_postings(item[1][-1]):
                raise ValueError("chave do índice B+ sem posting")

    def _new_posting_block(self) -> int:
        block = self.pool.allocate(self._require_post_file())
        with self.pool.page(block, write=True) as page:
            initialize_page(page)
            insert_record(page, _CHILD.pack(0))
        return block.block_no

    def _append_posting(self, head: int, encoded: bytes) -> None:
        file_id = self._require_post_file()
        block_no = head
        while True:
            block = BlockId(file_id, block_no)
            with self.pool.page(block) as page:
                metadata = read_record(page, 0)
                if metadata is None or len(metadata) != _CHILD.size:
                    raise ValueError("metadado de posting B+ inválido")
                next_block = _CHILD.unpack(metadata)[0]
                insert_possible = free_space(page) >= len(encoded)
            if insert_possible:
                with self.pool.page(block, write=True) as page:
                    insert_record(page, encoded)
                return
            if next_block:
                block_no = next_block
                continue
            new_block = self._new_posting_block()
            with self.pool.page(block, write=True) as page:
                _replace_posting_next(page, new_block)
            block_no = new_block

    def _read_postings(self, head: int) -> list:
        return list(self._iter_postings(head))

    def _iter_postings(self, head: int):
        file_id = self._require_post_file()
        block_no = head
        seen = set()
        while block_no:
            if block_no in seen:
                raise ValueError("ciclo na lista de postings B+")
            seen.add(block_no)
            with self.pool.page(BlockId(file_id, block_no)) as page:
                metadata = read_record(page, 0)
                if metadata is None or len(metadata) != _CHILD.size:
                    raise ValueError("metadado de posting B+ inválido")
                next_block = _CHILD.unpack(metadata)[0]
                copied = records(page)[1:]
            for _, encoded in copied:
                value = decode_record(self._posting_schema, encoded)
                yield self._posting_result(value)
            block_no = next_block

    def _delete_posting(self, head: int, target: bytes) -> bool:
        file_id = self._require_post_file()
        block_no = head
        while block_no:
            block = BlockId(file_id, block_no)
            with self.pool.page(block) as page:
                metadata = read_record(page, 0)
                if metadata is None or len(metadata) != _CHILD.size:
                    raise ValueError("metadado de posting B+ inválido")
                next_block = _CHILD.unpack(metadata)[0]
                copied = records(page)[1:]
            for slot_no, encoded in copied:
                if encoded == target:
                    with self.pool.page(block, write=True) as page:
                        delete_record(page, slot_no)
                    return True
            block_no = next_block
        return False

    def _has_postings(self, head: int) -> bool:
        file_id = self._require_post_file()
        block_no = head
        while block_no:
            with self.pool.page(BlockId(file_id, block_no)) as page:
                metadata = read_record(page, 0)
                if metadata is None or len(metadata) != _CHILD.size:
                    raise ValueError("metadado de posting B+ inválido")
                next_block = _CHILD.unpack(metadata)[0]
                if records(page)[1:]:
                    return True
            block_no = next_block
        return False

    def _posting_value(self, row: tuple, record_id: RecordId) -> tuple:
        if self._logical_positions is None:
            return record_id.block_no, record_id.slot_no
        return tuple(row[index] for index in self._logical_positions)

    def _normalize_posting(self, posting: object) -> tuple:
        if self._logical_positions is None:
            if not isinstance(posting, RecordId):
                raise ValueError("posting físico exige RecordId")
            return posting.block_no, posting.slot_no
        fields = self._posting_schema.fields
        return normalize_key(fields, posting)

    def _posting_result(self, value: tuple):
        if self._logical_positions is None:
            return RecordId(value[0], value[1])
        return value

    def _require_post_file(self) -> int:
        if self._post_file_id is None:
            raise RuntimeError("índice B+ fechado")
        return self._post_file_id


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


def _replace_posting_next(page: memoryview, block_no: int) -> None:
    delete_record(page, 0)
    if insert_record(page, _CHILD.pack(block_no)) != 0:
        raise RuntimeError("slot de metadado do posting mudou")
