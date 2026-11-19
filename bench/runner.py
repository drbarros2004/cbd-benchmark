"""Configuração-base, orquestrador de medição, ocupação e escrita em CSV."""

import csv
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from time import perf_counter
from typing import Protocol

from bench.costs import EstimatedCost
from minidb.buffer import LRU, Area, BufferPool, PoolStats, ReplacementPolicy
from minidb.files import IOStats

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
    io: IOStats
    buffer: PoolStats
    elapsed_seconds: float
    result_rows: int
    phases: dict[str, tuple[IOStats, PoolStats]]
    areas: dict[Area, PoolStats]
    block_size: int
    blocks_per_page: int
    area_frames: dict[Area, int]
    area_policies: dict[Area, str]

    def row(self) -> dict[str, object]:
        """Achata métricas totais, custo estimado, áreas e fases para uma linha de CSV."""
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
            "reads": self.io.reads,
            "writes": self.io.writes,
            "transfers": self.io.transfers,
            "read_seeks": self.io.read_seeks,
            "write_seeks": self.io.write_seeks,
            **_pool_columns(self.buffer),
            "estimated_reads": self.spec.estimated.reads,
            "estimated_writes": self.spec.estimated.writes,
            "estimated_transfers": self.spec.estimated.transfers,
        }
        for key, value in self.spec.parameters:
            if key in result or key.startswith(("area_", "phase_", "frames_", "policy_")):
                raise ValueError(f"parâmetro colide com coluna reservada: {key}")
            result[key] = value
        for area in Area:
            result[f"frames_{area.value}"] = self.area_frames[area]
            result[f"policy_{area.value}"] = self.area_policies[area]
            result |= _pool_columns(self.areas[area], f"area_{area.value}_")
        for phase, (io, buffer) in sorted(self.phases.items()):
            prefix = f"phase_{phase}_"
            result |= {
                f"{prefix}reads": io.reads,
                f"{prefix}writes": io.writes,
                f"{prefix}transfers": io.transfers,
                f"{prefix}requests": buffer.requests,
                f"{prefix}hits": buffer.hits,
                f"{prefix}misses": buffer.misses,
            }
        return result


def _pool_columns(stats: PoolStats, prefix: str = "") -> dict[str, object]:
    """Métricas do buffer pool como colunas do CSV, com a taxa de acerto."""
    columns = asdict(stats) | {"hit_rate": stats.hit_rate}
    return {prefix + name: value for name, value in columns.items()}


def measure(pool: BufferPool, operator: Operator, spec: MeasurementSpec) -> MeasurementResult:
    """Executa uma primitiva com dados/índices/trabalho frios e catálogo preservado."""
    pool.force_write()
    pool.clear(Area.DATA, Area.INDEX, Area.WORK)
    io_start, buffer_start = pool.io_stats(), pool.pool_stats()
    areas_start = {area: pool.pool_stats(area) for area in Area}
    started = perf_counter()
    rows = 0
    try:
        operator.open()
        io_open, buffer_open = pool.io_stats(), pool.pool_stats()
        while operator.next() is not None:
            rows += 1
    finally:
        operator.close()
    pool.force_write()
    elapsed = perf_counter() - started
    io_end, buffer_end = pool.io_stats(), pool.pool_stats()
    return MeasurementResult(
        spec,
        io_end - io_start,
        buffer_end - buffer_start,
        elapsed,
        rows,
        phases={
            "open": (io_open - io_start, buffer_open - buffer_start),
            "next": (io_end - io_open, buffer_end - buffer_open),
        },
        areas={area: pool.pool_stats(area) - areas_start[area] for area in Area},
        block_size=pool.block_size,
        blocks_per_page=pool.blocks_per_page,
        area_frames={area: pool.frames(area) for area in Area},
        area_policies={area: type(pool.policies[area]).__name__ for area in Area},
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
