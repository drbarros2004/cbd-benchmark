"""Estresse: cada caso no código de antes e no de depois de uma correção do Monitor."""

# O código antigo não é copiado para o repositório: cada versão é a pasta minidb/ do commit,
# extraída com `git archive <commit> minidb` numa pasta temporária e importada por um processo
# próprio. Para ler uma versão sem rodar nada: `git show 69a4cbd:minidb/monitor/join.py`.
# `uv run python -m bench.stress` grava results/estresse.csv.

import csv
import json
import os
import re
import subprocess
import sys
import tarfile
import tempfile
from io import BytesIO
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SEED = 1
TIMEOUT = 900  # segundos por caso; a versão que não termina vira resultado
CURRENT = "HEAD"  # a árvore de trabalho, sem extrair commit
NULL_CR = 10  # um aluno em cada 10 sem CR nos casos de NULL
SAMPLE = 500  # requisições ao pool, ou linhas da saída, entre duas amostras da memória
# a memória que conta é a dos registros que o Monitor e o armazenamento guardam fora do pool;
# held_kib mede objetos Python, várias vezes maiores que os bytes do bloco, e inclui tuplas já
# soltas que o Python guarda para reuso: compara antes e depois, não a área de trabalho
HELD = re.compile(r"minidb[\\/](monitor|storage)[\\/]")

# caso -> (primitiva, M, escala da base, condição, versão antes, versão depois); nos primeiros,
# o código bruto da IA contra o atual; nos demais, o commit anterior a uma correção contra ela
CASES = {
    "hash-reparticiona": (
        "partition-hash",
        16,
        0.5,
        "construção maior que (M-1)² blocos",
        "69a4cbd",
        CURRENT,
    ),
    "hash-chave-frequente": (
        "partition-hash",
        16,
        0.5,
        "10 valores de cod_curso na construção",
        "69a4cbd",
        CURRENT,
    ),
    "hash-chaves-iguais": (
        "partition-hash",
        16,
        0.5,
        "um único valor de cod_curso",
        "69a4cbd",
        CURRENT,
    ),
    "ordenacao-multipassada": ("ordenação", 4, 0.5, "inscricao com M = 4", "26d74d9", CURRENT),
    "sort-merge-m3": ("sort-merge", 3, 0.5, "menor área de trabalho possível", "fed0252", CURRENT),
    "hash-overflow-longo": (
        "seleção",
        16,
        0.5,
        "4 buckets para todos os alunos",
        "549affe",
        CURRENT,
    ),
    "selecao-bplus": ("seleção", 16, 0.5, "igualdade sobre a B+ primária", "549affe", CURRENT),
    "nested-loop-chave-nula": (
        "nested-loop",
        16,
        0.05,
        "orientador NULL nos dois lados",
        "9b7f1ba^",
        "9b7f1ba",
    ),
    "sort-merge-chave-nula": (
        "sort-merge",
        16,
        0.05,
        "orientador NULL na detalhe",
        "9b7f1ba^",
        "9b7f1ba",
    ),
    "hash-chave-nula": (
        "partition-hash",
        16,
        0.05,
        "orientador NULL nos dois lados",
        "d7fbf6b^",
        "d7fbf6b",
    ),
    "faixa-cr-nulo": ("seleção", 16, 0.5, "CR NULL em 10% dos alunos", "ce6a089^", "ce6a089"),
    "igualdade-para-no-registro": (
        "seleção",
        16,
        0.5,
        "DRE no meio do heap, sem índice",
        "0873e6e^",
        "0873e6e",
    ),
    "ordenacao-cr-nulo": ("ordenação", 16, 0.5, "CR NULL em 10% dos alunos", "290b1ed^", "290b1ed"),
    "ordenacao-tamanho-variavel": (
        "ordenação",
        4,
        0.5,
        "aluno por nome, registros de tamanho variável",
        "253e7cd^",
        "253e7cd",
    ),
    "hash-particoes-em-listas": (
        "partition-hash",
        16,
        0.5,
        "turma com inscricao, M = 16",
        "1ae47ae^",
        "1ae47ae",
    ),
    "ordenacao-entrada-em-listas": (
        "ordenação",
        4,
        0.5,
        "inscricao com M = 4",
        "17e52c2^",
        "17e52c2",
    ),
}
# campo de ordenação dos casos de ordenação, conferido na saída
SORT_KEYS = {
    "ordenacao-multipassada": ("inscricao", "dre"),
    "ordenacao-entrada-em-listas": ("inscricao", "dre"),
    "ordenacao-cr-nulo": ("aluno", "cr"),
    "ordenacao-tamanho-variavel": ("aluno", "nome"),
}


def tables_for(case: str) -> dict[str, list[tuple]]:
    """A base do caso: um curso só em chaves iguais e CR NULL nos casos de NULL."""
    from bench.generate import generate
    from bench.schema import TABLES

    tables = generate(SEED, CASES[case][2])
    names = TABLES["aluno"].names
    if case == "hash-chaves-iguais":
        at = names.index("cod_curso")
        course = tables["curso"][0]
        tables["curso"] = [course]
        tables["aluno"] = [(*row[:at], course[0], *row[at + 1 :]) for row in tables["aluno"]]
    if case in ("faixa-cr-nulo", "ordenacao-cr-nulo"):
        at = names.index("cr")
        tables["aluno"] = [
            (*row[:at], None, *row[at + 1 :]) if i % NULL_CR == 0 else row
            for i, row in enumerate(tables["aluno"])
        ]
    return tables


def middle_dre(tables: dict[str, list[tuple]]) -> int:
    """DRE do aluno no meio da ordem de carga, que é a ordem física do heap."""
    return tables["aluno"][len(tables["aluno"]) // 2][0]


def expected_sql(case: str, tables: dict[str, list[tuple]]) -> str:
    """A consulta do caso no SQLite, na ordem de colunas do Monitor."""
    from bench.experiments import join_sql

    orientador = join_sql("aluno", "aluno", "siape_orientador")
    largest = "SELECT * FROM aluno WHERE dre = (SELECT max(dre) FROM aluno)"
    return {
        "hash-reparticiona": join_sql("aluno", "inscricao", "dre"),
        "hash-chave-frequente": join_sql("aluno", "curso", "cod_curso"),
        "hash-chaves-iguais": join_sql("aluno", "curso", "cod_curso"),
        "ordenacao-multipassada": "SELECT * FROM inscricao",
        "sort-merge-m3": join_sql("curso", "aluno", "cod_curso"),
        "hash-overflow-longo": largest,
        "selecao-bplus": largest,
        "nested-loop-chave-nula": orientador,
        "sort-merge-chave-nula": (
            "SELECT p.*, a.* FROM professor p JOIN aluno a ON p.siape = a.siape_orientador"
        ),
        "hash-chave-nula": orientador,
        "faixa-cr-nulo": "SELECT * FROM aluno WHERE cr <= 5",
        "igualdade-para-no-registro": f"SELECT * FROM aluno WHERE dre = {middle_dre(tables)}",
        "ordenacao-cr-nulo": "SELECT * FROM aluno",
        "ordenacao-tamanho-variavel": "SELECT * FROM aluno",
        "hash-particoes-em-listas": join_sql("turma", "inscricao", "num_turma"),
        "ordenacao-entrada-em-listas": "SELECT * FROM inscricao",
    }[case]


def worker(case: str, disk: str) -> None:
    """Roda um caso com o minidb que estiver no caminho e imprime o resultado em JSON."""
    import time
    import tracemalloc
    from itertools import count
    from zlib import crc32

    from bench.reference import to_sql
    from bench.schema import TABLES
    from minidb import monitor  # por módulo: os commits antigos não têm todas as primitivas
    from minidb.buffer import LRU, Area, BufferPool
    from minidb.storage import BPlusFile, HashFile, HeapFile

    _, frames, *_ = CASES[case]
    sizes = {Area.DATA: 16, Area.INDEX: 8, Area.CATALOG: 2, Area.WORK: frames}
    pool = BufferPool(Path(disk), 4096, sizes, {area: LRU() for area in Area})
    tables = tables_for(case)

    inputs = []

    def load(cls, table, *args, copy="", **kwargs):
        data = cls(pool, f"{table}.{cls.__name__}{copy}", TABLES[table], *args, **kwargs)
        data.create()
        for row in tables[table]:
            data.insert(row)  # o heap antigo não tem o escritor em bloco
        inputs.append(data)
        return data

    dre = max(row[0] for row in tables["aluno"])
    orientador = ("siape_orientador",)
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
    elif case in SORT_KEYS:
        table, field = SORT_KEYS[case]
        op = monitor.ExternalSort(load(HeapFile, table), (field,))
    elif case == "sort-merge-m3":
        fields = ("cod_curso",)
        op = monitor.SortMergeJoin(load(HeapFile, "curso"), load(HeapFile, "aluno"), fields, fields)
    elif case == "hash-overflow-longo":
        source = load(HashFile, "aluno", ("dre",), unique=True, buckets=4)
        op = monitor.EqualitySelection(source, ("dre",), dre)
    elif case == "selecao-bplus":
        tree = load(BPlusFile, "aluno", ("dre",), unique=True)
        op = monitor.EqualitySelection(tree, ("dre",), dre)
    elif case == "nested-loop-chave-nula":
        # duas cópias: dois scans do mesmo arquivo dividiriam o cursor
        outer, inner = load(HeapFile, "aluno"), load(HeapFile, "aluno", copy="2")
        op = monitor.BlockNestedLoopJoin(outer, inner, orientador, orientador)
    elif case == "hash-chave-nula":
        build, probe = load(HeapFile, "aluno"), load(HeapFile, "aluno", copy="2")
        op = monitor.PartitionHashJoin(build, probe, orientador, orientador)
    elif case == "sort-merge-chave-nula":
        professor, aluno = load(HeapFile, "professor"), load(HeapFile, "aluno")
        op = monitor.SortMergeJoin(professor, aluno, ("siape",), orientador)
    elif case == "faixa-cr-nulo":
        op = monitor.RangeSelection(load(HeapFile, "aluno"), ("cr",), None, 5.0)
    elif case == "igualdade-para-no-registro":
        op = monitor.EqualitySelection(load(HeapFile, "aluno"), ("dre",), middle_dre(tables))
    else:
        fields = ("num_turma",)
        op = monitor.PartitionHashJoin(
            load(HeapFile, "turma"), load(HeapFile, "inscricao"), fields, fields
        )

    held = 0
    requests = count()
    page = BufferPool.page

    def sample() -> None:
        # a memória dos registros guardados pelo Monitor e pelo armazenamento neste instante
        nonlocal held
        stats = tracemalloc.take_snapshot().statistics("filename")
        held = max(held, sum(s.size for s in stats if HELD.search(s.traceback[0].filename)))

    def sampled_page(self, *args, **kwargs):
        if next(requests) % SAMPLE == SAMPLE - 1:
            sample()
        return page(self, *args, **kwargs)

    pool.force_write()
    pool.clear(Area.DATA, Area.INDEX, Area.WORK)
    start = pool.io_stats()
    tracemalloc.start()
    BufferPool.page = sampled_page
    began = time.perf_counter()
    rows = checksum = 0
    sort_at = None
    if case in SORT_KEYS:
        sort_at = TABLES[SORT_KEYS[case][0]].names.index(SORT_KEYS[case][1])
    previous, ordered = None, True
    op.open()
    sample()  # a fase bloqueante terminou com as estruturas da fase seguinte montadas
    while (row := op.next()) is not None:
        rows += 1
        if rows % SAMPLE == 0:
            sample()
        checksum += crc32(repr(tuple(to_sql(value) for value in row)).encode())
        if sort_at is not None:
            key = (row[sort_at] is not None, row[sort_at])
            ordered &= previous is None or previous <= key
            previous = key
    op.close()
    BufferPool.page = page
    pool.force_write()
    io = pool.io_stats()
    result = {
        "rows": rows,
        "checksum": checksum,
        # o formato do registro mudou depois dos commits brutos: a entrada pode ter outro tamanho
        "input_blocks": sum(data.data_blocks for data in inputs),
        "ordered": ordered,
        "reads": io.reads - start.reads,
        "writes": io.writes - start.writes,
        "held_kib": held // 1024,
        "seconds": round(time.perf_counter() - began, 1),
    }
    print(json.dumps(result))


def run(case: str, tree: Path) -> dict:
    """Roda o caso num processo com o minidb de tree à frente do caminho."""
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
        return {"error": (done.stderr.strip().splitlines() or ["erro sem mensagem"])[-1]}
    return json.loads(done.stdout.strip().splitlines()[-1])


def tree_of(commit: str, into: Path) -> Path:
    """A árvore atual, ou minidb/ do commit extraído em into."""
    if commit == CURRENT:
        return REPO
    target = into / commit.replace("^", "-pai")
    archive = subprocess.run(
        ["git", "archive", commit, "minidb"], cwd=REPO, capture_output=True, check=True
    ).stdout
    with tarfile.open(fileobj=BytesIO(archive)) as tar:
        tar.extractall(target, filter="data")
    return target


def measure_case(case: str, trees: Path) -> list[dict]:
    """As duas versões de um caso, conferidas contra o SQLite, como linhas do CSV."""
    from bench.reference import load
    from bench.runner import row_checksum

    primitive, frames, scale, condition, *versions = CASES[case]
    tables = tables_for(case)
    reference = load(tables)
    expected = list(map(row_checksum, reference.execute(expected_sql(case, tables))))
    rows = []
    for version, commit in zip(("antes", "depois"), versions, strict=True):
        result = run(case, tree_of(commit, trees))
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
                "commit": commit,
                "scale": scale,
                "work_frames": frames,
                "expected_rows": len(expected),
                "rows": result.get("rows", ""),
                "input_blocks": result.get("input_blocks", ""),
                "correct": correct,
                "reads": result.get("reads", ""),
                "writes": result.get("writes", ""),
                "held_kib": result.get("held_kib", ""),
                "work_area_kib": frames * 4,
                "seconds": result.get("seconds", ""),
                "error": result.get("error", ""),
            }
        )
        print(ascii(rows[-1]))
    return rows


def write(rows: list[dict]) -> None:
    """Grava results/estresse.csv."""
    out = REPO / "results" / "estresse.csv"
    out.parent.mkdir(exist_ok=True)
    with out.open("w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    with tempfile.TemporaryDirectory() as trees:
        write([row for case in CASES for row in measure_case(case, Path(trees))])


if __name__ == "__main__":
    main()
