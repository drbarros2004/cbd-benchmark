"""Montagem física de tabelas e índices descritos pelo catálogo."""

from dataclasses import dataclass

from minidb.buffer import BufferPool
from minidb.storage import (
    BPlusFile,
    BPlusIndex,
    Catalog,
    CatalogEntry,
    HashFile,
    HashIndex,
    HeapFile,
    IndexType,
    Organization,
)


@dataclass
class BuiltTable:
    """Tabela carregada e seus índices secundários abertos."""

    entry: CatalogEntry
    source: object
    indexes: dict[str, object]

    def occupancy(self) -> dict[str, int]:
        """Blocos alocados pela organização primária e por cada índice."""
        result = {"primary": self.source.blocks}
        result.update({name: index.blocks for name, index in self.indexes.items()})
        return result

    def close(self) -> None:
        """Fecha índices e organização primária."""
        for index in self.indexes.values():
            index.close()
        self.source.close()


def build_table(
    pool: BufferPool,
    catalog: Catalog,
    entry: CatalogEntry,
    rows: list[tuple],
) -> BuiltTable:
    """Cria, cataloga e carrega uma configuração física fora da medição."""
    source = _primary(pool, entry)
    indexes = {index.name: _secondary(pool, entry, index) for index in entry.indexes}
    source.create()
    for index in indexes.values():
        index.create()
    for row in rows:
        record_id = source.insert(row)
        for index in indexes.values():
            index.insert(row, record_id)
    catalog.put(entry)
    pool.force_write()
    return BuiltTable(entry, source, indexes)


def _primary(pool: BufferPool, entry: CatalogEntry):
    schema = entry.schema
    name = schema.name
    unique = _fields_unique(schema, entry.organization_fields)
    if entry.organization == Organization.HEAP:
        return HeapFile(pool, f"{name}.heap", schema)
    if entry.organization == Organization.BPLUS:
        return BPlusFile(pool, f"{name}.bpt", schema, entry.organization_fields, unique=unique)
    if entry.organization == Organization.HASH:
        buckets = _parameter(entry.organization_parameters, "bucket_count")
        return HashFile(
            pool,
            f"{name}.hash",
            schema,
            entry.organization_fields,
            int(buckets),
            unique=unique,
        )
    raise ValueError(f"organização primária desconhecida: {entry.organization}")


def _secondary(pool: BufferPool, entry: CatalogEntry, index):
    if index.kind == IndexType.HASH:
        buckets = _parameter(index.parameters, "bucket_count")
        return HashIndex(
            pool,
            index.name,
            entry.schema,
            index.fields,
            int(buckets),
            unique=index.unique,
        )
    if index.kind == IndexType.BPLUS:
        logical_fields = (
            entry.organization_fields if entry.organization == Organization.BPLUS else None
        )
        return BPlusIndex(
            pool, index.name, entry.schema, index.fields, logical_fields=logical_fields
        )
    raise ValueError(f"tipo de índice desconhecido: {index.kind}")


def _fields_unique(schema, fields: tuple[str, ...]) -> bool:
    return fields == schema.key or (len(fields) == 1 and fields[0] in schema.unique)


def _parameter(parameters, name: str):
    try:
        return dict(parameters)[name]
    except KeyError:
        raise ValueError(f"parâmetro obrigatório ausente: {name}") from None
