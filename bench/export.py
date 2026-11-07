"""Grava a base gerada em CSV, um arquivo por tabela, e no arquivo SQLite da referência.

A base versionada em base/ é a da seed 1 com scale 1: `uv run python -m bench.export`.
"""

import argparse
import csv
from pathlib import Path

from bench.generate import generate
from bench.reference import load, to_sql
from bench.schema import TABLES

SEED, SCALE, OUT = 1, 1.0, Path("base")


def write_csv(tables: dict[str, list[tuple]], out: Path) -> None:
    """Grava out/<tabela>.csv com cabeçalho e os valores como o SQLite os guarda."""
    out.mkdir(parents=True, exist_ok=True)
    for name, rows in tables.items():
        # fim de linha \n: o arquivo sai igual no Windows e no macOS
        with open(out / f"{name}.csv", "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f, lineterminator="\n")
            writer.writerow(TABLES[name].names)
            writer.writerows([to_sql(v) for v in row] for row in rows)


def export(seed: int, scale: float, out: Path) -> None:
    """Gera a base e a grava em out/<tabela>.csv e out/base.sqlite."""
    tables = generate(seed, scale)
    write_csv(tables, out)
    db = out / "base.sqlite"
    db.unlink(missing_ok=True)
    load(tables, str(db)).close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--scale", type=float, default=SCALE)
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()
    export(args.seed, args.scale, args.out)
