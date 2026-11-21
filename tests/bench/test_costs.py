"""Testes das fórmulas de custo analítico da bancada."""

import pytest

from bench.costs import (
    EstimatedCost,
    block_nested_loop,
    bplus_primary_range,
    bplus_primary_unique,
    external_sort,
    heap_scan,
    linear_unique_selection,
    partition_hash_join,
    primary_hash_selection,
    secondary_bplus_range,
    secondary_bplus_unique,
    secondary_hash_unique,
    sort_merge_join,
)


def test_block_nested_loop_matches_adr_0007_example():
    cost = block_nested_loop(outer_blocks=10, inner_blocks=5, work_frames=4)
    assert cost == EstimatedCost(reads=35, writes=0)
    assert cost.transfers == 35


def test_external_sort_computes_multipass_merge():
    # Aluno (896 blocos no heap, M=16): 56 runs exigem 2 passadas de intercalação
    materialized = external_sort(blocks=896, work_frames=16)
    assert materialized == EstimatedCost(reads=2688, writes=2688)
    assert materialized.transfers == 5376

    unmaterialized = external_sort(blocks=896, work_frames=16, materialize_output=False)
    assert unmaterialized == EstimatedCost(reads=2688, writes=1792)
    assert unmaterialized.transfers == 4480
    assert external_sort(blocks=0, work_frames=16) == EstimatedCost(0, 0)


def test_partition_hash_join_distinguishes_memory_single_and_recursive_passes():
    # Turma = 64, Aluno = 896, M = 16: uma passada, 3(b_r + b_s) + 4 n_h com n_h = 15
    single_pass = partition_hash_join(build_blocks=64, probe_blocks=896, work_frames=16)
    assert single_pass == EstimatedCost(reads=2 * 960 + 30, writes=960 + 30)
    assert single_pass.transfers == 3 * 960 + 4 * 15

    # Aluno = 896, Inscrição = 1415: duas passadas de particionamento
    recursive = partition_hash_join(build_blocks=896, probe_blocks=1415, work_frames=16)
    assert recursive == EstimatedCost(reads=3 * 2311 + 30, writes=2 * 2311 + 30)

    # construção de até M - 1 blocos: n_h = 0, cada relação é lida uma vez
    in_memory = partition_hash_join(build_blocks=15, probe_blocks=896, work_frames=16)
    assert in_memory == EstimatedCost(reads=15 + 896, writes=0)

    reused = partition_hash_join(
        build_blocks=64, probe_blocks=896, work_frames=16, reused_primary_hash=True
    )
    assert reused == EstimatedCost(reads=960, writes=0)


def test_sort_merge_join_skips_sort_when_input_is_ordered():
    both_unsorted = sort_merge_join(10, 20, work_frames=4)
    one_ordered = sort_merge_join(10, 20, work_frames=4, left_ordered=True)
    both_ordered = sort_merge_join(10, 20, work_frames=4, left_ordered=True, right_ordered=True)

    assert both_ordered == EstimatedCost(reads=30, writes=0)
    assert one_ordered.reads < both_unsorted.reads
    assert one_ordered.writes < both_unsorted.writes

    # a direita lida pelo índice troca a ordenação e a leitura dela pelo custo do índice
    by_index = sort_merge_join(10, 20, 4, left_ordered=True, right_index=EstimatedCost(57))
    assert by_index == EstimatedCost(reads=10 + 57, writes=0)


@pytest.mark.parametrize(
    ("fn", "args"),
    [
        (heap_scan, (-1,)),
        (linear_unique_selection, (-1,)),
        (bplus_primary_unique, (0,)),
        (bplus_primary_range, (3, 0)),
        (secondary_bplus_unique, (0,)),
        (secondary_bplus_range, (3, 1, -1)),
        (primary_hash_selection, (0,)),
        (secondary_hash_unique, (0,)),
        (external_sort, (10, 2)),
        (block_nested_loop, (10, 5, 2)),
        (sort_merge_join, (-1, 5, 4)),
        (partition_hash_join, (10, 5, 2)),
    ],
)
def test_invalid_cost_arguments_raise_value_error(fn, args):
    with pytest.raises(ValueError):
        fn(*args)


def test_secondary_range_over_bplus_primary_descends_per_reference():
    # índice de altura 2, 3 blocos de folhas e listas, 10 linhas; a B+ primária tem altura 3
    assert secondary_bplus_range(2, 3, 10) == EstimatedCost(2 - 1 + 3 + 10)
    assert secondary_bplus_range(2, 3, 10, reference_cost=3) == EstimatedCost(2 - 1 + 3 + 30)
