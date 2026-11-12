"""Executa as matrizes da bancada e grava os CSVs em results/."""

import argparse
from pathlib import Path

from bench.join_experiment import run_join_experiment
from bench.selection_experiment import run_selection_experiment

SEED = 1
SCALE = 1.0
OUT = Path("results")
WORKSPACE = Path("data") / "bench"


def run_benchmarks(
    experiment: str,
    *,
    seed: int,
    scale: float,
    out: Path,
    workspace: Path,
    min_repetitions: int,
    max_repetitions: int,
    tolerance: float,
) -> list[Path]:
    """Executa as matrizes pedidas e devolve os CSVs produzidos."""
    if scale <= 0:
        raise ValueError("scale deve ser positivo")
    out.mkdir(parents=True, exist_ok=True)
    generated = []
    common = {
        "seed": seed,
        "scale": scale,
        "min_repetitions": min_repetitions,
        "max_repetitions": max_repetitions,
        "tolerance": tolerance,
    }
    if experiment in {"selection", "all"}:
        path = out / "selection.csv"
        run_selection_experiment(workspace / "selection", path, **common)
        generated.append(path)
    if experiment in {"join", "all"}:
        path = out / "join.csv"
        run_join_experiment(workspace / "join", path, **common)
        generated.append(path)
    return generated


def main() -> None:
    """Lê os argumentos da linha de comando e executa a bancada."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "experiment", choices=("selection", "join", "all"), nargs="?", default="all"
    )
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--scale", type=float, default=SCALE)
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--workspace", type=Path, default=WORKSPACE)
    parser.add_argument("--min-repetitions", type=int, default=3)
    parser.add_argument("--max-repetitions", type=int, default=10)
    parser.add_argument("--tolerance", type=float, default=0.05)
    args = parser.parse_args()
    generated = run_benchmarks(
        args.experiment,
        seed=args.seed,
        scale=args.scale,
        out=args.out,
        workspace=args.workspace,
        min_repetitions=args.min_repetitions,
        max_repetitions=args.max_repetitions,
        tolerance=args.tolerance,
    )
    for path in generated:
        print(path)


if __name__ == "__main__":
    main()
