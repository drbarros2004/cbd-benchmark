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
    """Scan sequencial: b_r leituras (Silberschatz 7ª ed., seção 15.3.1, p. 695)."""
    return EstimatedCost(_nonnegative(blocks, "blocks"))


def linear_unique_selection(blocks: int) -> EstimatedCost:
    """Busca linear UNIQUE (Silberschatz 7ª ed., seção 15.3.1, p. 695)."""
    return EstimatedCost(ceil(_nonnegative(blocks, "blocks") / 2))


def bplus_primary_unique(height: int) -> EstimatedCost:
    """Igualdade em B+ primária, height níveis (Silberschatz 7ª ed., seção 15.3.1, p. 696)."""
    return EstimatedCost(_positive(height, "height"))


def bplus_primary_range(height: int, leaf_blocks: int) -> EstimatedCost:
    """Faixa em B+ primária, height níveis (Silberschatz 7ª ed., seção 15.3.1, p. 696, 698)."""
    height = _positive(height, "height")
    leaf_blocks = _positive(leaf_blocks, "leaf_blocks")
    return EstimatedCost(height - 1 + leaf_blocks)


def secondary_bplus_unique(height: int) -> EstimatedCost:
    """Igualdade em B+ secundária, height níveis (Silberschatz 7ª ed., seção 15.3.1, p. 697)."""
    return EstimatedCost(_positive(height, "height") + 1)


def secondary_bplus_range(
    height: int, index_blocks: int, result_rows: int, reference_cost: int = 1
) -> EstimatedCost:
    """Faixa em B+ secundária: h - 1 + b + n referências, adaptada do Elmasri (19.4, p. 715)."""
    height = _positive(height, "height")
    # o Elmasri dá x + b_I1/2 + r/2 para meia faixa; aqui b e n são os blocos e as linhas reais
    # da faixa, e b soma às folhas uma lista de ponteiros por valor, como o +1 da igualdade
    index_blocks = _positive(index_blocks, "index_blocks")
    rows = _nonnegative(result_rows, "result_rows")
    # sobre B+ primária, a referência é a chave e desce a árvore (Silberschatz, 14.4.2, p. 653)
    return EstimatedCost(height - 1 + index_blocks + rows * _positive(reference_cost, "cost"))


def primary_hash_selection(bucket_blocks: int) -> EstimatedCost:
    """Igualdade em hash primário e overflow (Silberschatz 7ª ed., seção 14.5, p. 658-660)."""
    return EstimatedCost(_positive(bucket_blocks, "bucket_blocks"))


def secondary_hash_unique(bucket_blocks: int) -> EstimatedCost:
    """Hash secundário UNIQUE (Silberschatz 7ª ed., seções 14.5 e 15.3.1, p. 658-660, 696)."""
    return EstimatedCost(_positive(bucket_blocks, "bucket_blocks") + 1)


def external_sort(
    blocks: int, work_frames: int, *, materialize_output: bool = True
) -> EstimatedCost:
    """Ordenação externa com ou sem gravação final (Silberschatz 7ª ed., seção 15.4.2, p. 703)."""
    blocks = _nonnegative(blocks, "blocks")
    frames = _min_work_frames(work_frames)
    if blocks == 0:
        return EstimatedCost(0, 0)
    runs = ceil(blocks / frames)
    merge_passes = 0
    while runs > 1:
        runs = ceil(runs / (frames - 1))
        merge_passes += 1
    read_passes = 1 + merge_passes
    write_passes = read_passes if materialize_output else merge_passes
    return EstimatedCost(blocks * read_passes, blocks * write_passes)


def block_nested_loop(outer_blocks: int, inner_blocks: int, work_frames: int) -> EstimatedCost:
    """BNL: b_r + ceil(b_r / (M - 2)) * b_s (Silberschatz 7ª ed., seção 15.5.2, p. 707)."""
    outer = _nonnegative(outer_blocks, "outer_blocks")
    inner = _nonnegative(inner_blocks, "inner_blocks")
    frames = _min_work_frames(work_frames)
    passes = ceil(outer / (frames - 2)) if outer else 0
    return EstimatedCost(outer + passes * inner)


def sort_merge_join(
    left_blocks: int,
    right_blocks: int,
    work_frames: int,
    *,
    left_ordered: bool = False,
    right_ordered: bool = False,
    right_index: EstimatedCost | None = None,
) -> EstimatedCost:
    """Sort-merge join com runs materializadas (Silberschatz 7ª ed., seção 15.5.4.2, p. 710)."""
    left = _nonnegative(left_blocks, "left_blocks")
    right = _nonnegative(right_blocks, "right_blocks")
    frames = _min_work_frames(work_frames)
    left_sort = EstimatedCost(0) if left_ordered else external_sort(left, frames)
    right_sort = EstimatedCost(0) if right_ordered else external_sort(right, frames)
    if right_index is not None:
        # a direita em ordem pelo índice secundário: a faixa inteira dele, sem ordenar e sem
        # ler a run, com um acesso por registro (Silberschatz, seção 15.5.4.3, p. 712)
        right_sort, right = EstimatedCost(0), right_index.reads
    return EstimatedCost(
        left_sort.reads + right_sort.reads + left + right,
        left_sort.writes + right_sort.writes,
    )


def partition_hash_join(
    build_blocks: int,
    probe_blocks: int,
    work_frames: int,
    *,
    reused_primary_hash: bool = False,
) -> EstimatedCost:
    """Partition-hash join (Silberschatz 7ª ed., seções 15.5.5.2 e 15.5.5.4, p. 714, 716-717)."""
    build = _nonnegative(build_blocks, "build_blocks")
    probe = _nonnegative(probe_blocks, "probe_blocks")
    total = build + probe
    frames = _min_work_frames(work_frames)
    fanout = frames - 1
    # sem partições quando os buckets já são as partições ou a construção cabe na memória,
    # com um frame para ler a sondagem: n_h = 0 e b_r + b_s (p. 717)
    if reused_primary_hash or build <= fanout:
        return EstimatedCost(total)

    passes = 1
    partition_size = ceil(build / fanout)
    while partition_size > fanout:
        passes += 1
        partition_size = ceil(partition_size / fanout)
    # 4 n_h: cada uma das n_h = M - 1 partições de cada relação termina num bloco parcial,
    # gravado e lido de novo (p. 716)
    partial = 2 * fanout
    return EstimatedCost((passes + 1) * total + partial, passes * total + partial)


def _nonnegative(value: int, name: str) -> int:
    if value < 0:
        raise ValueError(f"{name} não pode ser negativo")
    return value


def _positive(value: int, name: str) -> int:
    if value < 1:
        raise ValueError(f"{name} deve ser positivo")
    return value


def _min_work_frames(work_frames: int) -> int:
    if work_frames < 3:
        raise ValueError("área de trabalho exige pelo menos 3 frames")
    return work_frames
