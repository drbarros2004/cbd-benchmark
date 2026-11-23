"""Gráficos de medido × estimado a partir dos CSVs de results/."""

# `uv run --group plots python -m bench.plots` grava os PNG em results/figuras/ e os recortes
# dos gráficos dos slides em slides/data/graficos.json.

import csv
import json
from collections import defaultdict
from math import ceil, exp
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402
from matplotlib.ticker import FuncFormatter, LogLocator  # noqa: E402

from bench.experiments import CR_ABOVE, CR_BELOW  # noqa: E402
from bench.runner import BASE_FRAMES  # noqa: E402
from minidb.buffer import Area  # noqa: E402

RESULTS = Path("results")
FIGURES = RESULTS / "figuras"
BASE = Path("base")
SLIDE_DATA = Path("slides/data/graficos.json")
SLIDE_TABLES = Path("slides/data/tabelas.json")
# configurações de junção com os termos da proposta: organização primária e índice secundário
CONFIGURATIONS = {
    "a": "sem índice",
    "b-B+": "B+ na mestre",
    "b-hash": "hash na mestre",
    "c-B+": "B+ nas duas",
    "c-hash": "hash nas duas",
    "d-B+": "B+ na mestre + índice secundário",
    "d-hash": "hash na mestre + índice secundário",
    "e": "índice secundário nas duas",
}
# nomes legíveis dos casos de estresse, os mesmos no gráfico e na tabela do apêndice
STRESS_NAMES = {
    "hash-reparticiona": "Hash join que reparticiona",
    "hash-chave-frequente": "Hash join com chave frequente",
    "hash-chaves-iguais": "Hash join com chaves iguais",
    "ordenacao-multipassada": "Ordenação em várias passadas",
    "sort-merge-m3": "Sort-merge com M = 3",
    "hash-overflow-longo": "Hash com overflow longo",
    "selecao-bplus": "Igualdade na árvore B+",
    "nested-loop-chave-nula": "Nested-loop com chave nula",
    "sort-merge-chave-nula": "Sort-merge com chave nula",
    "hash-chave-nula": "Hash join com chave nula",
    "faixa-cr-nulo": "Faixa com CR nulo",
    "igualdade-para-no-registro": "Igualdade que para no registro",
    "ordenacao-cr-nulo": "Ordenação com CR nulo",
    "ordenacao-tamanho-variavel": "Ordenação de tamanho variável",
    "hash-particoes-em-listas": "Hash join com partições em listas",
    "ordenacao-entrada-em-listas": "Ordenação com entrada em listas",
}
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


def expected_overflow(records: int, buckets: int, per_block: float) -> float:
    """Blocos de overflow de um hash uniforme: registros por bucket seguem uma Poisson."""
    mean = records / buckets
    chance, blocks = exp(-mean), 0.0
    for k in range(1, int(mean * 4) + 50):
        chance *= mean / k
        blocks += chance * max(0, ceil((k - per_block) / per_block))
    return blocks * buckets


def slide_data() -> None:
    """Recortes dos CSVs para os gráficos dos slides, um por mensagem."""
    joins = {(r["size"], r["scenario"], r["algorithm"]): r for r in read("juncoes.csv")}
    picks = read("selecoes.csv")
    policy = {(r["operation"], r["policy_data"]): r for r in read("politica.csv")}
    space = {(r["structure"], r["stage"]): r for r in read("ocupacao.csv")}
    stress = {(r["case"], r["version"]): r for r in read("estresse.csv")}

    def join(label, size, scenario, algorithm):
        r = joins[(size, scenario, algorithm)]
        return label, int(r["transfers"]), int(r["estimated_transfers"]), None

    def selection(label, scenario, selectivity=None):
        rows = [
            r
            for r in picks
            if r["scenario"] == scenario
            and (r["operation"] == "faixa") == (selectivity is not None)
            and r.get("selectivity", "") == (selectivity or "")
        ]
        measured = sum(int(r["reads"]) for r in rows) / len(rows)  # igualdade: média das chaves
        return label, round(measured, 1), int(rows[0]["estimated_reads"]), None

    def used(label, structure, stage="carga", series=None):
        return label, int(space[(structure, stage)]["used_blocks"]), None, series

    heap, hashed = space[("aluno.heap", "carga")], space[("aluno.hash.dre", "carga")]
    records = sum(1 for _ in read_base("aluno"))
    buckets = int(hashed["used_blocks"]) - 1 - int(hashed["overflow_blocks"])  # sem o diretório
    per_block = records / int(heap["used_blocks"])
    predicted = round(expected_overflow(records, buckets, per_block))
    by_cr = int(space[("aluno.hash.cr", "carga")]["overflow_blocks"])
    leaves = int(space[("aluno.bplus.dre", "carga")]["level_blocks"].split("/")[-1])
    gg, pg = "grande-grande", "pequena-grande"
    charts = {
        "grande-heaps": [
            join("Nested-loop", gg, "a", "nested-loop"),
            join("Sort-merge", gg, "a", "sort-merge"),
            join("Hash join", gg, "a", "partition-hash"),
        ],
        "pequena-grande": [
            join("Nested-loop", pg, "a", "nested-loop"),
            join("Sort-merge", pg, "a", "sort-merge"),
            join("Hash join", pg, "a", "partition-hash"),
        ],
        "igualdade": [
            selection("Heap, scan", "a"),
            selection("B+ por DRE", "b-B+"),
            selection("Hash por DRE", "b-hash"),
            selection("Heap com índice hash em DRE", "c"),
        ],
        "faixa-1": [
            selection("B+ por CR", "b-B+", "1%"),
            selection("Heap com índice B+ em CR", "c-heap", "1%"),
            selection("Heap, scan", "a", "1%"),
            selection("Hash por CR, scan", "b-hash", "1%"),
        ],
        "faixa-50": [
            selection("B+ por CR", "b-B+", "50%"),
            selection("Heap com índice B+ em CR", "c-heap", "50%"),
            selection("Heap, scan", "a", "50%"),
            selection("Hash por CR, scan", "b-hash", "50%"),
        ],
        "bplus-folhas": [
            used("Heap de Aluno", "aluno.heap"),
            ("Folhas da B+ por DRE", leaves, None, None),
        ],
        "hash-overflow": [
            ("Hash por DRE", int(hashed["overflow_blocks"]), None, "a"),
            ("Hash por DRE", predicted, None, "b"),
            ("Hash por CR", by_cr, None, "a"),
        ],
    }
    out = {
        name: [
            dict(zip(("label", "measured", "estimated", "series"), bar, strict=True))
            for bar in bars
        ]
        for name, bars in charts.items()
    }
    blocks = {(r["structure"], r["stage"]): int(r["used_blocks"]) for r in read("ocupacao.csv")}

    def before_after(case, columns):
        return (
            "antes",
            "depois",
            [
                (label, int(stress[(case, "antes")][c]), int(stress[(case, "depois")][c]))
                for label, c in columns
            ],
        )

    pairs = {
        # o mesmo par de medições lado a lado: antes e depois de uma mudança
        "politica": (
            "LRU",
            "MRU",
            [
                (label, int(policy[(op, "LRU")]["reads"]), int(policy[(op, "MRU")]["reads"]))
                for label, op in (
                    ("Nested-loop", "natural-join"),
                    ("Faixa larga, B+ por DRE", "faixa"),
                )
            ],
        ),
        "organizadas": (
            "sem índice",
            "organizadas por DRE",
            [
                (
                    label,
                    int(joins[(gg, "a", a)]["transfers"]),
                    int(joins[(gg, s, a)]["transfers"]),
                    CONFIGURATIONS[s],
                )
                for label, s, a in (
                    ("Sort-merge", "c-B+", "sort-merge"),
                    ("Hash join", "c-hash", "partition-hash"),
                )
            ],
        ),
        "piora": (
            "sem índice",
            "com B+ ou índice",
            [
                (
                    label,
                    int(joins[(gg, "a", a)]["transfers"]),
                    int(joins[(gg, s, a)]["transfers"]),
                    CONFIGURATIONS[s],
                )
                for label, s, a in (
                    ("Nested-loop", "c-B+", "nested-loop"),
                    ("Sort-merge", "e", "sort-merge"),
                )
            ],
        ),
        "ocupacao": (
            "após a carga",
            "após a manutenção",
            [
                (label, blocks[(name, "carga")], blocks[(name, "manutencao")])
                for label, name in (
                    ("Heap", "aluno.heap"),
                    ("Hash por DRE", "aluno.hash.dre"),
                    ("B+ por DRE", "aluno.bplus.dre"),
                )
            ],
        ),
        "defeito": before_after(
            "hash-particoes-em-listas", (("Leituras", "reads"), ("Gravações", "writes"))
        ),
        "estresse": (
            "antes",
            "depois",
            [
                (
                    label,
                    int(stress[(case, "antes")]["reads"]),
                    int(stress[(case, "depois")]["reads"]),
                )
                for label, case in (
                    (STRESS_NAMES[case], case)
                    for case in ("selecao-bplus", "hash-chave-nula", "hash-overflow-longo")
                )
            ],
        ),
    }
    for name, (left, right, items) in pairs.items():
        out[f"pares-{name}"] = {
            "de": left,
            "para": right,
            # o quarto campo, quando existe, nomeia a configuração da ponta da direita
            "itens": [
                {"label": label, "de": a, "para": b, "nome": rest[0] if rest else None}
                for label, a, b, *rest in items
            ],
        }
    grades = [float(r["cr"]) for r in read_base("aluno") if r["cr"]]
    width = 0.25
    counts = [0] * round(10 / width)
    for grade in grades:
        counts[min(int(grade / width), len(counts) - 1)] += 1  # CR 10 fica na última faixa
    out["cr"] = {
        "largura": width,
        "contagens": counts,
        "abaixo": 100 * sum(g < CR_BELOW for g in grades) / len(grades),
        "acima": 100 * sum(g > CR_ABOVE for g in grades) / len(grades),
    }
    out["mapa-juncoes"] = {
        "configuracoes": list(CONFIGURATIONS.values()),
        "algoritmos": ["Nested-loop", "Sort-merge", "Hash join"],
        "tamanhos": [
            {
                "titulo": title,
                "valores": [
                    [int(joins[(size, scenario, a)]["transfers"]) for a in ALGORITHMS]
                    for scenario in CONFIGURATIONS
                ],
            }
            for size, title in zip(
                SIZES, ("pequena ⋈ pequena", "pequena ⋈ grande", "grande ⋈ grande"), strict=True
            )
        ],
    }
    out["medido-estimado"] = deviation_groups(joins, picks)
    SLIDE_DATA.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    tables = {f"juncoes-{size}": join_table(joins, size) for size in SIZES}
    tables |= {
        "tamanhos": size_table(space),
        "selecoes": selection_table(picks),
        "ocupacao": occupancy_table(read("ocupacao.csv")),
        "estresse": stress_table(read("estresse.csv")),
    }
    SLIDE_TABLES.write_text(
        json.dumps(tables, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
    )


def number(value) -> str:
    """Número no formato brasileiro, com uma casa só quando há fração."""
    text = f"{value:,.1f}" if value % 1 else f"{value:,.0f}"
    return text.replace(",", "_").replace(".", ",").replace("_", ".")


def join_table(joins: dict, size: str) -> dict:
    """Blocos transferidos medidos e, entre parênteses, o custo estimado, por configuração."""
    rows = []
    for scenario, label in CONFIGURATIONS.items():
        label = f"{scenario[0]}: {label}"  # no apêndice a letra da proposta continua visível
        cells = [joins[(size, scenario, algorithm)] for algorithm in ALGORITHMS]
        rows.append(
            [label]
            + [
                f"{number(int(r['transfers']))} ({number(int(r['estimated_transfers']))})"
                for r in cells
            ]
        )
    return {"columns": ["Configuração", "Nested-loop", "Sort-merge", "Hash join"], "rows": rows}


def selection_table(picks: list[dict]) -> dict:
    """Leituras medidas e, entre parênteses, estimadas, por caminho de acesso."""

    def reads(scenario: str, selectivity: str = "") -> str:
        rows = [
            r
            for r in picks
            if r["scenario"] == scenario and r.get("selectivity", "") == selectivity
        ]
        measured = round(sum(int(r["reads"]) for r in rows) / len(rows), 1)  # média das chaves
        return f"{number(measured)} ({number(int(rows[0]['estimated_reads']))})"

    # os nomes dos slides: a igualdade é em DRE, e a faixa, em CR
    paths = (
        ("Heap, scan", "a", "a"),
        ("B+ por DRE", "b-B+", None),
        ("Hash por DRE", "b-hash", None),
        ("Heap com índice hash em DRE", "c", None),
        ("B+ por CR", None, "b-B+"),
        ("Hash por CR, scan", None, "b-hash"),
        ("Heap com índice B+ em CR", None, "c-heap"),
        ("B+ por DRE com índice em CR", None, "c-B+"),
        ("Hash por DRE com índice em CR", None, "c-hash"),
    )
    return {
        "columns": [
            "Caminho de acesso",
            "Igualdade em DRE, média de 10 chaves",
            "Faixa em CR, 1%",
            "Faixa em CR, 50%",
        ],
        "rows": [
            [
                label,
                reads(equal) if equal else "—",
                reads(ranged, "1%") if ranged else "—",
                reads(ranged, "50%") if ranged else "—",
            ]
            for label, equal, ranged in paths
        ],
    }


def occupancy_table(rows: list[dict]) -> dict:
    """Blocos usados das estruturas de Aluno antes e depois da manutenção, com o overflow."""
    by = {(r["structure"], r["stage"]): r for r in rows}
    # as estruturas por curso só servem às junções com Curso e ficam fora
    names = [
        r["structure"]
        for r in rows
        if r["stage"] == "manutencao" and "cod_curso" not in r["structure"]
    ]

    def cell(name: str, stage: str) -> str:
        r = by[(name, stage)]
        overflow = int(r["overflow_blocks"])
        extra = f" ({number(overflow)} de overflow)" if overflow else ""
        return number(int(r["used_blocks"])) + extra

    return {
        "columns": ["Estrutura", "Após a carga", "Após a manutenção"],
        "rows": [
            [structure_label(name), cell(name, "carga"), cell(name, "manutencao")] for name in names
        ],
    }


def size_table(space: dict) -> dict:
    """Registros e blocos de cada tabela em heap, com a categoria pelo M da área de trabalho."""
    rows = []
    for table, label in (
        ("curso", "Curso"),
        ("disciplina", "Disciplina"),
        ("aluno", "Aluno"),
        ("inscricao", "Inscrição"),
    ):
        records = len(read_base(table))
        blocks = int(space[(f"{table}.heap", "carga")]["used_blocks"])
        category = "pequena" if blocks <= BASE_FRAMES[Area.WORK] else "grande"
        rows.append(
            [label, number(records), number(blocks), number(round(records / blocks)), category]
        )
    return {
        "columns": ["Tabela", "Registros", "Blocos", "Registros por bloco", "Categoria"],
        "rows": rows,
    }


def deviation_groups(joins: dict, picks: list[dict]) -> dict:
    """Medido × estimado das junções e das faixas, agrupado pela causa da diferença."""
    # um exemplo por causa, o mesmo que a fala usa
    examples = {
        ("pequena-grande", "e", "sort-merge"),
        ("pequena-grande", "b-hash", "nested-loop"),
        ("50%", "c-B+", "faixa"),
    }
    points = [
        (int(r["transfers"]), int(r["estimated_transfers"]), algorithm, scenario, size)
        for (size, scenario, algorithm), r in joins.items()
    ] + [
        (int(r["reads"]), int(r["estimated_reads"]), "faixa", r["scenario"], r["selectivity"])
        for r in picks
        if r["operation"] == "faixa"
    ]

    def group(measured, estimated, algorithm, scenario) -> str:
        if abs(measured - estimated) <= 0.05 * estimated:
            return "perto"
        if algorithm == "sort-merge" and scenario in ("d-B+", "d-hash", "e"):
            return "indice"
        if algorithm == "faixa" and scenario == "c-B+":
            return "arvore"
        return "hash" if "hash" in scenario else "outras"

    return {
        "pontos": [
            {
                "medido": m,
                "estimado": e,
                "grupo": group(m, e, a, s),
                "exemplo": (size, s, a) in examples,
            }
            for m, e, a, s, size in points
        ]
    }


def structure_label(name: str) -> str:
    """Nome legível: aluno.bplus.dre.idx.cr vira "B+ por DRE, índice em CR"."""
    fields = {"dre": "DRE", "cr": "CR", "cod_curso": "curso"}
    _, organization, *rest = name.split(".")
    label = {"heap": "Heap", "bplus": "B+", "hash": "Hash"}[organization]
    if rest and rest[0] != "idx":
        label += f" por {fields[rest.pop(0)]}"
    if rest:
        label += f", índice em {fields[rest[1]]}"
    return label


def stress_table(rows: list[dict]) -> dict:
    """Leituras e corretude de cada caso de estresse, antes e depois da correção."""
    by = {(r["case"], r["version"]): r for r in rows}

    def cell(r: dict) -> str:
        if r["reads"] == "":
            return "falhou"
        return number(int(r["reads"])) + ("" if r["correct"] == "True" else ", incorreto")

    cases = list(dict.fromkeys(r["case"] for r in rows))
    return {
        "columns": ["Caso", "Condição", "Antes", "Depois"],
        "rows": [
            [
                STRESS_NAMES[case],
                by[(case, "antes")]["condition"],
                cell(by[(case, "antes")]),
                cell(by[(case, "depois")]),
            ]
            for case in cases
        ],
    }


def read_base(table: str) -> list[dict]:
    with (BASE / f"{table}.csv").open(encoding="utf-8") as source:
        return list(csv.DictReader(source))


def main() -> None:
    FIGURES.mkdir(parents=True, exist_ok=True)
    slide_data()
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
