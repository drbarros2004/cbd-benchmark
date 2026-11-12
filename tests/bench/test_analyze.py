import csv
from pathlib import Path

import pytest

from bench.analyze import analyze, summarize


def _row(
    experiment: str,
    operation: str,
    algorithm: str,
    scenario: str,
    transfers: float,
    estimated: float,
) -> dict[str, str]:
    return {
        "experiment": experiment,
        "operation": operation,
        "algorithm": algorithm,
        "scenario": scenario,
        "transfers": str(transfers),
        "estimated_transfers": str(estimated),
        "elapsed_seconds": "0.5",
        "hit_rate": "0.75",
    }


def test_summarize_averages_repetitions_and_difference() -> None:
    rows = [_row("selection", "dre = ?", "bplus", "a", value, 10) for value in (10, 12, 11)]

    summary = summarize(rows)

    assert len(summary) == 1
    assert summary[0].repetitions == 3
    assert summary[0].measured_transfers == pytest.approx(11)
    assert summary[0].estimated_transfers == pytest.approx(10)
    assert summary[0].difference_percent == pytest.approx(10)


def test_analyze_writes_summary_markdown_and_operation_charts(tmp_path: Path) -> None:
    results = tmp_path / "results"
    results.mkdir()
    fieldnames = [
        "experiment",
        "operation",
        "algorithm",
        "scenario",
        "transfers",
        "estimated_transfers",
        "elapsed_seconds",
        "hit_rate",
    ]
    inputs = {
        "selection.csv": [_row("selection", "dre = ?", "bplus", "a", 8, 10)],
        "join.csv": [_row("join", "Curso ⋈ Disciplina", "sort-merge", "b", 20, 18)],
    }
    for name, rows in inputs.items():
        with (results / name).open("w", encoding="utf-8", newline="") as output:
            writer = csv.DictWriter(output, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(rows)

    generated = analyze(results)

    assert results / "summary.csv" in generated
    assert results / "summary.md" in generated
    assert (results / "summary.csv").is_file()
    assert "Curso ⋈ Disciplina" in (results / "summary.md").read_text(encoding="utf-8")
    charts = sorted((results / "figures").glob("*.svg"))
    assert len(charts) == 2
    assert all("<svg" in path.read_text(encoding="utf-8") for path in charts)
