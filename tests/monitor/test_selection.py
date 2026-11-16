import sqlite3
from collections import Counter

from minidb.buffer import LRU, Area, BufferPool
from minidb.monitor import EqualitySelection, RangeSelection
from minidb.storage import Field, FieldType, HeapFile, RecordId, Schema

SCHEMA = Schema(
    "sample",
    (
        Field("id", FieldType.INT),
        Field("code", FieldType.INT),
        Field("grp", FieldType.INT),
        Field("name", FieldType.VARCHAR, 20),
    ),
    key=("id",),
    unique=("code",),
)

ROWS = [(i, 1000 + i, i % 5, f"row-{i:02d}") for i in range(30)]


class _OrderedPrimaryStub:
    """Dublê de B+ primária respaldado por HeapFile real no BufferPool."""

    def __init__(self, pool: BufferPool, name: str, schema: Schema, fields: tuple[str, ...]):
        self.pool = pool
        self.schema = schema
        self.fields = fields
        self._positions = tuple(schema.names.index(f) for f in fields)
        self._heap = HeapFile(pool, name, schema)

    def create(self) -> None:
        self._heap.create()

    def close(self) -> None:
        self._heap.close()

    def insert(self, row: tuple) -> RecordId:
        return self._heap.insert(row)

    def find(self, key: object) -> tuple[RecordId, tuple] | None:
        target = key if isinstance(key, tuple) else (key,)
        self._heap.reset()
        while item := self._heap.scan():
            record_id, row = item
            if tuple(row[i] for i in self._positions) == target:
                return record_id, row
        return None

    def iter_range(self, low: object | None = None, high: object | None = None):
        low_key = (low,) if low is not None and not isinstance(low, tuple) else low
        high_key = (high,) if high is not None and not isinstance(high, tuple) else high
        self._heap.reset()
        items = []
        while item := self._heap.scan():
            items.append(item)
        items.sort(key=lambda pair: tuple(pair[1][i] for i in self._positions))
        for record_id, row in items:
            key = tuple(row[i] for i in self._positions)
            if low_key is not None and key < low_key:
                continue
            if high_key is not None and key > high_key:
                return
            yield record_id, row


class _HashPrimaryStub:
    """Dublê de Hash primário respaldado por HeapFile real no BufferPool."""

    def __init__(self, pool: BufferPool, name: str, schema: Schema, fields: tuple[str, ...]):
        self.pool = pool
        self.schema = schema
        self.fields = fields
        self._positions = tuple(schema.names.index(f) for f in fields)
        self._heap = HeapFile(pool, name, schema)

    def create(self) -> None:
        self._heap.create()

    def close(self) -> None:
        self._heap.close()

    def insert(self, row: tuple) -> RecordId:
        return self._heap.insert(row)

    def reset(self) -> None:
        self._heap.reset()

    def scan(self):
        return self._heap.scan()

    def find(self, key: object) -> tuple[RecordId, tuple] | None:
        target = key if isinstance(key, tuple) else (key,)
        self._heap.reset()
        while item := self._heap.scan():
            record_id, row = item
            if tuple(row[i] for i in self._positions) == target:
                return record_id, row
        return None


class _SecondaryHashStub:
    """Dublê de índice secundário hash (guarda RecordId ou chave lógica)."""

    def __init__(self, pool: BufferPool, fields: tuple[str, ...], mapping: dict[tuple, object]):
        self.pool = pool
        self.fields = fields
        self._mapping = mapping

    def find(self, key: object):
        target = key if isinstance(key, tuple) else (key,)
        return self._mapping.get(target)


class _SecondaryBPlusStub:
    """Dublê de índice secundário B+ com iter_range sobre (key, posting)."""

    def __init__(
        self, pool: BufferPool, fields: tuple[str, ...], entries: list[tuple[tuple, object]]
    ):
        self.pool = pool
        self.fields = fields
        self._entries = sorted(entries, key=lambda pair: pair[0])

    def iter_range(self, low: object | None = None, high: object | None = None):
        low_key = (low,) if low is not None and not isinstance(low, tuple) else low
        high_key = (high,) if high is not None and not isinstance(high, tuple) else high
        for key, posting in self._entries:
            if low_key is not None and key < low_key:
                continue
            if high_key is not None and key > high_key:
                return
            yield key, posting


def make_pool(tmp_path):
    return BufferPool(
        tmp_path,
        128,
        {area: 4 for area in Area},
        {area: LRU() for area in Area},
    )


def load_heap(pool: BufferPool) -> HeapFile:
    heap = HeapFile(pool, "sample.heap", SCHEMA)
    heap.create()
    for row in reversed(ROWS):
        heap.insert(row)
    pool.force_write()
    pool.clear(Area.DATA)
    return heap


def sqlite_select(where: str, params: tuple):
    conn = sqlite3.connect(":memory:")
    conn.execute(
        "CREATE TABLE sample(id INTEGER PRIMARY KEY, code INTEGER UNIQUE, grp INTEGER, name TEXT)"
    )
    conn.executemany("INSERT INTO sample VALUES (?, ?, ?, ?)", ROWS)
    result = conn.execute(
        f"SELECT id, code, grp, name FROM sample WHERE {where}", params
    ).fetchall()
    conn.close()
    return result


def collect(operator):
    result = []
    while row := operator.next():
        result.append(row)
    return result


def test_equality_scan_and_secondary_hash_match_sqlite(tmp_path):
    pool = make_pool(tmp_path)
    heap = load_heap(pool)

    scan_sel = EqualitySelection(heap, ("code",), 1015)
    scan_sel.open()
    assert collect(scan_sel) == sqlite_select("code = ?", (1015,))
    assert scan_sel.phases["select"].reads > 0
    scan_sel.close()

    heap.reset()
    mapping = {}
    while item := heap.scan():
        record_id, row = item
        mapping[(row[1],)] = record_id
    pool.clear(Area.DATA)

    index = _SecondaryHashStub(pool, ("code",), mapping)
    idx_sel = EqualitySelection(heap, ("code",), 1015, index=index)
    idx_sel.open()
    assert collect(idx_sel) == sqlite_select("code = ?", (1015,))
    assert idx_sel.phases["select"].reads == 1
    idx_sel.close()
    heap.close()


def test_equality_unique_scan_stops_after_first_match(tmp_path):
    pool = make_pool(tmp_path)
    heap = load_heap(pool)
    selection = EqualitySelection(heap, ("code",), 1029)

    selection.open()
    assert collect(selection) == sqlite_select("code = ?", (1029,))
    assert selection.phases["select"].reads == 1
    selection.close()
    heap.close()


def test_equality_primary_organization_matches_sqlite(tmp_path):
    pool = make_pool(tmp_path)
    primary = _OrderedPrimaryStub(pool, "sample.bpt", SCHEMA, ("code",))
    primary.create()
    for row in ROWS:
        primary.insert(row)
    pool.force_write()
    pool.clear(Area.DATA)

    selection = EqualitySelection(primary, ("code",), 1022)
    selection.open()
    assert collect(selection) == sqlite_select("code = ?", (1022,))
    selection.close()
    primary.close()


def test_range_scan_and_primary_bplus_match_sqlite(tmp_path):
    pool = make_pool(tmp_path)
    heap = load_heap(pool)

    scan_sel = RangeSelection(
        heap, ("grp",), low=1, high=3, low_inclusive=True, high_inclusive=False
    )
    scan_sel.open()
    assert Counter(collect(scan_sel)) == Counter(sqlite_select("grp >= ? AND grp < ?", (1, 3)))
    scan_sel.close()
    heap.close()

    primary = _OrderedPrimaryStub(pool, "sample_grp.bpt", SCHEMA, ("grp",))
    primary.create()
    for row in ROWS:
        primary.insert(row)
    pool.force_write()
    pool.clear(Area.DATA)

    bpt_sel = RangeSelection(
        primary, ("grp",), low=1, high=3, low_inclusive=True, high_inclusive=False
    )
    bpt_sel.open()
    assert Counter(collect(bpt_sel)) == Counter(sqlite_select("grp >= ? AND grp < ?", (1, 3)))
    bpt_sel.close()
    primary.close()


def test_range_primary_hash_falls_back_to_scan(tmp_path):
    pool = make_pool(tmp_path)
    primary = _HashPrimaryStub(pool, "sample.hash", SCHEMA, ("code",))
    primary.create()
    for row in ROWS:
        primary.insert(row)
    pool.force_write()
    pool.clear(Area.DATA)

    selection = RangeSelection(primary, ("code",), 1012, 1018)
    selection.open()
    assert Counter(collect(selection)) == Counter(
        sqlite_select("code BETWEEN ? AND ?", (1012, 1018))
    )
    assert selection.phases["select"].reads > 0
    selection.close()
    primary.close()


def test_range_secondary_bplus_resolves_physical_and_logical_postings(tmp_path):
    pool = make_pool(tmp_path)
    heap = load_heap(pool)
    heap.reset()
    physical_entries = []
    while item := heap.scan():
        record_id, row = item
        physical_entries.append(((row[2],), record_id))
    pool.clear(Area.DATA)

    sec_phys = _SecondaryBPlusStub(pool, ("grp",), physical_entries)
    sel_phys = RangeSelection(heap, ("grp",), low=2, high=3, index=sec_phys)
    sel_phys.open()
    assert Counter(collect(sel_phys)) == Counter(sqlite_select("grp BETWEEN ? AND ?", (2, 3)))
    sel_phys.close()
    heap.close()

    primary = _OrderedPrimaryStub(pool, "primary_id.bpt", SCHEMA, ("id",))
    primary.create()
    logical_entries = []
    for row in ROWS:
        primary.insert(row)
        logical_entries.append(((row[2],), row[0]))
    pool.force_write()
    pool.clear(Area.DATA)

    sec_log = _SecondaryBPlusStub(pool, ("grp",), logical_entries)
    sel_log = RangeSelection(primary, ("grp",), low=2, high=3, index=sec_log)
    sel_log.open()
    assert Counter(collect(sel_log)) == Counter(sqlite_select("grp BETWEEN ? AND ?", (2, 3)))
    sel_log.close()

    grouped: dict[tuple, list[int]] = {}
    for key, posting in logical_entries:
        grouped.setdefault(key, []).append(posting)
    sec_grouped = _SecondaryBPlusStub(pool, ("grp",), list(grouped.items()))
    sel_grouped = RangeSelection(primary, ("grp",), low=2, high=3, index=sec_grouped)
    sel_grouped.open()
    assert Counter(collect(sel_grouped)) == Counter(sqlite_select("grp BETWEEN ? AND ?", (2, 3)))
    sel_grouped.close()
    primary.close()


def test_range_scan_ignores_null_values(tmp_path):
    schema = Schema(
        "nullable_sample",
        (Field("id", FieldType.INT), Field("score", FieldType.REAL, nullable=True)),
        key=("id",),
    )
    pool = make_pool(tmp_path)
    heap = HeapFile(pool, "nullable_sample.heap", schema)
    heap.create()
    for row in [(1, None), (2, 4.5), (3, 7.0)]:
        heap.insert(row)
    pool.force_write()
    pool.clear(Area.DATA)

    selection = RangeSelection(heap, ("score",), high=5.0, high_inclusive=False)
    selection.open()
    assert collect(selection) == [(2, 4.5)]
    selection.close()
    heap.close()
