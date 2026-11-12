"""Orquestrador de uma medição e escrita tabular dos resultados."""

import csv
from dataclasses import dataclass
from pathlib import Path
from time import perf_counter

from bench.costs import EstimatedCost
from minidb.buffer import Area, BufferPool
from minidb.monitor.metrics import CounterSnapshot, counter_snapshot


@dataclass(frozen=True)
class MeasurementSpec:
    """Identificação estável de uma medição da matriz."""

    experiment: str
    operation: str
    algorithm: str
    scenario: str
    seed: int
    repetition: int
    estimated: EstimatedCost
    parameters: tuple[tuple[str, object], ...] = ()


@dataclass(frozen=True)
class MeasurementResult:
    """Indicadores medidos e estimados de uma execução."""

    spec: MeasurementSpec
    counters: CounterSnapshot
    elapsed_seconds: float
    result_rows: int
    phases: dict[str, CounterSnapshot]

    def row(self) -> dict[str, object]:
        """Achata a medição para uma linha de CSV."""
        measured = self.counters
        result = {
            "experiment": self.spec.experiment,
            "operation": self.spec.operation,
            "algorithm": self.spec.algorithm,
            "scenario": self.spec.scenario,
            "seed": self.spec.seed,
            "repetition": self.spec.repetition,
            "result_rows": self.result_rows,
            "elapsed_seconds": self.elapsed_seconds,
            "reads": measured.reads,
            "writes": measured.writes,
            "transfers": measured.reads + measured.writes,
            "read_seeks": measured.read_seeks,
            "write_seeks": measured.write_seeks,
            "requests": measured.requests,
            "hits": measured.hits,
            "misses": measured.misses,
            "hit_rate": measured.hits / measured.requests if measured.requests else 0.0,
            "eviction_writes": measured.eviction_writes,
            "forced_writes": measured.forced_writes,
            "estimated_reads": self.spec.estimated.reads,
            "estimated_writes": self.spec.estimated.writes,
            "estimated_transfers": self.spec.estimated.transfers,
        }
        result.update(dict(self.spec.parameters))
        for phase, counters in sorted(self.phases.items()):
            prefix = f"phase_{phase}_"
            result |= {
                f"{prefix}reads": counters.reads,
                f"{prefix}writes": counters.writes,
                f"{prefix}transfers": counters.reads + counters.writes,
                f"{prefix}requests": counters.requests,
                f"{prefix}hits": counters.hits,
                f"{prefix}misses": counters.misses,
            }
        return result


def measure(pool: BufferPool, operator, spec: MeasurementSpec) -> MeasurementResult:
    """Executa uma primitiva com dados/índices/trabalho frios e catálogo preservado."""
    pool.force_write()
    pool.clear(Area.DATA, Area.INDEX, Area.WORK)
    before = counter_snapshot(pool)
    started = perf_counter()
    operator.open()
    rows = 0
    try:
        while operator.next() is not None:
            rows += 1
    finally:
        operator.close()
    pool.force_write()
    elapsed = perf_counter() - started
    counters = counter_snapshot(pool) - before
    phases = dict(getattr(operator, "phases", {}))
    return MeasurementResult(spec, counters, elapsed, rows, phases)


def write_results(path: Path, results: list[MeasurementResult]) -> None:
    """Grava um CSV com a união das colunas de fase presentes nas medições."""
    rows = [result.row() for result in results]
    if not rows:
        raise ValueError("não há medições para gravar")
    fixed = list(rows[0])
    extra = sorted({key for row in rows for key in row if key not in fixed})
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=fixed + extra)
        writer.writeheader()
        writer.writerows(rows)
