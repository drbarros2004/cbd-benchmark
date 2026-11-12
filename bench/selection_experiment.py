"""Matriz de 15 células das seleções da bancada."""

import shutil
from dataclasses import dataclass, replace
from functools import partial
from math import ceil
from pathlib import Path

from bench.configuration import BuiltTable, build_table, maintain_table
from bench.costs import (
    bplus_primary_range,
    bplus_primary_unique,
    linear_unique_selection,
    range_scan,
    secondary_bplus_range,
    secondary_hash_unique,
)
from bench.generate import generate
from bench.reference import load
from bench.repetition import repeat_until_stable
from bench.runner import MeasurementResult, MeasurementSpec, measure, write_results
from bench.schema import TABLES
from minidb.buffer import LRU, Area, BufferPool
from minidb.monitor import EqualitySelection, RangeSelection
from minidb.storage import Catalog, CatalogEntry, CatalogIndex, IndexType, Organization

BLOCK_SIZE = 4096
FRAMES = {Area.DATA: 16, Area.INDEX: 8, Area.CATALOG: 2, Area.WORK: 16}
WORK_FRAMES = FRAMES[Area.WORK]


@dataclass(frozen=True)
class SelectionCase:
    """Predicado de uma linha lógica da matriz de seleções."""

    operation: str
    fields: tuple[str, ...]
    sql_where: str
    kind: str
    value: object | None = None
    low: object | None = None
    high: object | None = None
    low_inclusive: bool = True
    high_inclusive: bool = True


def run_selection_experiment(
    workspace: Path,
    results_path: Path,
    *,
    seed: int = 1,
    scale: float = 0.01,
    min_repetitions: int = 3,
    max_repetitions: int = 10,
    tolerance: float = 0.05,
) -> list[MeasurementResult]:
    """Executa as 15 células, valida cardinalidades no SQLite e grava o CSV."""
    tables = generate(seed, scale)
    aluno_rows = tables["aluno"]
    if not aluno_rows:
        raise ValueError("a escala escolhida não gerou alunos")
    reference = load(tables)
    equality_dre = aluno_rows[0][TABLES["aluno"].names.index("dre")]
    cases = _cases(equality_dre)
    tagged_results = []
    prepared = {}
    try:
        for case in cases:
            expected_rows = reference.execute(
                f"SELECT COUNT(*) FROM aluno WHERE {case.sql_where}"
            ).fetchone()[0]
            for scenario in "abc":
                configuration = _configuration_key(case, scenario)
                if configuration not in prepared:
                    prepared[configuration] = _prepare_configuration(
                        workspace,
                        aluno_rows,
                        case,
                        scenario,
                    )
                catalog, table, occupancy = prepared[configuration]
                run_cell = partial(
                    _measure_cell,
                    table,
                    occupancy,
                    len(aluno_rows),
                    case,
                    scenario,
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
                            f"{case.operation}/{scenario}: MiniDB={result.result_rows}, "
                            f"SQLite={expected_rows}"
                        )
                tagged_results.extend((configuration, result) for result in cell_results)

        after_maintenance = {
            configuration: maintain_table(table, aluno_rows)
            for configuration, (_, table, _) in prepared.items()
        }
        results = [
            _with_maintenance(result, after_maintenance[configuration])
            for configuration, result in tagged_results
        ]
    finally:
        for catalog, table, _ in prepared.values():
            table.close()
            catalog.close()
        reference.close()
    write_results(results_path, results)
    return results


def _measure_cell(
    table: BuiltTable,
    occupancy: dict[str, int],
    row_count: int,
    case: SelectionCase,
    scenario: str,
    expected_rows: int,
    seed: int,
    repetition: int,
    tolerance: float,
) -> MeasurementResult:
    index = next(iter(table.indexes.values()), None)
    operator = _operator(table, case, index)
    estimated, algorithm, details = _estimate(
        table, case, scenario, index, expected_rows, row_count
    )
    parameters = {
        "block_size": BLOCK_SIZE,
        "work_frames": WORK_FRAMES,
        "primary_blocks": occupancy["primary"],
        "secondary_blocks": sum(blocks for name, blocks in occupancy.items() if name != "primary"),
        "expected_rows": expected_rows,
        "stability_metric": "transfers",
        "stability_tolerance": tolerance,
    }
    parameters.update(details)
    spec = MeasurementSpec(
        "selection",
        case.operation,
        algorithm,
        scenario,
        seed,
        repetition,
        estimated,
        tuple(parameters.items()),
    )
    return measure(table.source.pool, operator, spec)


def _configuration_key(case: SelectionCase, scenario: str) -> tuple[str, tuple[str, ...]]:
    return scenario, () if scenario == "a" else case.fields


def _prepare_configuration(
    workspace: Path,
    rows: list[tuple],
    case: SelectionCase,
    scenario: str,
) -> tuple[Catalog, BuiltTable, dict[str, int]]:
    configuration = _configuration_key(case, scenario)
    fields = "-".join(configuration[1]) or "heap"
    directory = workspace / f"config-{scenario}-{fields}"
    if directory.exists():
        shutil.rmtree(directory)
    directory.mkdir(parents=True)
    pool = _pool(directory)
    catalog = Catalog(pool)
    catalog.create()
    table = build_table(pool, catalog, _entry(case, scenario, len(rows)), rows)
    return catalog, table, table.occupancy()


def _with_maintenance(result: MeasurementResult, after: dict[str, int]) -> MeasurementResult:
    updated = dict(result.spec.parameters)
    updated["primary_blocks_after_maintenance"] = after["primary"]
    updated["secondary_blocks_after_maintenance"] = sum(
        blocks for name, blocks in after.items() if name != "primary"
    )
    return replace(result, spec=replace(result.spec, parameters=tuple(updated.items())))


def _pool(directory: Path) -> BufferPool:
    policies = {area: LRU() for area in Area}
    return BufferPool(directory, BLOCK_SIZE, FRAMES, policies)


def _entry(case: SelectionCase, scenario: str, row_count: int) -> CatalogEntry:
    schema = TABLES["aluno"]
    if scenario == "a":
        return CatalogEntry(schema, Organization.HEAP)
    if scenario == "b":
        return CatalogEntry(schema, Organization.BPLUS, organization_fields=case.fields)
    if scenario != "c":
        raise ValueError(f"cenário de seleção desconhecido: {scenario}")
    if case.fields == ("cr",):
        index = CatalogIndex("aluno_cr.idx", IndexType.BPLUS, case.fields)
    else:
        buckets = max(3, ceil(row_count / 128))
        index = CatalogIndex(
            "aluno_dre.idx",
            IndexType.HASH,
            case.fields,
            unique=True,
            parameters=(("bucket_count", buckets),),
        )
    return CatalogEntry(schema, Organization.HEAP, indexes=(index,))


def _operator(table: BuiltTable, case: SelectionCase, index):
    if case.kind == "equality":
        return EqualitySelection(table.source, case.fields, case.value, index=index)
    return RangeSelection(
        table.source,
        case.fields,
        case.low,
        case.high,
        low_inclusive=case.low_inclusive,
        high_inclusive=case.high_inclusive,
        index=index,
    )


def _estimate(
    table: BuiltTable,
    case,
    scenario: str,
    index,
    expected_rows: int,
    row_count: int,
):
    source = table.source
    if scenario == "a":
        if case.kind == "equality":
            return linear_unique_selection(source.data_blocks), "linear_scan", {}
        return range_scan(source.data_blocks), "range_scan", {}
    if scenario == "b":
        details = {"bplus_height": source.height, "bplus_leaf_blocks": source.leaf_blocks}
        if case.kind == "equality":
            return bplus_primary_unique(source.height), "bplus_primary", details
        touched = max(1, ceil(source.leaf_blocks * expected_rows / row_count))
        details["estimated_leaf_blocks"] = touched
        return bplus_primary_range(source.height, touched), "bplus_primary", details
    if case.fields == ("cr",):
        details = {"bplus_height": index.height}
        return secondary_bplus_range(index.height, expected_rows), "bplus_secondary", details
    if case.kind == "equality":
        bucket_blocks = index.bucket_blocks(case.value)
        details = {"hash_bucket_blocks": bucket_blocks, "hash_bucket_count": index.bucket_count}
        return secondary_hash_unique(bucket_blocks), "hash_secondary", details
    details = {"hash_bucket_count": index.bucket_count}
    return range_scan(source.data_blocks), "hash_secondary_fallback_scan", details


def _cases(equality_dre: int) -> tuple[SelectionCase, ...]:
    return (
        SelectionCase(
            "unique_eq_dre", ("dre",), f"dre = {equality_dre}", "equality", value=equality_dre
        ),
        SelectionCase(
            "range_cr_1pct",
            ("cr",),
            "cr > 9",
            "range",
            low=9.0,
            low_inclusive=False,
        ),
        SelectionCase(
            "range_cr_50pct",
            ("cr",),
            "cr < 5",
            "range",
            high=5.0,
            high_inclusive=False,
        ),
        SelectionCase(
            "range_dre_1pct",
            ("dre",),
            "dre < 125020000",
            "range",
            high=125020000,
            high_inclusive=False,
        ),
        SelectionCase(
            "range_dre_50pct",
            ("dre",),
            "dre < 126000000",
            "range",
            high=126000000,
            high_inclusive=False,
        ),
    )
