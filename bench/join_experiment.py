"""Matriz de 45 células do NATURAL JOIN mestre-detalhe."""

import shutil
from dataclasses import dataclass, replace
from functools import partial
from math import ceil
from pathlib import Path

from bench.configuration import BuiltTable, build_table, maintain_table
from bench.costs import block_nested_loop, partition_hash_join, sort_merge_join
from bench.generate import generate
from bench.reference import load
from bench.repetition import repeat_until_stable
from bench.runner import MeasurementResult, MeasurementSpec, measure, write_results
from bench.schema import TABLES
from minidb.buffer import LRU, Area, BufferPool
from minidb.monitor import BlockNestedLoopJoin, PartitionHashJoin, SortMergeJoin
from minidb.storage import (
    BPlusFile,
    Catalog,
    CatalogEntry,
    CatalogIndex,
    HashFile,
    IndexType,
    Organization,
)

BLOCK_SIZE = 4096
FRAMES = {Area.DATA: 16, Area.INDEX: 8, Area.CATALOG: 2, Area.WORK: 16}
WORK_FRAMES = FRAMES[Area.WORK]


@dataclass(frozen=True)
class JoinCase:
    """Par mestre-detalhe e classificação de tamanho usada no experimento."""

    operation: str
    left: str
    right: str
    left_fields: tuple[str, ...]
    right_fields: tuple[str, ...]


CASES = (
    JoinCase("small_small", "curso", "disciplina", ("cod_curso",), ("cod_curso",)),
    JoinCase("small_large", "curso", "aluno", ("cod_curso",), ("cod_curso",)),
    JoinCase("large_large", "aluno", "inscricao", ("dre",), ("dre",)),
)


def run_join_experiment(
    workspace: Path,
    results_path: Path,
    *,
    seed: int = 1,
    scale: float = 0.01,
    min_repetitions: int = 3,
    max_repetitions: int = 10,
    tolerance: float = 0.05,
) -> list[MeasurementResult]:
    """Executa as 45 células do NATURAL JOIN e valida cardinalidades no SQLite."""
    tables = generate(seed, scale)
    reference = load(tables)
    results = []
    try:
        for case in CASES:
            expected_rows = reference.execute(
                f"SELECT COUNT(*) FROM {case.left} JOIN {case.right} "
                f"USING ({', '.join(case.left_fields)})"
            ).fetchone()[0]
            for scenario in "abcde":
                catalog, left, right, left_occupancy, right_occupancy = _prepare_configuration(
                    workspace,
                    tables,
                    case,
                    scenario,
                )
                scenario_results = []
                try:
                    for algorithm in ("block_nested_loop", "sort_merge", "partition_hash"):
                        run_cell = partial(
                            _measure_cell,
                            left,
                            right,
                            left_occupancy,
                            right_occupancy,
                            case,
                            scenario,
                            algorithm,
                            expected_rows,
                            seed,
                            tolerance=tolerance,
                        )
                        cell_results = repeat_until_stable(
                            run_cell,
                            min_repetitions=min_repetitions,
                            max_repetitions=max_repetitions,
                            tolerance=tolerance,
                        )
                        for result in cell_results:
                            if result.result_rows != expected_rows:
                                raise AssertionError(
                                    f"{case.operation}/{scenario}/{algorithm}: "
                                    f"MiniDB={result.result_rows}, SQLite={expected_rows}"
                                )
                        scenario_results.extend(cell_results)
                    left_after = maintain_table(left, tables[case.left])
                    right_after = maintain_table(right, tables[case.right])
                    results.extend(
                        _with_maintenance(result, left_after, right_after)
                        for result in scenario_results
                    )
                finally:
                    left.close()
                    right.close()
                    catalog.close()
    finally:
        reference.close()
    write_results(results_path, results)
    return results


def _measure_cell(
    left: BuiltTable,
    right: BuiltTable,
    left_occupancy: dict[str, int],
    right_occupancy: dict[str, int],
    case: JoinCase,
    scenario: str,
    algorithm: str,
    expected_rows: int,
    seed: int,
    repetition: int,
    tolerance: float,
) -> MeasurementResult:
    operator, estimated = _operator_and_cost(left, right, case, algorithm)
    parameters = (
        ("block_size", BLOCK_SIZE),
        ("work_frames", WORK_FRAMES),
        ("expected_rows", expected_rows),
        ("stability_metric", "transfers"),
        ("stability_tolerance", tolerance),
        ("left_primary_blocks", left_occupancy["primary"]),
        ("right_primary_blocks", right_occupancy["primary"]),
        ("left_secondary_blocks", _secondary_blocks(left_occupancy)),
        ("right_secondary_blocks", _secondary_blocks(right_occupancy)),
        ("left_scan_blocks", _scan_blocks(left.source)),
        ("right_scan_blocks", _scan_blocks(right.source)),
    )
    spec = MeasurementSpec(
        "natural_join",
        case.operation,
        algorithm,
        scenario,
        seed,
        repetition,
        estimated,
        parameters,
    )
    return measure(left.source.pool, operator, spec)


def _prepare_configuration(
    workspace: Path,
    tables: dict[str, list[tuple]],
    case: JoinCase,
    scenario: str,
) -> tuple[Catalog, BuiltTable, BuiltTable, dict[str, int], dict[str, int]]:
    directory = workspace / f"config-{case.operation}-{scenario}"
    if directory.exists():
        shutil.rmtree(directory)
    directory.mkdir(parents=True)
    pool = _pool(directory)
    catalog = Catalog(pool)
    catalog.create()
    left_entry, right_entry = _entries(case, scenario, tables)
    left = build_table(pool, catalog, left_entry, tables[case.left])
    right = build_table(pool, catalog, right_entry, tables[case.right])
    return catalog, left, right, left.occupancy(), right.occupancy()


def _with_maintenance(
    result: MeasurementResult,
    left_after: dict[str, int],
    right_after: dict[str, int],
) -> MeasurementResult:
    updated = dict(result.spec.parameters)
    updated |= {
        "left_primary_blocks_after_maintenance": left_after["primary"],
        "right_primary_blocks_after_maintenance": right_after["primary"],
        "left_secondary_blocks_after_maintenance": _secondary_blocks(left_after),
        "right_secondary_blocks_after_maintenance": _secondary_blocks(right_after),
    }
    return replace(result, spec=replace(result.spec, parameters=tuple(updated.items())))


def _pool(directory: Path) -> BufferPool:
    return BufferPool(directory, BLOCK_SIZE, FRAMES, {area: LRU() for area in Area})


def _entries(
    case: JoinCase, scenario: str, tables: dict[str, list[tuple]]
) -> tuple[CatalogEntry, CatalogEntry]:
    left_schema = TABLES[case.left]
    right_schema = TABLES[case.right]
    if scenario == "a":
        return CatalogEntry(left_schema, Organization.HEAP), CatalogEntry(
            right_schema, Organization.HEAP
        )
    if scenario == "b":
        return _bplus(left_schema, case.left_fields), CatalogEntry(right_schema, Organization.HEAP)
    if scenario == "c":
        return _bplus(left_schema, case.left_fields), _bplus(right_schema, case.right_fields)
    if scenario == "d":
        return _bplus(left_schema, case.left_fields), _heap_bplus_index(
            right_schema, case.right_fields
        )
    if scenario == "e":
        return _heap_hash_index(
            left_schema, case.left_fields, len(tables[case.left])
        ), _heap_bplus_index(right_schema, case.right_fields)
    raise ValueError(f"cenário de junção desconhecido: {scenario}")


def _bplus(schema, fields: tuple[str, ...]) -> CatalogEntry:
    return CatalogEntry(schema, Organization.BPLUS, organization_fields=fields)


def _heap_bplus_index(schema, fields: tuple[str, ...]) -> CatalogEntry:
    index = CatalogIndex(f"{schema.name}_{'_'.join(fields)}.idx", IndexType.BPLUS, fields)
    return CatalogEntry(schema, Organization.HEAP, indexes=(index,))


def _heap_hash_index(schema, fields: tuple[str, ...], row_count: int) -> CatalogEntry:
    buckets = max(3, ceil(row_count / 128))
    index = CatalogIndex(
        f"{schema.name}_{'_'.join(fields)}.idx",
        IndexType.HASH,
        fields,
        unique=True,
        parameters=(("bucket_count", buckets),),
    )
    return CatalogEntry(schema, Organization.HEAP, indexes=(index,))


def _operator_and_cost(
    left: BuiltTable,
    right: BuiltTable,
    case: JoinCase,
    algorithm: str,
):
    left_blocks = _scan_blocks(left.source)
    right_blocks = _scan_blocks(right.source)
    if algorithm == "block_nested_loop":
        if left_blocks <= right_blocks:
            operator = BlockNestedLoopJoin(
                left.source, right.source, case.left_fields, case.right_fields
            )
            estimated = block_nested_loop(left_blocks, right_blocks, WORK_FRAMES)
        else:
            operator = BlockNestedLoopJoin(
                right.source, left.source, case.right_fields, case.left_fields
            )
            estimated = block_nested_loop(right_blocks, left_blocks, WORK_FRAMES)
        return operator, estimated
    if algorithm == "sort_merge":
        left_ordered = _ordered(left.source, case.left_fields)
        right_ordered = _ordered(right.source, case.right_fields)
        operator = SortMergeJoin(
            left.source,
            right.source,
            case.left_fields,
            case.right_fields,
            left_ordered=left_ordered,
            right_ordered=right_ordered,
        )
        estimated = sort_merge_join(
            left_blocks,
            right_blocks,
            WORK_FRAMES,
            left_ordered=left_ordered,
            right_ordered=right_ordered,
        )
        return operator, estimated
    if algorithm == "partition_hash":
        operator = PartitionHashJoin(
            left.source,
            right.source,
            case.left_fields,
            case.right_fields,
            build_left=left_blocks <= right_blocks,
        )
        return operator, partition_hash_join(left_blocks, right_blocks)
    raise ValueError(f"algoritmo de junção desconhecido: {algorithm}")


def _ordered(source, fields: tuple[str, ...]) -> bool:
    return isinstance(source, BPlusFile) and source.fields == fields


def _scan_blocks(source) -> int:
    if hasattr(source, "data_blocks"):
        return source.data_blocks
    if isinstance(source, BPlusFile):
        return source.height + source.leaf_blocks - 1
    if isinstance(source, HashFile):
        return source.blocks - 1
    raise TypeError(f"organização sem custo de scan conhecido: {type(source).__name__}")


def _secondary_blocks(occupancy: dict[str, int]) -> int:
    return sum(blocks for name, blocks in occupancy.items() if name != "primary")
