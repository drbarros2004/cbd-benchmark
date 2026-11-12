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


def make_pool(path, block_size=512):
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


def test_catalog_keeps_latest_table_configuration(tmp_path):
    pool = make_pool(tmp_path)
    catalog = Catalog(pool)
    catalog.create()
    catalog.put(sample_entry())
    updated = CatalogEntry(
        sample_entry().schema,
        Organization.BPLUS,
        organization_fields=("dre",),
        organization_parameters=(("order", 32),),
        indexes=(
            CatalogIndex("aluno_cpf", IndexType.HASH, ("cpf",), unique=True),
        ),
    )
    catalog.put(updated)

    assert catalog.get("aluno") == updated
    assert catalog.tables() == (updated,)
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
