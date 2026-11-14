from bench.schema import TABLES
from minidb.buffer import LRU, Area, BufferPool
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


def make_pool(path, block_size=2048):
    frames = {area: 2 for area in Area}
    return BufferPool(path, block_size, frames, {area: LRU() for area in Area})


def sample_entry(organization=Organization.HEAP):
    schema = Schema(
        "aluno",
        (
            Field("dre", FieldType.INT),
            Field("cpf", FieldType.CHAR, 11),
            Field("nome", FieldType.VARCHAR, 60),
        ),
        key=("dre",),
        unique=("cpf",),
        foreign_keys=(("dre", "curso", "dre_aluno"),),
    )
    fields = () if organization == Organization.HEAP else ("dre",)
    return CatalogEntry(schema, organization, organization_fields=fields)


def entry_with_fields(table, count):
    schema = Schema(
        table,
        tuple(Field(f"field_{i}", FieldType.VARCHAR, 60) for i in range(count)),
        key=("field_0",),
    )
    return CatalogEntry(schema, Organization.HEAP)


def test_catalog_roundtrip_through_catalog_area(tmp_path):
    pool = make_pool(tmp_path)
    catalog = Catalog(pool)
    catalog.create()
    entry = sample_entry()
    catalog.put(entry)
    catalog.close()

    catalog.open()
    pool.clear(Area.CATALOG)
    before = pool.pool_stats(Area.CATALOG)

    assert catalog.get("aluno") == entry
    after = pool.pool_stats(Area.CATALOG)
    assert after.misses - before.misses == 1
    catalog.close()


def test_catalog_replaces_table_configuration(tmp_path):
    pool = make_pool(tmp_path)
    catalog = Catalog(pool)
    catalog.create()
    catalog.put(sample_entry())
    updated = CatalogEntry(
        sample_entry().schema,
        Organization.BPLUS,
        organization_fields=("dre",),
        organization_parameters=(("order", 32),),
        indexes=(CatalogIndex("aluno_cpf", IndexType.HASH, ("cpf",), unique=True),),
        record_count=20_000,
    )
    catalog.put(updated)

    assert catalog.get("aluno") == updated
    assert catalog.get("aluno").record_count == 20_000
    assert catalog.tables() == (updated,)
    catalog.close()


def test_university_catalog_fits_one_block_and_stays_in_pool(tmp_path):
    pool = make_pool(tmp_path, block_size=4096)
    catalog = Catalog(pool)
    catalog.create()
    for record_count in (0, 1_000):
        for schema in TABLES.values():
            catalog.put(CatalogEntry(schema, Organization.HEAP, record_count=record_count))
    pool.force_write()
    pool.clear(Area.CATALOG)

    # a área de catálogo guarda o cabeçalho e um bloco
    before = pool.pool_stats(Area.CATALOG)
    assert len(catalog.tables()) == len(TABLES)
    assert pool.pool_stats(Area.CATALOG).misses - before.misses == 1

    # começo de uma medição: só a área de catálogo continua com suas páginas
    pool.clear(Area.DATA, Area.INDEX, Area.WORK)
    before = pool.pool_stats(Area.CATALOG)
    for table in TABLES:
        assert catalog.get(table).record_count == 1_000
    assert pool.pool_stats(Area.CATALOG).misses == before.misses
    catalog.close()


def test_catalog_rejects_unknown_organization_field(tmp_path):
    pool = make_pool(tmp_path)
    catalog = Catalog(pool)
    catalog.create()
    entry = CatalogEntry(sample_entry().schema, Organization.HASH, ("inexistente",))

    try:
        catalog.put(entry)
    except ValueError as error:
        assert "campo de organização inexistente" in str(error)
    else:
        raise AssertionError("entrada inválida foi aceita")
    catalog.close()


def catalog_blocks(pool, catalog):
    """Blocos de dados do catálogo, contados pelas faltas de uma leitura completa."""
    pool.force_write()
    pool.clear(Area.CATALOG)
    before = pool.pool_stats(Area.CATALOG).misses
    catalog.tables()
    return pool.pool_stats(Area.CATALOG).misses - before


def test_catalog_update_reuses_space_of_earlier_blocks(tmp_path):
    pool = make_pool(tmp_path)
    catalog = Catalog(pool)
    catalog.create()
    for table in ("a", "b", "c", "d"):
        catalog.put(entry_with_fields(table, 20))
    blocks = catalog_blocks(pool, catalog)
    assert blocks >= 2

    for _ in range(5):
        catalog.put(entry_with_fields("a", 20))

    assert catalog_blocks(pool, catalog) == blocks
    catalog.close()
