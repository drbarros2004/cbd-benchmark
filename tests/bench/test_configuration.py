from bench.configuration import build_table, maintain_table
from minidb.buffer import LRU, Area, BufferPool
from minidb.monitor import RangeSelection
from minidb.storage import (
    Catalog,
    CatalogEntry,
    CatalogIndex,
    Field,
    FieldType,
    IndexType,
    Organization,
    Schema,
)

SCHEMA = Schema(
    "sample",
    (
        Field("id", FieldType.INT),
        Field("code", FieldType.INT),
        Field("group", FieldType.INT),
    ),
    key=("id",),
    unique=("code",),
)
ROWS = [(i, 1000 + i, i % 4) for i in range(120)]


def make_pool(tmp_path):
    return BufferPool(
        tmp_path,
        1024,
        {area: 4 for area in Area},
        {area: LRU() for area in Area},
    )


def collect(operator):
    rows = []
    while (row := operator.next()) is not None:
        rows.append(row)
    return rows


def test_build_heap_with_secondary_hash_and_catalog(tmp_path):
    pool = make_pool(tmp_path)
    catalog = Catalog(pool)
    catalog.create()
    entry = CatalogEntry(
        SCHEMA,
        Organization.HEAP,
        indexes=(
            CatalogIndex(
                "sample_code.idx",
                IndexType.HASH,
                ("code",),
                unique=True,
                parameters=(("bucket_count", 7),),
            ),
        ),
    )

    table = build_table(pool, catalog, entry, ROWS)

    assert catalog.get("sample") == entry
    assert table.indexes["sample_code.idx"].find(1017) is not None
    assert table.occupancy()["primary"] > 1
    assert table.occupancy()["sample_code.idx"] > 1
    table.close()
    catalog.close()


def test_build_bplus_uses_logical_secondary_postings(tmp_path):
    pool = make_pool(tmp_path)
    catalog = Catalog(pool)
    catalog.create()
    entry = CatalogEntry(
        SCHEMA,
        Organization.BPLUS,
        organization_fields=("code",),
        indexes=(CatalogIndex("sample_group.idx", IndexType.BPLUS, ("group",)),),
    )
    table = build_table(pool, catalog, entry, list(reversed(ROWS)))

    selection = RangeSelection(
        table.source,
        ("group",),
        1,
        2,
        index=table.indexes["sample_group.idx"],
    )
    selection.open()
    assert sorted(collect(selection)) == sorted(row for row in ROWS if 1 <= row[2] <= 2)
    selection.close()
    assert table.occupancy()["sample_group.idx"] > 2
    table.close()
    catalog.close()


def test_hash_configuration_requires_bucket_count(tmp_path):
    pool = make_pool(tmp_path)
    catalog = Catalog(pool)
    catalog.create()
    entry = CatalogEntry(SCHEMA, Organization.HASH, organization_fields=("id",))

    try:
        build_table(pool, catalog, entry, ROWS)
    except ValueError as error:
        assert str(error) == "parâmetro obrigatório ausente: bucket_count"
    else:
        raise AssertionError("hash sem bucket_count foi aceito")
    catalog.close()


def test_maintenance_preserves_rows_and_records_final_occupancy(tmp_path):
    pool = make_pool(tmp_path)
    catalog = Catalog(pool)
    catalog.create()
    entry = CatalogEntry(
        SCHEMA,
        Organization.HEAP,
        indexes=(
            CatalogIndex(
                "sample_code.idx",
                IndexType.HASH,
                ("code",),
                unique=True,
                parameters=(("bucket_count", 7),),
            ),
            CatalogIndex("sample_group.idx", IndexType.BPLUS, ("group",)),
        ),
    )
    table = build_table(pool, catalog, entry, ROWS)

    after = maintain_table(table, ROWS, fraction=0.1)

    table.source.reset()
    loaded = []
    while item := table.source.scan():
        loaded.append(item[1])
    assert sorted(loaded) == sorted(ROWS)
    assert after == table.occupancy()
    assert table.indexes["sample_code.idx"].find(1017) is not None
    table.close()
    catalog.close()


def test_bplus_maintenance_batches_separator_refresh(tmp_path):
    pool = make_pool(tmp_path)
    catalog = Catalog(pool)
    catalog.create()
    entry = CatalogEntry(SCHEMA, Organization.BPLUS, organization_fields=("code",))
    table = build_table(pool, catalog, entry, ROWS)

    maintain_table(table, ROWS, fraction=0.1)

    table.source.check_invariants()
    table.source.reset()
    loaded = []
    while item := table.source.scan():
        loaded.append(item[1])
    assert sorted(loaded) == sorted(ROWS)
    table.close()
    catalog.close()
