import csv

from bench.join_experiment import run_join_experiment


def test_join_matrix_runs_45_cells_and_writes_csv(tmp_path):
    output = tmp_path / "results" / "join.csv"
    results = run_join_experiment(
        tmp_path / "work",
        output,
        seed=1,
        scale=0.001,
        min_repetitions=1,
        max_repetitions=1,
    )

    assert len(results) == 45
    assert {result.spec.scenario for result in results} == {"a", "b", "c", "d", "e"}
    assert {result.spec.operation for result in results} == {
        "small_small",
        "small_large",
        "large_large",
    }
    assert {result.spec.algorithm for result in results} == {
        "block_nested_loop",
        "sort_merge",
        "partition_hash",
    }
    assert all(dict(result.spec.parameters)["block_size"] == 4096 for result in results)
    assert all(
        dict(result.spec.parameters)["expected_rows"] == result.result_rows for result in results
    )
    assert all(
        dict(result.spec.parameters)["left_primary_blocks_after_maintenance"] > 0
        for result in results
    )

    with output.open(encoding="utf-8", newline="") as source:
        rows = list(csv.DictReader(source))
    assert len(rows) == 45
    assert all(row["expected_rows"] == row["result_rows"] for row in rows)
    assert len(list((tmp_path / "work").glob("config-*"))) == 15
