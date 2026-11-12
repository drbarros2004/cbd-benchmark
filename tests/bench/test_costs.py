import pytest

from bench.costs import (
    block_nested_loop,
    bplus_primary_range,
    bplus_primary_unique,
    external_sort,
    heap_scan,
    linear_unique_selection,
    partition_hash_join,
    range_scan,
    secondary_bplus_range,
    secondary_hash_unique,
    sort_merge_join,
)


def test_block_nested_loop_matches_documented_example():
    assert block_nested_loop(10, 5, 4).reads == 35


def test_external_sort_counts_run_generation_and_merge_passes():
    cost = external_sort(100, 10)
    assert cost.reads == 300
    assert cost.writes == 300
    assert cost.transfers == 600


def test_sort_merge_skips_sort_for_ordered_side():
    both_unsorted = sort_merge_join(10, 5, 4)
    left_ordered = sort_merge_join(10, 5, 4, left_ordered=True)
    assert both_unsorted == type(both_unsorted)(45, 30)
    assert left_ordered == type(left_ordered)(25, 10)


def test_partition_hash_base_and_reused_costs():
    assert partition_hash_join(100, 50).transfers == 450
    assert partition_hash_join(100, 50, repartitioned_blocks=20).transfers == 490
    assert partition_hash_join(100, 50, reused_primary_hash=True).transfers == 150


def test_selection_scan_costs():
    assert heap_scan(20).reads == 20
    assert range_scan(20).reads == 20
    assert linear_unique_selection(20).reads == 10
    assert linear_unique_selection(20, match_block=3).reads == 3


def test_selection_index_costs():
    assert bplus_primary_unique(3).reads == 3
    assert bplus_primary_range(3, 4).reads == 6
    assert secondary_hash_unique(2).reads == 3
    assert secondary_bplus_range(3, 10).reads == 13


@pytest.mark.parametrize("value", [-1, -10])
def test_costs_reject_negative_block_counts(value):
    with pytest.raises(ValueError):
        heap_scan(value)
