from bench.run import run_benchmarks


def test_run_benchmarks_can_execute_selection_only(tmp_path):
    generated = run_benchmarks(
        "selection",
        seed=1,
        scale=0.01,
        out=tmp_path / "results",
        workspace=tmp_path / "work",
        min_repetitions=1,
        max_repetitions=1,
        tolerance=0.05,
    )

    assert generated == [tmp_path / "results" / "selection.csv"]
    assert generated[0].is_file()
    assert generated[0].read_text(encoding="utf-8").count("\n") == 16
