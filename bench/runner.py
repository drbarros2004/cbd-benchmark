"""Configuração-base, orquestrador de medição, ocupação e escrita em CSV."""

import csv
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path
from time import perf_counter
from typing import Protocol

from bench.costs import EstimatedCost
from minidb.buffer import LRU, Area, BufferPool, PoolStats, ReplacementPolicy

BLOCK_SIZE = 4096
BASE_FRAMES: dict[Area, int] = {
    Area.DATA: 16,
    Area.INDEX: 8,
    Area.CATALOG: 2,
    Area.WORK: 16,
}


def make_base_pool(
    directory: Path,
    *,
    block_size: int = BLOCK_SIZE,
    frames: Mapping[Area, int] = BASE_FRAMES,
    blocks_per_page: int = 1,
    data_policy: type[ReplacementPolicy] = LRU,
) -> BufferPool:
    """Instancia um BufferPool com a configuração-base e a política da área de dados."""
    policies = {area: data_policy() if area == Area.DATA else LRU() for area in Area}
    return BufferPool(
        directory,
        block_size,
        frames,
        policies,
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
            **{f.name: getattr(self, f.name) - getattr(other, f.name) for f in fields(self)}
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
    areas: dict[Area, PoolStats] = field(default_factory=dict)
    block_size: int = BLOCK_SIZE
    blocks_per_page: int = 1
    area_frames: dict[Area, int] = field(default_factory=dict)
    area_policies: dict[Area, str] = field(default_factory=dict)

    def row(self) -> dict[str, object]:
        """Achata métricas totais, custo estimado, áreas e fases para uma linha de CSV."""
        measured = self.counters
        result: dict[str, object] = {
            "experiment": self.spec.experiment,
            "operation": self.spec.operation,
            "algorithm": self.spec.algorithm,
            "scenario": self.spec.scenario,
            "seed": self.spec.seed,
            "repetition": self.spec.repetition,
            "block_size": self.block_size,
            "blocks_per_page": self.blocks_per_page,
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
        for key, value in self.spec.parameters:
            if key in result or key.startswith(("area_", "phase_", "frames_", "policy_")):
                raise ValueError(f"parâmetro colide com coluna reservada: {key}")
            result[key] = value
        for area in Area:
            if area in self.area_frames:
                result[f"frames_{area.value}"] = self.area_frames[area]
            if area in self.area_policies:
                result[f"policy_{area.value}"] = self.area_policies[area]
        for area in Area:
            if area in self.areas:
                stats = self.areas[area]
                prefix = f"area_{area.value}_"
                result |= {
                    f"{prefix}requests": stats.requests,
                    f"{prefix}hits": stats.hits,
                    f"{prefix}misses": stats.misses,
                    f"{prefix}hit_rate": stats.hit_rate,
                    f"{prefix}eviction_writes": stats.eviction_writes,
                    f"{prefix}forced_writes": stats.forced_writes,
                }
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
    before_areas = {area: pool.pool_stats(area) for area in Area}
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
    after_areas = {area: pool.pool_stats(area) for area in Area}
    areas = {area: after_areas[area] - before_areas[area] for area in Area}
    area_frames = {area: pool.frames(area) for area in Area}
    area_policies = {area: type(pool.policies[area]).__name__ for area in Area}

    operator_phases = getattr(operator, "phases", None)
    if operator_phases:
        phases = dict(operator_phases)
    else:
        phases = {
            "open": after_open - before,
            "next": after - after_open,
        }
    return MeasurementResult(
        spec,
        after - before,
        elapsed,
        rows,
        phases,
        areas,
        pool.block_size,
        pool.blocks_per_page,
        area_frames,
        area_policies,
    )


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
