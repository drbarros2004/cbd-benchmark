"""Testes do orquestrador de medição, configuração-base, ocupação e CSV."""

import csv
from dataclasses import replace

import pytest

from bench.costs import heap_scan
from bench.runner import (
    BASE_FRAMES,
    BLOCK_SIZE,
    MeasurementSpec,
    make_base_pool,
    measure,
    measure_occupancy,
    write_occupancy,
    write_results,
)
from minidb.buffer import LRU, MRU, Area
from minidb.storage import (
    Catalog,
    CatalogEntry,
    Field,
    FieldType,
    HeapFile,
    Organization,
    Schema,
)

SCHEMA = Schema(
    "sample",
    (Field("id", FieldType.INT), Field("name", FieldType.VARCHAR, 40)),
    key=("id",),
)


class HeapScanOperator:
    """Dublê de operador para exercitar measure() sobre HeapFile antes do Monitor."""

    def __init__(self, heap: HeapFile) -> None:
        self.heap = heap

    def open(self) -> None:
        self.heap.reset()

    def next(self) -> tuple | None:
        item = self.heap.scan()
        return None if item is None else item[1]

    def close(self) -> None:
        self.heap.reset()


def test_base_config_and_policies(tmp_path):
    pool = make_base_pool(tmp_path)
    assert pool.block_size == BLOCK_SIZE
    assert pool.blocks_per_page == 1
    assert {area: pool.frames(area) for area in Area} == BASE_FRAMES
    assert all(isinstance(pool.policies[area], LRU) for area in Area)
    pool.close()

    mru_pool = make_base_pool(tmp_path, blocks_per_page=2, data_policy=MRU)
    assert mru_pool.blocks_per_page == 2
    assert isinstance(mru_pool.policies[Area.DATA], MRU)
    assert all(isinstance(mru_pool.policies[area], LRU) for area in Area if area != Area.DATA)
    mru_pool.close()


def test_measure_heap_scan_retains_catalog_and_separates_phases(tmp_path):
    pool = make_base_pool(tmp_path, block_size=256)
    catalog = Catalog(pool)
    catalog.create()
    rows = [(i, f"item-{i:02d}-" + "x" * 24) for i in range(18)]
    catalog.put(CatalogEntry(SCHEMA, Organization.HEAP, record_count=len(rows)))
    # Carrega a página do catálogo na área CATALOG antes da medição
    assert catalog.get("sample").record_count == len(rows)

    heap = HeapFile(pool, "sample.heap", SCHEMA)
    heap.create()
    for row in rows:
        heap.insert(row)
    assert heap.data_blocks > 1

    before_catalog = pool.pool_stats(Area.CATALOG)
    spec = MeasurementSpec(
        experiment="heap_scan_baseline",
        operation="scan",
        algorithm="heap_scan",
        scenario="a",
        seed=1,
        repetition=1,
        estimated=heap_scan(heap.data_blocks),
    )

    result = measure(pool, HeapScanOperator(heap), spec)

    after_catalog = pool.pool_stats(Area.CATALOG)
    assert result.result_rows == len(rows)
    assert result.counters.reads == heap.data_blocks
    assert result.counters.misses == heap.data_blocks
    assert result.counters.reads == result.spec.estimated.reads
    assert result.phases["open"].reads == 0
    assert result.phases["next"].reads == heap.data_blocks
    assert result.areas[Area.DATA].misses == heap.data_blocks
    assert result.areas[Area.CATALOG].misses == 0
    assert after_catalog.misses == before_catalog.misses

    # O catálogo permanece retido após a limpeza de DATA/INDEX/WORK
    assert catalog.get("sample").record_count == len(rows)
    assert pool.pool_stats(Area.CATALOG).misses == before_catalog.misses

    csv_path = tmp_path / "results" / "scan.csv"
    write_results(csv_path, [result])
    raw = csv_path.read_bytes()
    assert b"\r\n" not in raw

    with csv_path.open(encoding="utf-8", newline="") as source:
        parsed = list(csv.DictReader(source))
    assert len(parsed) == 1
    assert parsed[0]["reads"] == str(heap.data_blocks)
    assert parsed[0]["estimated_transfers"] == str(heap.data_blocks)
    assert parsed[0]["area_data_misses"] == str(heap.data_blocks)
    assert parsed[0]["area_catalog_misses"] == "0"
    assert parsed[0]["phase_open_reads"] == "0"
    assert parsed[0]["phase_next_reads"] == str(heap.data_blocks)
    assert parsed[0]["block_size"] == "256"
    assert parsed[0]["blocks_per_page"] == "1"
    assert parsed[0]["frames_data"] == "16"
    assert parsed[0]["policy_data"] == "LRU"

    with pytest.raises(ValueError, match="parâmetro colide"):
        replace(result, spec=replace(spec, parameters=(("reads", 1),))).row()
    with pytest.raises(ValueError, match="parâmetro colide"):
        replace(result, spec=replace(spec, parameters=(("frames_data", 8),))).row()

    pool.close()


def test_measure_and_write_occupancy(tmp_path):
    pool = make_base_pool(tmp_path, block_size=256)
    file_id = pool.create_file("occ.dat", Area.DATA)
    b1 = pool.allocate(file_id)
    pool.allocate(file_id)
    pool.allocate(file_id)
    pool.free(b1)

    record = measure_occupancy(pool, "aluno", "heap", "after_maintenance", file_id)
    assert record.total_blocks == 4
    assert record.data_blocks == 3
    assert record.free_blocks == 1
    assert record.used_blocks == 2

    occ_path = tmp_path / "results" / "occupancy.csv"
    write_occupancy(occ_path, [record])
    assert b"\r\n" not in occ_path.read_bytes()

    with occ_path.open(encoding="utf-8", newline="") as source:
        rows = list(csv.DictReader(source))
    assert rows == [
        {
            "structure": "aluno",
            "kind": "heap",
            "stage": "after_maintenance",
            "total_blocks": "4",
            "data_blocks": "3",
            "free_blocks": "1",
            "used_blocks": "2",
        }
    ]
    pool.close()


def test_measure_closes_operator_even_when_open_fails(tmp_path):
    class FailingOpenOperator:
        def __init__(self) -> None:
            self.closed = False

        def open(self) -> None:
            raise RuntimeError("falha no open")

        def next(self) -> tuple | None:
            return None

        def close(self) -> None:
            self.closed = True

    pool = make_base_pool(tmp_path, block_size=256)
    operator = FailingOpenOperator()
    spec = MeasurementSpec("exp", "op", "alg", "a", 1, 1, heap_scan(1))

    with pytest.raises(RuntimeError, match="falha no open"):
        measure(pool, operator, spec)

    assert operator.closed is True
    pool.close()
