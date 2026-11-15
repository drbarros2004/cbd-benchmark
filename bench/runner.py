"""Configuração-base, orquestrador de medição, ocupação e escrita em CSV."""

import csv
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from time import perf_counter
from typing import Protocol

from bench.costs import EstimatedCost
from minidb.buffer import LRU, MRU, Area, BufferPool, ReplacementPolicy
from minidb.storage import HeapFile

BLOCK_SIZE = 4096
BASE_FRAMES: dict[Area, int] = {
    Area.DATA: 16,
    Area.INDEX: 8,
    Area.CATALOG: 2,
    Area.WORK: 16,
}


def make_policies(*, nested_loop: bool = False) -> dict[Area, ReplacementPolicy]:
    """Cria políticas padrão: MRU em dados no nested-loop e LRU no restante."""
    return {area: MRU() if nested_loop and area == Area.DATA else LRU() for area in Area}


def make_base_pool(
    directory: Path,
    *,
    block_size: int = BLOCK_SIZE,
    frames: Mapping[Area, int] = BASE_FRAMES,
    blocks_per_page: int = 1,
    nested_loop: bool = False,
) -> BufferPool:
    """Instancia um BufferPool com a configuração-base da bancada."""
    return BufferPool(
        directory,
        block_size,
        frames,
        make_policies(nested_loop=nested_loop),
        blocks_per_page=blocks_per_page,
    )


class Operator(Protocol):
    """Interface iteradora open/next/close das primitivas medidas."""

    def open(self) -> None:
        """Prepara o operador e executa sua fase bloqueante, se houver."""

    def next(self) -> tuple | None:
        """Devolve a próxima tupla do resultado, ou None ao fim."""

    def close(self) -> None:
        """Libera recursos e encerra o operador."""


class HeapScanOperator:
    """Adaptador iterador open/next/close para varredura sequencial em heap."""

    def __init__(self, heap: HeapFile) -> None:
        self.heap = heap

    def open(self) -> None:
        """Posiciona o cursor no início do arquivo heap."""
        self.heap.reset()

    def next(self) -> tuple | None:
        """Devolve a próxima linha da varredura, ou None ao fim."""
        item = self.heap.scan()
        return None if item is None else item[1]

    def close(self) -> None:
        """Reposiciona o cursor ao encerrar a leitura."""
        self.heap.reset()


@dataclass(frozen=True)
class CounterSnapshot:
    """Retrato acumulado dos contadores físicos de E/S e do buffer pool."""

    reads: int
    writes: int
    read_seeks: int
    write_seeks: int
    requests: int
    hits: int
    misses: int
    eviction_writes: int
    forced_writes: int

    @property
    def transfers(self) -> int:
        """Total de blocos lidos e gravados no disco simulado."""
        return self.reads + self.writes

    @property
    def hit_rate(self) -> float:
        """Taxa de acertos sobre o total de requisições."""
        return self.hits / self.requests if self.requests else 0.0

    def __sub__(self, other: "CounterSnapshot") -> "CounterSnapshot":
        return CounterSnapshot(
            reads=self.reads - other.reads,
            writes=self.writes - other.writes,
            read_seeks=self.read_seeks - other.read_seeks,
            write_seeks=self.write_seeks - other.write_seeks,
            requests=self.requests - other.requests,
            hits=self.hits - other.hits,
            misses=self.misses - other.misses,
            eviction_writes=self.eviction_writes - other.eviction_writes,
            forced_writes=self.forced_writes - other.forced_writes,
        )


def counter_snapshot(pool: BufferPool) -> CounterSnapshot:
    """Captura os contadores globais atuais de E/S e do buffer pool."""
    io = pool.io_stats()
    buf = pool.pool_stats()
    return CounterSnapshot(
        reads=io.reads,
        writes=io.writes,
        read_seeks=io.read_seeks,
        write_seeks=io.write_seeks,
        requests=buf.requests,
        hits=buf.hits,
        misses=buf.misses,
        eviction_writes=buf.eviction_writes,
        forced_writes=buf.forced_writes,
    )


@dataclass(frozen=True)
class OccupancyRecord:
    """Ocupação física em blocos de uma estrutura antes ou depois da manutenção."""

    structure: str
    kind: str
    stage: str
    total_blocks: int
    data_blocks: int
    free_blocks: int
    used_blocks: int


def measure_occupancy(
    pool: BufferPool,
    structure: str,
    kind: str,
    stage: str,
    file_id: int,
) -> OccupancyRecord:
    """Coleta a ocupação de blocos de um arquivo pelo cabeçalho do pool."""
    total = pool.num_blocks(file_id)
    data = max(0, total - 1)
    free = pool.free_blocks(file_id)
    used = max(0, data - free)
    return OccupancyRecord(
        structure=structure,
        kind=kind,
        stage=stage,
        total_blocks=total,
        data_blocks=data,
        free_blocks=free,
        used_blocks=used,
    )


def write_occupancy(path: Path, records: Sequence[OccupancyRecord]) -> None:
    """Grava a ocupação das estruturas em CSV."""
    if not records:
        raise ValueError("não há registros de ocupação para gravar")
    rows = [asdict(record) for record in records]
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


@dataclass(frozen=True)
class MeasurementSpec:
    """Identificação e custo estimado de uma medição da bancada."""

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
    """Indicadores medidos e estimados de uma execução completa."""

    spec: MeasurementSpec
    counters: CounterSnapshot
    elapsed_seconds: float
    result_rows: int
    phases: dict[str, CounterSnapshot]

    def row(self) -> dict[str, object]:
        """Achata métricas totais, custo estimado e fases para uma linha de CSV."""
        measured = self.counters
        result: dict[str, object] = {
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
            "transfers": measured.transfers,
            "read_seeks": measured.read_seeks,
            "write_seeks": measured.write_seeks,
            "requests": measured.requests,
            "hits": measured.hits,
            "misses": measured.misses,
            "hit_rate": measured.hit_rate,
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
                f"{prefix}transfers": counters.transfers,
                f"{prefix}requests": counters.requests,
                f"{prefix}hits": counters.hits,
                f"{prefix}misses": counters.misses,
            }
        return result


def measure(pool: BufferPool, operator: Operator, spec: MeasurementSpec) -> MeasurementResult:
    """Executa uma primitiva com dados/índices/trabalho frios e catálogo preservado."""
    pool.force_write()
    pool.clear(Area.DATA, Area.INDEX, Area.WORK)
    before = counter_snapshot(pool)
    started = perf_counter()
    operator.open()
    after_open = counter_snapshot(pool)
    rows = 0
    try:
        while operator.next() is not None:
            rows += 1
    finally:
        operator.close()
    pool.force_write()
    elapsed = perf_counter() - started
    after = counter_snapshot(pool)

    operator_phases = getattr(operator, "phases", None)
    if operator_phases:
        phases = dict(operator_phases)
    else:
        phases = {
            "open": after_open - before,
            "next": after - after_open,
        }
    return MeasurementResult(spec, after - before, elapsed, rows, phases)


def write_results(path: Path, results: Sequence[MeasurementResult]) -> None:
    """Grava os resultados de medições em CSV com a união das colunas presentes."""
    if not results:
        raise ValueError("não há medições para gravar")
    rows = [result.row() for result in results]
    fixed = list(rows[0])
    extra = sorted({key for row in rows for key in row if key not in fixed})
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=fixed + extra, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
