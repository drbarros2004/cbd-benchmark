"""Gráficos de medido × estimado a partir dos CSVs de results/."""

# `uv run --group plots python -m bench.plots` grava os PNG em results/figuras/.

import csv
from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402
from matplotlib.ticker import FuncFormatter, LogLocator  # noqa: E402

RESULTS = Path("results")
FIGURES = RESULTS / "figuras"
SERIES = ("#2a78d6", "#eb6834", "#1baf7a", "#eda100")  # paleta validada para daltonismo
INK, MUTED = "#1f1f1e", "#8a8986"
ALGORITHMS = ("nested-loop", "sort-merge", "partition-hash")
SIZES = ("pequena-pequena", "pequena-grande", "grande-grande")


def read(name: str) -> list[dict]:
    with (RESULTS / name).open(encoding="utf-8") as source:
        return list(csv.DictReader(source))


def style(ax, title: str, ylabel: str) -> None:
    ax.set_title(title, loc="left", fontsize=10, color=INK)
    ax.set_ylabel(ylabel, fontsize=9, color=INK)
    ax.tick_params(colors=INK, labelsize=8)
    ax.grid(axis="y", color="#e6e5e0", linewidth=0.6)
    plain = FuncFormatter(lambda value, _: f"{value:,.0f}".replace(",", "."))
    ax.yaxis.set_major_formatter(plain)
    ax.yaxis.set_minor_formatter(FuncFormatter(lambda *_: ""))
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)


def swatches(names) -> list[Patch]:
    """Amostras de cor da legenda, uma por série, mesmo para a série sem barra."""
    return [Patch(color=SERIES[j], label=name) for j, name in enumerate(names)]


def bars(ax, groups, series, measured, estimated) -> None:
    """Barras do medido por grupo e série, com um traço no estimado."""
    width = 0.8 / len(series)
    for j, name in enumerate(series):
        for i, group in enumerate(groups):
            x = i - 0.4 + width * (j + 0.5)
            value = measured.get((group, name))
            if value is None:
                continue
            ax.bar(x, value, width * 0.9, color=SERIES[j])
            ax.hlines(estimated[(group, name)], x - width / 2, x + width / 2, color=INK, lw=1.5)
    ax.set_xticks(range(len(groups)), groups, fontsize=8)
    ax.set_yscale("log")
    ax.yaxis.set_major_locator(LogLocator(subs=(1, 2, 5)))
    ax.legend(
        handles=[*swatches(series), Line2D([], [], color=INK, lw=1.5, label="estimado")],
        fontsize=8,
        frameon=False,
        loc="upper left",
        bbox_to_anchor=(1, 1),
    )


def joins() -> None:
    rows = read("juncoes.csv")
    fig, axes = plt.subplots(3, 1, figsize=(9, 10), constrained_layout=True)
    for ax, size in zip(axes, SIZES, strict=True):
        chosen = [r for r in rows if r["size"] == size]
        scenarios = list(dict.fromkeys(r["scenario"] for r in chosen))
        measured = {(r["scenario"], r["algorithm"]): int(r["transfers"]) for r in chosen}
        estimated = {(r["scenario"], r["algorithm"]): int(r["estimated_transfers"]) for r in chosen}
        bars(ax, scenarios, ALGORITHMS, measured, estimated)
        style(ax, f"Junção {size}: blocos transferidos", "transferências (log)")
    fig.savefig(FIGURES / "juncoes.png", dpi=150)


def selections() -> None:
    rows = read("selecoes.csv")
    fig, (left, right) = plt.subplots(1, 2, figsize=(10, 4), constrained_layout=True)
    equality = [r for r in rows if r["operation"] == "igualdade"]
    scenarios = list(dict.fromkeys(r["scenario"] for r in equality))
    mean = defaultdict(list)
    for r in equality:
        mean[r["scenario"]].append(int(r["reads"]))
    measured = {(s, "medido"): sum(v) / len(v) for s, v in mean.items()}
    estimated = {(r["scenario"], "medido"): int(r["estimated_reads"]) for r in equality}
    bars(left, scenarios, ("medido",), measured, estimated)
    style(left, "Igualdade em dre (média de 10 chaves)", "leituras (log)")
    ranged = [r for r in rows if r["operation"] == "faixa"]
    scenarios = list(dict.fromkeys(r["scenario"] for r in ranged))
    measured = {(r["scenario"], r["selectivity"]): int(r["reads"]) for r in ranged}
    estimated = {(r["scenario"], r["selectivity"]): int(r["estimated_reads"]) for r in ranged}
    bars(right, scenarios, ("1%", "50%"), measured, estimated)
    style(right, "Faixa em cr", "leituras (log)")
    fig.savefig(FIGURES / "selecoes.png", dpi=150)


def policy() -> None:
    rows = read("politica.csv")
    fig, ax = plt.subplots(figsize=(6, 3.5), constrained_layout=True)
    groups = ["nested-loop aluno ⋈ inscricao", "faixa 50% por índice sobre B+"]
    measured = {}
    for r in rows:
        group = groups[0] if r["operation"] == "natural-join" else groups[1]
        measured[(group, r["policy_data"])] = int(r["reads"])
    width = 0.4
    for j, name in enumerate(("LRU", "MRU")):
        for i, group in enumerate(groups):
            value = measured[(group, name)]
            ax.bar(
                i - 0.2 + width * j, value, width * 0.9, color=SERIES[j], label=None if i else name
            )
            ax.annotate(
                f"{value:,}".replace(",", "."),
                (i - 0.2 + width * j, value),
                ha="center",
                va="bottom",
                fontsize=8,
                color=INK,
            )
    ax.set_xticks(range(len(groups)), groups, fontsize=8)
    ax.legend(fontsize=8, frameon=False)
    style(ax, "Política da área de dados", "leituras")
    fig.savefig(FIGURES / "politica.png", dpi=150)


def occupancy() -> None:
    rows = [r for r in read("ocupacao.csv") if r["structure"].startswith("aluno.")]
    maintained = {r["structure"] for r in rows if r["stage"] == "manutencao"}
    structures = [s for s in dict.fromkeys(r["structure"] for r in rows) if s in maintained]
    by = {(r["structure"], r["stage"]): r for r in rows}
    fig, ax = plt.subplots(figsize=(10, 4), constrained_layout=True)
    width = 0.4
    for j, stage in enumerate(("carga", "manutencao")):
        for i, name in enumerate(structures):
            r = by[(name, stage)]
            x = i - 0.2 + width * j
            used, free = int(r["used_blocks"]), int(r["free_blocks"])
            overflow = int(r["overflow_blocks"])
            ax.bar(x, used - overflow, width * 0.9, color=SERIES[j], label=None if i else stage)
            ax.bar(
                x,
                overflow,
                width * 0.9,
                bottom=used - overflow,
                color=SERIES[j],
                hatch="////",
                edgecolor="white",
                label=None if i or j else "overflow",
            )
            ax.bar(
                x,
                free,
                width * 0.9,
                bottom=used,
                color="none",
                edgecolor=MUTED,
                label=None if i or j else "livres",
            )
    ax.set_xticks(
        range(len(structures)),
        [s.removeprefix("aluno.") for s in structures],
        fontsize=8,
        rotation=30,
        ha="right",
    )
    ax.legend(fontsize=8, frameon=False, ncols=4)
    style(ax, "Ocupação das estruturas de aluno antes e depois da manutenção", "blocos")
    fig.savefig(FIGURES / "ocupacao.png", dpi=150)


def stress() -> None:
    rows = read("estresse.csv")
    cases = list(dict.fromkeys(r["case"] for r in rows))
    fig, ax = plt.subplots(figsize=(12, 4.5), constrained_layout=True)
    width = 0.4
    for j, version in enumerate(("antes", "depois")):
        for i, case in enumerate(cases):
            r = next(r for r in rows if r["case"] == case and r["version"] == version)
            x = i - 0.2 + width * j
            if r["reads"] == "":
                # sem medida: o texto fica no pé do eixo, que no log não chega a zero
                ax.text(
                    x,
                    0.02,
                    "falhou",
                    transform=ax.get_xaxis_transform(),
                    rotation=90,
                    ha="center",
                    va="bottom",
                    fontsize=8,
                    color=INK,
                )
                continue
            ax.bar(x, int(r["reads"]), width * 0.9, color=SERIES[j])
            if r["correct"] != "True":
                ax.annotate(
                    "incorreto",
                    (x, int(r["reads"])),
                    ha="center",
                    va="bottom",
                    fontsize=8,
                    color=INK,
                )
    ax.set_xticks(range(len(cases)), cases, fontsize=7, rotation=30, ha="right")
    ax.set_yscale("log")
    ax.yaxis.set_major_locator(LogLocator(subs=(1, 2, 5)))
    ax.legend(handles=swatches(("antes", "depois")), fontsize=8, frameon=False)
    style(ax, "Estresse: antes × depois de cada correção", "leituras (log)")
    fig.savefig(FIGURES / "estresse.png", dpi=150)


def main() -> None:
    FIGURES.mkdir(parents=True, exist_ok=True)
    for name, plot in (
        ("juncoes.csv", joins),
        ("selecoes.csv", selections),
        ("politica.csv", policy),
        ("ocupacao.csv", occupancy),
        ("estresse.csv", stress),
    ):
        if (RESULTS / name).exists():
            plot()


if __name__ == "__main__":
    main()
