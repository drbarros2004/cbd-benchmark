"""Resume medições da bancada e gera tabelas e gráficos reproduzíveis."""

import argparse
import csv
import re
from dataclasses import asdict, dataclass
from html import escape
from pathlib import Path


@dataclass(frozen=True)
class SummaryRow:
    """Resumo de todas as repetições de uma célula experimental."""

    experiment: str
    operation: str
    algorithm: str
    scenario: str
    repetitions: int
    measured_transfers: float
    estimated_transfers: float
    difference_percent: float
    elapsed_seconds: float
    hit_rate: float


def read_results(paths: list[Path]) -> list[dict[str, str]]:
    """Lê e concatena CSVs produzidos pela bancada."""
    rows = []
    for path in paths:
        with path.open(encoding="utf-8", newline="") as source:
            rows.extend(csv.DictReader(source))
    return rows


def summarize(rows: list[dict[str, str]]) -> list[SummaryRow]:
    """Agrega repetições pela célula da matriz usando médias aritméticas."""
    groups: dict[tuple[str, str, str, str], list[dict[str, str]]] = {}
    for row in rows:
        key = (
            row["experiment"],
            row["operation"],
            row["algorithm"],
            row["scenario"],
        )
        groups.setdefault(key, []).append(row)

    summary = []
    for key, measurements in sorted(groups.items()):
        repetitions = len(measurements)
        measured = sum(float(row["transfers"]) for row in measurements) / repetitions
        estimated = sum(float(row["estimated_transfers"]) for row in measurements) / repetitions
        difference = (measured - estimated) / estimated * 100 if estimated else 0.0
        elapsed = sum(float(row["elapsed_seconds"]) for row in measurements) / repetitions
        hit_rate = sum(float(row["hit_rate"]) for row in measurements) / repetitions
        summary.append(
            SummaryRow(
                *key,
                repetitions,
                measured,
                estimated,
                difference,
                elapsed,
                hit_rate,
            )
        )
    return summary


def write_summary(path: Path, rows: list[SummaryRow]) -> None:
    """Grava o resumo agregado em CSV."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = list(SummaryRow.__dataclass_fields__)
    with path.open("w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(asdict(row) for row in rows)


def write_markdown(path: Path, rows: list[SummaryRow]) -> None:
    """Grava uma tabela Markdown pronta para apoiar o relatório técnico."""
    lines = [
        "# Resumo dos benchmarks",
        "",
        "As linhas agregam as repetições de cada célula pela média aritmética.",
        "",
        (
            "| Experimento | Operação | Algoritmo | Cenário | Repetições | Medido | "
            "Estimado | Diferença | Tempo (s) | Hit rate |"
        ),
        "|---|---|---|---|---:|---:|---:|---:|---:|---:|",
    ]
    for row in rows:
        lines.append(
            "| "
            f"{row.experiment} | {row.operation} | {row.algorithm} | {row.scenario} | "
            f"{row.repetitions} | {row.measured_transfers:.2f} | "
            f"{row.estimated_transfers:.2f} | {row.difference_percent:+.2f}% | "
            f"{row.elapsed_seconds:.6f} | {row.hit_rate:.2%} |"
        )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _slug(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug or "operation"


def _bar_svg(operation: str, rows: list[SummaryRow]) -> str:
    width = max(760, 180 + len(rows) * 105)
    height = 430
    left = 70
    right = 30
    top = 55
    bottom = 125
    chart_width = width - left - right
    chart_height = height - top - bottom
    maximum = max(
        (max(row.measured_transfers, row.estimated_transfers) for row in rows),
        default=1.0,
    )
    maximum = maximum or 1.0
    group_width = chart_width / max(len(rows), 1)
    bar_width = min(26.0, group_width * 0.3)

    elements = [
        (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
            f'viewBox="0 0 {width} {height}">'
        ),
        '<rect width="100%" height="100%" fill="white"/>',
        (
            f'<text x="{left}" y="28" font-family="sans-serif" font-size="18" '
            f'font-weight="bold">{escape(operation)}</text>'
        ),
        (
            f'<line x1="{left}" y1="{top + chart_height}" x2="{width - right}" '
            f'y2="{top + chart_height}" stroke="black"/>'
        ),
        (f'<line x1="{left}" y1="{top}" x2="{left}" y2="{top + chart_height}" stroke="black"/>'),
    ]

    for step in range(6):
        value = maximum * step / 5
        y = top + chart_height - chart_height * step / 5
        elements.extend(
            [
                (
                    f'<line x1="{left - 4}" y1="{y:.2f}" x2="{width - right}" '
                    f'y2="{y:.2f}" stroke="#dddddd"/>'
                ),
                (
                    f'<text x="{left - 8}" y="{y + 4:.2f}" text-anchor="end" '
                    f'font-family="sans-serif" font-size="10">{value:.0f}</text>'
                ),
            ]
        )

    for index, row in enumerate(rows):
        center = left + group_width * (index + 0.5)
        measured_height = chart_height * row.measured_transfers / maximum
        estimated_height = chart_height * row.estimated_transfers / maximum
        baseline = top + chart_height
        elements.extend(
            [
                (
                    f'<rect x="{center - bar_width - 2:.2f}" '
                    f'y="{baseline - measured_height:.2f}" width="{bar_width:.2f}" '
                    f'height="{measured_height:.2f}" fill="#4c78a8"/>'
                ),
                (
                    f'<rect x="{center + 2:.2f}" y="{baseline - estimated_height:.2f}" '
                    f'width="{bar_width:.2f}" height="{estimated_height:.2f}" '
                    'fill="#f58518"/>'
                ),
                (
                    f'<text x="{center:.2f}" y="{baseline + 18}" text-anchor="middle" '
                    'font-family="sans-serif" font-size="10">'
                    f"{escape(row.algorithm)}</text>"
                ),
                (
                    f'<text x="{center:.2f}" y="{baseline + 32}" text-anchor="middle" '
                    'font-family="sans-serif" font-size="10">cenário '
                    f"{escape(row.scenario)}</text>"
                ),
            ]
        )

    legend_y = height - 38
    elements.extend(
        [
            f'<rect x="{left}" y="{legend_y - 10}" width="12" height="12" fill="#4c78a8"/>',
            (
                f'<text x="{left + 18}" y="{legend_y}" font-family="sans-serif" '
                'font-size="11">medido</text>'
            ),
            f'<rect x="{left + 90}" y="{legend_y - 10}" width="12" height="12" fill="#f58518"/>',
            (
                f'<text x="{left + 108}" y="{legend_y}" font-family="sans-serif" '
                'font-size="11">estimado</text>'
            ),
            "</svg>",
        ]
    )
    return "\n".join(elements) + "\n"


def write_charts(directory: Path, rows: list[SummaryRow]) -> list[Path]:
    """Gera um SVG medido × estimado para cada operação."""
    by_operation: dict[str, list[SummaryRow]] = {}
    for row in rows:
        by_operation.setdefault(row.operation, []).append(row)

    directory.mkdir(parents=True, exist_ok=True)
    generated = []
    for operation, operation_rows in sorted(by_operation.items()):
        path = directory / f"{_slug(operation)}.svg"
        path.write_text(_bar_svg(operation, operation_rows), encoding="utf-8")
        generated.append(path)
    return generated


def analyze(results_dir: Path = Path("results")) -> list[Path]:
    """Analisa os CSVs presentes em results/ e devolve os artefatos gerados."""
    inputs = [
        path for name in ("selection.csv", "join.csv") if (path := results_dir / name).exists()
    ]
    if not inputs:
        raise FileNotFoundError("nenhum CSV de benchmark encontrado em results/")
    summary = summarize(read_results(inputs))
    summary_csv = results_dir / "summary.csv"
    summary_md = results_dir / "summary.md"
    write_summary(summary_csv, summary)
    write_markdown(summary_md, summary)
    charts = write_charts(results_dir / "figures", summary)
    return [summary_csv, summary_md, *charts]


def main() -> None:
    """Executa a análise dos resultados pela linha de comando."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, default=Path("results"))
    args = parser.parse_args()
    for path in analyze(args.results):
        print(path)


if __name__ == "__main__":
    main()
