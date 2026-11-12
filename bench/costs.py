"""Fórmulas de custo em transferências de blocos usadas pela bancada."""

from dataclasses import dataclass
from math import ceil


@dataclass(frozen=True)
class EstimatedCost:
    """Leituras e gravações estimadas por uma fórmula de custo."""

    reads: int
    writes: int = 0

    @property
    def transfers(self) -> int:
        """Total de blocos transferidos."""
        return self.reads + self.writes


def heap_scan(blocks: int) -> EstimatedCost:
    """Scan sequencial: b_r leituras. Silberschatz 7e, seção 15.2, p. 694."""
    return EstimatedCost(_nonnegative(blocks, "blocks"))


def block_nested_loop(outer_blocks: int, inner_blocks: int, work_frames: int) -> EstimatedCost:
    """BNL: b_r + ceil(b_r/(M-2))*b_s. Silberschatz 7e, seção 15.5.2, p. 707."""
    outer = _nonnegative(outer_blocks, "outer_blocks")
    inner = _nonnegative(inner_blocks, "inner_blocks")
    if work_frames < 3:
        raise ValueError("nested-loop em blocos exige M >= 3")
    passes = ceil(outer / (work_frames - 2)) if outer else 0
    return EstimatedCost(outer + passes * inner)


def external_sort(blocks: int, work_frames: int) -> EstimatedCost:
    """Ordenação externa materializada. Silberschatz 7e, seção 15.4.2, p. 702-703."""
    blocks = _nonnegative(blocks, "blocks")
    if work_frames < 3:
        raise ValueError("ordenação externa exige M >= 3")
    if blocks == 0:
        return EstimatedCost(0, 0)
    runs = ceil(blocks / work_frames)
    merge_passes = 0
    while runs > 1:
        runs = ceil(runs / (work_frames - 1))
        merge_passes += 1
    passes = 1 + merge_passes
    return EstimatedCost(blocks * passes, blocks * passes)


def sort_merge_join(
    left_blocks: int,
    right_blocks: int,
    work_frames: int,
    *,
    left_ordered: bool = False,
    right_ordered: bool = False,
) -> EstimatedCost:
    """Sort-merge com runs materializadas e uma leitura final das duas entradas."""
    left = _nonnegative(left_blocks, "left_blocks")
    right = _nonnegative(right_blocks, "right_blocks")
    left_sort = EstimatedCost(0) if left_ordered else external_sort(left, work_frames)
    right_sort = EstimatedCost(0) if right_ordered else external_sort(right, work_frames)
    return EstimatedCost(
        left_sort.reads + right_sort.reads + left + right,
        left_sort.writes + right_sort.writes,
    )


def partition_hash_join(
    left_blocks: int,
    right_blocks: int,
    *,
    reused_primary_hash: bool = False,
    repartitioned_blocks: int = 0,
) -> EstimatedCost:
    """Grace hash: 3*(b_r+b_s), mais 2 transferências por bloco reparticionado."""
    left = _nonnegative(left_blocks, "left_blocks")
    right = _nonnegative(right_blocks, "right_blocks")
    repartitioned = _nonnegative(repartitioned_blocks, "repartitioned_blocks")
    total = left + right
    if reused_primary_hash:
        if repartitioned:
            raise ValueError("reuso direto não aceita custo agregado de reparticionamento")
        return EstimatedCost(total)
    return EstimatedCost(2 * total + repartitioned, total + repartitioned)


def linear_unique_selection(blocks: int, match_block: int | None = None) -> EstimatedCost:
    """Busca linear UNIQUE: até achar o bloco; sem posição, usa ceil(b_r/2)."""
    blocks = _nonnegative(blocks, "blocks")
    if match_block is None:
        return EstimatedCost(ceil(blocks / 2))
    if blocks == 0 or not 1 <= match_block <= blocks:
        raise ValueError("match_block deve apontar para um bloco existente")
    return EstimatedCost(match_block)


def range_scan(blocks: int) -> EstimatedCost:
    """Faixa sem acesso ordenado exige ler todos os b_r blocos."""
    return heap_scan(blocks)


def bplus_primary_unique(height: int) -> EstimatedCost:
    """Igualdade UNIQUE em B+ primária: um bloco por nível da árvore."""
    return EstimatedCost(_positive(height, "height"))


def bplus_primary_range(height: int, leaf_blocks: int) -> EstimatedCost:
    """Faixa em B+ primária: descida até a primeira folha e folhas seguintes."""
    height = _positive(height, "height")
    leaf_blocks = _positive(leaf_blocks, "leaf_blocks")
    return EstimatedCost(height + leaf_blocks - 1)


def secondary_hash_unique(bucket_blocks: int) -> EstimatedCost:
    """Hash secundário UNIQUE: cadeia do bucket e um bloco do arquivo de dados."""
    return EstimatedCost(_positive(bucket_blocks, "bucket_blocks") + 1)


def secondary_bplus_range(height: int, result_rows: int) -> EstimatedCost:
    """Faixa em B+ secundária: descida no índice e um acesso de dados por resultado."""
    height = _positive(height, "height")
    return EstimatedCost(height + _nonnegative(result_rows, "result_rows"))


def _nonnegative(value: int, name: str) -> int:
    if value < 0:
        raise ValueError(f"{name} não pode ser negativo")
    return value


def _positive(value: int, name: str) -> int:
    if value < 1:
        raise ValueError(f"{name} deve ser positivo")
    return value
