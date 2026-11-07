"""Grava a base gerada em CSV, um arquivo por tabela, e no arquivo SQLite da referência."""

import argparse
import csv
from pathlib import Path

from bench.generate import generate
from bench.reference import load, to_sql
from bench.schema import TABLES


def export(seed: int, scale: float, out: Path) -> None:
    """Gera a base e a grava em out/<tabela>.csv e out/base.sqlite."""
    tables = generate(seed, scale)
    out.mkdir(parents=True, exist_ok=True)
    for name, rows in tables.items():
        with open(out / f"{name}.csv", "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(TABLES[name].names)
            writer.writerows([to_sql(v) for v in row] for row in rows)
    db = out / "base.sqlite"
    db.unlink(missing_ok=True)
    load(tables, str(db)).close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--scale", type=float, default=1.0)
    parser.add_argument("--out", type=Path, default=Path("data"))
    args = parser.parse_args()
    export(args.seed, args.scale, args.out)
