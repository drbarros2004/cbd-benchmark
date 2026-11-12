"""Montagem física de tabelas e índices descritos pelo catálogo."""

from dataclasses import dataclass
from math import ceil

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
from minidb.storage.keys import row_key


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


def maintain_table(table: BuiltTable, rows: list[tuple], fraction: float = 0.05) -> dict[str, int]:
    """Remove e reinsere uma fração determinística da carga e devolve a ocupação final."""
    if not 0 < fraction <= 1:
        raise ValueError("fraction deve estar em (0, 1]")
    if not rows:
        return table.occupancy()
    count = max(1, ceil(len(rows) * fraction))
    selected = rows[:count]
    stable_ids = None if isinstance(table.source, BPlusFile) else _record_ids(table)

    for row in selected:
        record_id = (
            _bplus_record_id(table, row)
            if stable_ids is None
            else stable_ids[row_key(table.entry.schema, table.entry.schema.key, row)]
        )
        for descriptor in table.entry.indexes:
            index = table.indexes[descriptor.name]
            key = row_key(table.entry.schema, descriptor.fields, row)
            posting = _index_posting(table, index, row, record_id)
            index.delete(key, posting)
        if isinstance(table.source, BPlusFile):
            table.source.delete(record_id, refresh_separators=False)
        else:
            table.source.delete(record_id)

    if isinstance(table.source, BPlusFile):
        table.source.refresh_separators()

    for row in selected:
        record_id = table.source.insert(row)
        for index in table.indexes.values():
            index.insert(row, record_id)
    table.source.pool.force_write()
    return table.occupancy()


def _record_ids(table: BuiltTable) -> dict[tuple, object]:
    result = {}
    table.source.reset()
    while item := table.source.scan():
        record_id, row = item
        result[row_key(table.entry.schema, table.entry.schema.key, row)] = record_id
    return result


def _bplus_record_id(table: BuiltTable, row: tuple):
    key = row_key(table.entry.schema, table.entry.organization_fields, row)
    for record_id, candidate in table.source.find_all(key):
        if candidate == row:
            return record_id
    raise KeyError(row_key(table.entry.schema, table.entry.schema.key, row))


def _index_posting(table: BuiltTable, index, row: tuple, record_id):
    if isinstance(index, BPlusIndex) and index.logical_fields is not None:
        return row_key(table.entry.schema, index.logical_fields, row)
    return record_id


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
