import csv

from bench.selection_experiment import run_selection_experiment


def test_selection_matrix_runs_15_cells_and_writes_csv(tmp_path):
    output = tmp_path / "results" / "selection.csv"
    results = run_selection_experiment(
        tmp_path / "work",
        output,
        seed=1,
        scale=0.01,
        min_repetitions=1,
        max_repetitions=1,
    )

    assert len(results) == 15
    assert {result.spec.scenario for result in results} == {"a", "b", "c"}
    assert {result.spec.operation for result in results} == {
        "unique_eq_dre",
        "range_cr_1pct",
        "range_cr_50pct",
        "range_dre_1pct",
        "range_dre_50pct",
    }
    assert all(dict(result.spec.parameters)["block_size"] == 4096 for result in results)
    assert all(dict(result.spec.parameters)["primary_blocks"] > 0 for result in results)
    assert all(
        dict(result.spec.parameters)["primary_blocks_after_maintenance"] > 0 for result in results
    )

    with output.open(encoding="utf-8", newline="") as source:
        rows = list(csv.DictReader(source))
    assert len(rows) == 15
    assert {row["scenario"] for row in rows} == {"a", "b", "c"}
    assert all(row["expected_rows"] == row["result_rows"] for row in rows)
    assert len(list((tmp_path / "work").glob("config-*"))) == 5


def test_selection_repetitions_reuse_prepared_configurations(tmp_path):
    output = tmp_path / "results" / "selection.csv"

    results = run_selection_experiment(
        tmp_path / "work",
        output,
        seed=1,
        scale=0.001,
        min_repetitions=3,
        max_repetitions=3,
    )

    assert len(results) == 45
    assert {result.spec.repetition for result in results} == {1, 2, 3}
    assert len(list((tmp_path / "work").glob("config-*"))) == 5
