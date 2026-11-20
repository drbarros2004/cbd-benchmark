"""Estresse: os mesmos cenários no código bruto da IA e no código atual do Monitor.

O código bruto não é copiado para o repositório. Para cada cenário, o script extrai a pasta
minidb/ do commit "Origem: ai-raw" que trouxe a primitiva com `git archive <commit> minidb`
numa pasta temporária, apagada no fim, e roda o cenário num processo que importa esse minidb.
O código atual roda do mesmo jeito, num processo próprio. Para ler o bruto sem rodar nada:
`git show 69a4cbd:minidb/monitor/join.py`.

`uv run python -m bench.stress` grava results/estresse.csv.
"""

import csv
import json
import os
import subprocess
import sys
import tarfile
import tempfile
from io import BytesIO
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SEED, SCALE = 1, 0.5  # aluno com ~450 blocos ainda passa de (M - 1)² = 225: reparticiona
TIMEOUT = 900  # segundos por cenário; o bruto que não termina vira resultado
RAW = {  # primitiva -> commit "Origem: ai-raw" que a trouxe
    "ordenação": "26d74d9",
    "nested-loop e sort-merge": "fed0252",
    "partition-hash": "69a4cbd",
    "seleções": "549affe",
}
# cenário -> (primitiva, M, condição de estresse)
CASES = {
    "hash-reparticiona": ("partition-hash", 16, "construção maior que (M-1)² blocos"),
    "hash-chave-frequente": ("partition-hash", 16, "10 valores de cod_curso na construção"),
    "hash-chaves-iguais": ("partition-hash", 16, "um único valor de cod_curso"),
    "ordenacao-multipassada": ("ordenação", 4, "inscricao com M = 4"),
    "sort-merge-m3": ("nested-loop e sort-merge", 3, "menor área de trabalho possível"),
    "hash-overflow-longo": ("seleções", 16, "4 buckets para todos os alunos"),
    "selecao-bplus": ("seleções", 16, "igualdade sobre a B+ primária"),
}


def tables_for(case: str) -> dict[str, list[tuple]]:
    """A base do cenário; em chaves iguais, todos os alunos ficam no mesmo curso."""
    from bench.generate import generate
    from bench.schema import TABLES

    tables = generate(SEED, SCALE)
    if case == "hash-chaves-iguais":
        at = TABLES["aluno"].names.index("cod_curso")
        course = tables["curso"][0]
        tables["curso"] = [course]
        tables["aluno"] = [(*row[:at], course[0], *row[at + 1 :]) for row in tables["aluno"]]
    return tables


def expected_sql(case: str) -> str:
    """A consulta do cenário no SQLite, na ordem de colunas do Monitor."""
    from bench.experiments import join_sql

    if case == "hash-reparticiona":
        return join_sql("aluno", "inscricao", "dre")
    if case in ("hash-chave-frequente", "hash-chaves-iguais"):
        return join_sql("aluno", "curso", "cod_curso")
    if case == "ordenacao-multipassada":
        return "SELECT * FROM inscricao"
    if case == "sort-merge-m3":
        return join_sql("curso", "aluno", "cod_curso")
    return "SELECT * FROM aluno WHERE dre = (SELECT max(dre) FROM aluno)"


def worker(case: str, disk: str) -> None:
    """Roda um cenário com o minidb que estiver no caminho e imprime o resultado em JSON."""
    import time
    import tracemalloc
    from zlib import crc32

    from bench.reference import to_sql
    from bench.schema import TABLES
    from minidb import monitor  # por módulo: os commits antigos não têm todas as primitivas
    from minidb.buffer import LRU, Area, BufferPool
    from minidb.storage import BPlusFile, HashFile, HeapFile

    _, frames, _ = CASES[case]
    sizes = {Area.DATA: 16, Area.INDEX: 8, Area.CATALOG: 2, Area.WORK: frames}
    pool = BufferPool(Path(disk), 4096, sizes, {area: LRU() for area in Area})
    tables = tables_for(case)

    inputs = []

    def load(cls, table, *args, **kwargs):
        data = cls(pool, f"{table}.{cls.__name__}", TABLES[table], *args, **kwargs)
        data.create()
        for row in tables[table]:
            data.insert(row)  # o heap bruto não tem o escritor em bloco
        inputs.append(data)
        return data

    dre = max(row[0] for row in tables["aluno"])
    if case == "hash-reparticiona":
        fields = ("dre",)
        op = monitor.PartitionHashJoin(
            load(HeapFile, "aluno"), load(HeapFile, "inscricao"), fields, fields
        )
    elif case in ("hash-chave-frequente", "hash-chaves-iguais"):
        fields = ("cod_curso",)
        op = monitor.PartitionHashJoin(
            load(HeapFile, "aluno"), load(HeapFile, "curso"), fields, fields
        )
    elif case == "ordenacao-multipassada":
        op = monitor.ExternalSort(load(HeapFile, "inscricao"), ("dre",))
    elif case == "sort-merge-m3":
        fields = ("cod_curso",)
        op = monitor.SortMergeJoin(load(HeapFile, "curso"), load(HeapFile, "aluno"), fields, fields)
    elif case == "hash-overflow-longo":
        source = load(HashFile, "aluno", ("dre",), unique=True, buckets=4)
        op = monitor.EqualitySelection(source, ("dre",), dre)
    else:
        tree = load(BPlusFile, "aluno", ("dre",), unique=True)
        op = monitor.EqualitySelection(tree, ("dre",), dre)

    pool.force_write()
    pool.clear(Area.DATA, Area.INDEX, Area.WORK)
    start = pool.io_stats()
    tracemalloc.start()
    began = time.perf_counter()
    rows = checksum = 0
    previous, ordered = None, True
    op.open()
    while (row := op.next()) is not None:
        rows += 1
        checksum += crc32(repr(tuple(to_sql(value) for value in row)).encode())
        if case == "ordenacao-multipassada":
            ordered &= previous is None or previous <= row[0]
            previous = row[0]
    op.close()
    pool.force_write()
    peak = tracemalloc.get_traced_memory()[1]
    io = pool.io_stats()
    result = {
        "rows": rows,
        "checksum": checksum,
        # o formato do registro mudou depois dos commits brutos: a entrada pode ter outro tamanho
        "input_blocks": sum(data.data_blocks for data in inputs),
        "ordered": ordered,
        "reads": io.reads - start.reads,
        "writes": io.writes - start.writes,
        "peak_kib": peak // 1024,
        "seconds": round(time.perf_counter() - began, 1),
    }
    print(json.dumps(result))


def run(case: str, tree: Path) -> dict:
    """Roda o cenário num processo com o minidb de tree à frente do caminho."""
    with tempfile.TemporaryDirectory() as disk:
        code = f"from bench.stress import worker; worker({case!r}, {disk!r})"
        env = os.environ | {"PYTHONPATH": f"{tree}{os.pathsep}{REPO}"}
        try:
            done = subprocess.run(
                [sys.executable, "-c", code],
                env=env,
                capture_output=True,
                text=True,
                timeout=TIMEOUT,
                cwd=tree,
            )
        except subprocess.TimeoutExpired:
            return {"error": f"não terminou em {TIMEOUT} s"}
    if done.returncode:
        return {"error": done.stderr.strip().splitlines()[-1]}
    return json.loads(done.stdout.strip().splitlines()[-1])


def raw_tree(commit: str, into: Path) -> Path:
    """Extrai minidb/ do commit em into/<commit>."""
    target = into / commit
    archive = subprocess.run(
        ["git", "archive", commit, "minidb"], cwd=REPO, capture_output=True, check=True
    ).stdout
    with tarfile.open(fileobj=BytesIO(archive)) as tar:
        tar.extractall(target, filter="data")
    return target


def main() -> None:
    from bench.reference import load
    from bench.runner import row_checksum

    rows = []
    with tempfile.TemporaryDirectory() as trees:
        for case, (primitive, frames, condition) in CASES.items():
            reference = load(tables_for(case))
            expected = list(map(row_checksum, reference.execute(expected_sql(case))))
            commit = RAW[primitive]
            for version, tree in (("ai-raw", raw_tree(commit, Path(trees))), ("atual", REPO)):
                result = run(case, tree)
                correct = (
                    "error" not in result
                    and (result["rows"], result["checksum"]) == (len(expected), sum(expected))
                    and result["ordered"]
                )
                rows.append(
                    {
                        "case": case,
                        "condition": condition,
                        "primitive": primitive,
                        "version": version,
                        "commit": commit if version == "ai-raw" else "HEAD",
                        "work_frames": frames,
                        "expected_rows": len(expected),
                        "rows": result.get("rows", ""),
                        "input_blocks": result.get("input_blocks", ""),
                        "correct": correct,
                        "reads": result.get("reads", ""),
                        "writes": result.get("writes", ""),
                        "peak_kib": result.get("peak_kib", ""),
                        "work_area_kib": frames * 4,
                        "seconds": result.get("seconds", ""),
                        "error": result.get("error", ""),
                    }
                )
                print(rows[-1])
    out = REPO / "results" / "estresse.csv"
    out.parent.mkdir(exist_ok=True)
    with out.open("w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
