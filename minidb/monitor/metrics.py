"""Snapshots dos contadores usados para separar fases das primitivas."""

from dataclasses import dataclass

from minidb.buffer import Area, BufferPool


@dataclass(frozen=True)
class CounterSnapshot:
    """Contadores físicos e do buffer pool em um instante."""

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
    def seeks(self) -> int:
        """Total de seeks físicos de leitura e gravação."""
        return self.read_seeks + self.write_seeks

    @property
    def hit_rate(self) -> float:
        """Taxa de acerto do snapshot; 0 sem requisições."""
        return self.hits / self.requests if self.requests else 0.0

    def __add__(self, other: "CounterSnapshot") -> "CounterSnapshot":
        """Soma contadores de fases independentes."""
        return CounterSnapshot(
            self.reads + other.reads,
            self.writes + other.writes,
            self.read_seeks + other.read_seeks,
            self.write_seeks + other.write_seeks,
            self.requests + other.requests,
            self.hits + other.hits,
            self.misses + other.misses,
            self.eviction_writes + other.eviction_writes,
            self.forced_writes + other.forced_writes,
        )

    def __sub__(self, other: "CounterSnapshot") -> "CounterSnapshot":
        """Diferença entre dois snapshots."""
        return CounterSnapshot(
            self.reads - other.reads,
            self.writes - other.writes,
            self.read_seeks - other.read_seeks,
            self.write_seeks - other.write_seeks,
            self.requests - other.requests,
            self.hits - other.hits,
            self.misses - other.misses,
            self.eviction_writes - other.eviction_writes,
            self.forced_writes - other.forced_writes,
        )


def counter_snapshot(pool: BufferPool, area: Area | None = None) -> CounterSnapshot:
    """Copia os contadores globais de disco e os do buffer (globais ou de uma área)."""
    io = pool.io_stats()
    buffer = pool.pool_stats(area)
    return CounterSnapshot(
        io.reads,
        io.writes,
        io.read_seeks,
        io.write_seeks,
        buffer.requests,
        buffer.hits,
        buffer.misses,
        buffer.eviction_writes,
        buffer.forced_writes,
    )
