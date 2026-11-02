"""Buffer pool: único caminho entre as camadas de cima e o disco simulado."""

from minidb.buffer.pool import Area, BufferPool, PoolStats, ReplacementPolicy

__all__ = ["Area", "BufferPool", "PoolStats", "ReplacementPolicy"]
