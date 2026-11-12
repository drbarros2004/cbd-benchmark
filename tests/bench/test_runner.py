import csv

from bench.costs import linear_unique_selection, range_scan
from bench.runner import MeasurementSpec, measure, write_results
from minidb.buffer import LRU, Area, BufferPool
from minidb.monitor import EqualitySelection, RangeSelection
from minidb.storage import Field, FieldType, HeapFile, Schema

SCHEMA = Schema(
    "sample",
    (Field("id", FieldType.INT), Field("value", FieldType.INT)),
    key=("id",),
)


def make_heap(tmp_path):
    frames = {area: 3 for area in Area}
    pool = BufferPool(tmp_path, 128, frames, {area: LRU() for area in Area})
    heap = HeapFile(pool, "sample.heap", SCHEMA)
    heap.create()
    for row in [(1, 10), (2, 20), (3, 30), (4, 40)]:
        heap.insert(row)
    return pool, heap


def test_measure_collects_cold_pool_metrics_and_phase(tmp_path):
    pool, heap = make_heap(tmp_path)
    operator = EqualitySelection(heap, ("id",), 1)
    spec = MeasurementSpec(
        "selection_unique",
        "selection",
        "linear_scan",
        "a",
        1,
        1,
        linear_unique_selection(heap.data_blocks, match_block=1),
    )

    result = measure(pool, operator, spec)

    assert result.result_rows == 1
    assert result.counters.reads == 1
    assert result.spec.estimated.reads == 1
    assert result.phases["select"].reads == 1
    heap.close()


def test_write_results_unions_phase_columns(tmp_path):
    pool, heap = make_heap(tmp_path)
    first = measure(
        pool,
        EqualitySelection(heap, ("id",), 1),
        MeasurementSpec("e", "selection", "eq", "a", 1, 1, linear_unique_selection(1, 1)),
    )
    second = measure(
        pool,
        RangeSelection(heap, ("value",), 15, 35),
        MeasurementSpec("e", "selection", "range", "a", 1, 2, range_scan(heap.data_blocks)),
    )
    path = tmp_path / "results" / "selection.csv"

    write_results(path, [first, second])

    with path.open(encoding="utf-8", newline="") as source:
        rows = list(csv.DictReader(source))
    assert len(rows) == 2
    assert rows[0]["estimated_transfers"] == "1"
    assert rows[0]["phase_select_reads"] == "1"
    assert rows[1]["algorithm"] == "range"
    heap.close()
