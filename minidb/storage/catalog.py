"""Catálogo persistente lido e gravado pelo buffer pool."""

import json
from dataclasses import dataclass
from enum import StrEnum

from minidb.buffer import Area, BufferPool
from minidb.files import BlockId
from minidb.storage.page import (
    delete_record,
    free_space,
    initialize_page,
    insert_record,
    max_record_size,
    records,
)
from minidb.storage.schema import Field, FieldType, Schema

type CatalogValue = str | int | float | bool


class Organization(StrEnum):
    """Organizações primárias aceitas pelo gerente de armazenamento."""

    HEAP = "heap"
    BPLUS = "bplus"
    HASH = "hash"


class IndexType(StrEnum):
    """Estruturas usadas pelos índices secundários."""

    BPLUS = "bplus"
    HASH = "hash"


@dataclass(frozen=True)
class CatalogIndex:
    """Descrição persistida de um índice secundário."""

    name: str
    kind: IndexType
    fields: tuple[str, ...]
    unique: bool = False
    parameters: tuple[tuple[str, CatalogValue], ...] = ()


@dataclass(frozen=True)
class CatalogEntry:
    """Esquema e configuração física persistidos para uma tabela."""

    schema: Schema
    organization: Organization
    organization_fields: tuple[str, ...] = ()
    organization_parameters: tuple[tuple[str, CatalogValue], ...] = ()
    indexes: tuple[CatalogIndex, ...] = ()
    record_count: int = 0


class Catalog:
    """Mini catálogo em slotted pages da área de catálogo."""

    def __init__(self, pool: BufferPool, name: str = "catalog.db") -> None:
        self.pool = pool
        self.name = name
        self._file_id: int | None = None

    def create(self) -> None:
        """Cria um catálogo vazio."""
        self._require_closed()
        self._file_id = self.pool.create_file(self.name, Area.CATALOG)

    def open(self) -> None:
        """Abre um catálogo existente."""
        self._require_closed()
        self._file_id = self.pool.open_file(self.name, Area.CATALOG)

    def close(self) -> None:
        """Fecha o catálogo e remove suas páginas do pool."""
        file_id = self._require_open()
        self.pool.close(file_id)
        self._file_id = None

    def put(self, entry: CatalogEntry) -> None:
        """Grava a configuração de uma tabela, substituindo a anterior."""
        file_id = self._require_open()
        _validate_entry(entry)
        encoded = _encode_entry(entry)
        if len(encoded) > max_record_size(self.pool.block_size):
            raise ValueError("entrada do catálogo não cabe em um bloco")

        old = self._find(entry.schema.name)
        if old is not None:
            block_no, slot_no, _ = old
            with self.pool.page(BlockId(file_id, block_no), write=True) as page:
                delete_record(page, slot_no)

        # primeiro bloco com espaço, para reaproveitar o que a remoção liberou (o 0 é o cabeçalho)
        for block_no in range(1, self.pool.num_blocks(file_id)):
            block = BlockId(file_id, block_no)
            with self.pool.page(block) as page:  # sem write=True: um bloco cheio não fica dirty
                available = free_space(page)
            if available >= len(encoded):
                with self.pool.page(block, write=True) as page:
                    insert_record(page, encoded)
                return

        block = self.pool.allocate(file_id)
        with self.pool.page(block, write=True) as page:
            initialize_page(page)
            insert_record(page, encoded)

    def get(self, table: str) -> CatalogEntry:
        """Lê a entrada de uma tabela."""
        found = self._find(table)
        if found is None:
            raise KeyError(table)
        _, _, entry = found
        return entry

    def tables(self) -> tuple[CatalogEntry, ...]:
        """Lista as entradas na ordem dos blocos e slots."""
        return tuple(entry for _, _, entry in self._entries())

    def _find(self, table: str) -> tuple[int, int, CatalogEntry] | None:
        for block_no, slot_no, entry in self._entries():
            if entry.schema.name == table:
                return block_no, slot_no, entry
        return None

    def _entries(self):
        file_id = self._require_open()
        for block_no in range(1, self.pool.num_blocks(file_id)):
            with self.pool.page(BlockId(file_id, block_no)) as page:
                copied = records(page)
            for slot_no, encoded in copied:
                yield block_no, slot_no, _decode_entry(encoded)

    def _require_open(self) -> int:
        if self._file_id is None:
            raise RuntimeError("catálogo fechado")
        return self._file_id

    def _require_closed(self) -> None:
        if self._file_id is not None:
            raise RuntimeError("catálogo já está aberto")


def _validate_entry(entry: CatalogEntry) -> None:
    if type(entry.record_count) is not int or entry.record_count < 0:
        raise ValueError("número de registros inválido")
    names = set(entry.schema.names)
    if entry.organization == Organization.HEAP and entry.organization_fields:
        raise ValueError("heap não usa campo de organização")
    if entry.organization != Organization.HEAP and not entry.organization_fields:
        raise ValueError("organização B+ ou hash exige campo de organização")
    for field in entry.organization_fields:
        if field not in names:
            raise ValueError(f"campo de organização inexistente: {field}")

    index_names = set()
    for index in entry.indexes:
        if index.name in index_names:
            raise ValueError(f"índice duplicado: {index.name}")
        index_names.add(index.name)
        if not index.fields:
            raise ValueError(f"índice {index.name!r} sem campo")
        for field in index.fields:
            if field not in names:
                raise ValueError(f"campo de índice inexistente: {field}")


def _encode_entry(entry: CatalogEntry) -> bytes:
    payload = {
        "schema": {
            "name": entry.schema.name,
            # lista na ordem de Field: repetir os nomes das chaves em cada campo dobra a entrada
            "fields": [
                [field.name, field.type.value, field.size, field.nullable, field.max_items]
                for field in entry.schema.fields
            ],
            "key": entry.schema.key,
            "unique": entry.schema.unique,
            "foreign_keys": entry.schema.foreign_keys,
        },
        "organization": entry.organization.value,
        "organization_fields": entry.organization_fields,
        "organization_parameters": dict(entry.organization_parameters),
        "record_count": entry.record_count,
        "indexes": [
            {
                "name": index.name,
                "kind": index.kind.value,
                "fields": index.fields,
                "unique": index.unique,
                "parameters": dict(index.parameters),
            }
            for index in entry.indexes
        ],
    }
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode()


def _decode_entry(encoded: bytes) -> CatalogEntry:
    payload = json.loads(encoded)
    schema_data = payload["schema"]
    schema = Schema(
        schema_data["name"],
        tuple(
            Field(name, FieldType(kind), size, nullable, max_items)
            for name, kind, size, nullable, max_items in schema_data["fields"]
        ),
        key=tuple(schema_data["key"]),
        unique=tuple(schema_data["unique"]),
        foreign_keys=tuple(tuple(key) for key in schema_data["foreign_keys"]),
    )
    entry = CatalogEntry(
        schema,
        Organization(payload["organization"]),
        organization_fields=tuple(payload["organization_fields"]),
        organization_parameters=tuple(sorted(payload["organization_parameters"].items())),
        indexes=tuple(
            CatalogIndex(
                index["name"],
                IndexType(index["kind"]),
                tuple(index["fields"]),
                index["unique"],
                tuple(sorted(index["parameters"].items())),
            )
            for index in payload["indexes"]
        ),
        record_count=payload["record_count"],
    )
    _validate_entry(entry)
    return entry
