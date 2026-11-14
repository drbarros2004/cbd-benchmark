"""Base gerada: reprodutível, íntegra e com as seletividades que a matriz pede."""

from pathlib import Path

import pytest

from bench.export import OUT, SCALE, SEED, write_csv
from bench.generate import generate
from bench.reference import load
from bench.schema import TABLES
from minidb.buffer import LRU, Area, BufferPool
from minidb.storage import HeapFile, check_row


@pytest.fixture(scope="module")
def base():
    return generate(SEED, SCALE)


@pytest.fixture(scope="module")
def db(base):
    # a carga já confere chaves primárias e UNIQUE: uma repetição levanta IntegrityError
    return load(base)


def test_same_seed_same_data():
    assert generate(7, 0.01) == generate(7, 0.01)
    assert generate(7, 0.01) != generate(8, 0.01)


@pytest.mark.parametrize(
    ("where", "expected", "tolerance"),
    [
        ("cr > 9", 0.01, 0.003),
        ("cr < 5", 0.5, 0.02),
        # sufixo do DRE uniforme: 2% dos ingressantes de 2025, que são metade dos alunos
        ("dre < 125020000", 0.01, 0.003),
        ("dre < 126000000", 0.5, 0.02),
    ],
)
def test_selectivity(db, where, expected, tolerance):
    (fraction,) = db.execute(
        f"SELECT (SELECT COUNT(*) FROM aluno WHERE {where}) * 1.0 / COUNT(*) FROM aluno"
    ).fetchone()
    assert abs(fraction - expected) <= tolerance


def test_foreign_keys(db):
    assert db.execute("PRAGMA foreign_key_check").fetchall() == []


def test_rows_fit_schema(base):
    for name, rows in base.items():
        for row in rows:
            check_row(TABLES[name], row)


def test_cr_is_weighted_mean(db):
    rows = db.execute(
        """SELECT a.cr, SUM(i.media_final * d.creditos) / SUM(d.creditos)
        FROM aluno a JOIN inscricao i USING (dre) JOIN turma t USING (num_turma)
        JOIN disciplina d USING (cod_disciplina) GROUP BY a.dre"""
    ).fetchall()
    assert rows
    assert all(abs(cr - mean) <= 0.005 + 1e-9 for cr, mean in rows)


@pytest.mark.parametrize(
    ("left", "right", "common"),
    [
        ("curso", "disciplina", {"cod_curso"}),
        ("curso", "aluno", {"cod_curso"}),
        ("aluno", "inscricao", {"dre"}),
        ("aluno", "detalhes_do_aluno", {"cpf"}),
    ],
)
def test_natural_join_columns(left, right, common):
    assert set(TABLES[left].names) & set(TABLES[right].names) == common


def test_versioned_base_is_current(base, tmp_path):
    # quem muda o gerador exporta a base de novo e commita os CSVs junto
    write_csv(base, tmp_path)
    versioned = Path(__file__).parents[2] / OUT
    stale = [
        name
        for name in TABLES
        if (tmp_path / f"{name}.csv").read_text("utf-8")
        != (versioned / f"{name}.csv").read_text("utf-8")
    ]
    assert stale == [], "base/ desatualizada: rode `uv run python -m bench.export`"


def test_heap_block_categories_match_adr(base, tmp_path):
    frames = {Area.DATA: 16, Area.INDEX: 8, Area.CATALOG: 2, Area.WORK: 16}
    pool = BufferPool(tmp_path, 4096, frames, {area: LRU() for area in Area})
    blocks = {}
    for name in ("curso", "disciplina", "turma", "aluno", "inscricao"):
        heap = HeapFile(pool, f"{name}.heap", TABLES[name])
        heap.create()
        for row in base[name]:
            heap.insert(row)
        blocks[name] = heap.data_blocks
        heap.close()

    assert blocks["curso"] <= 16
    assert blocks["disciplina"] <= 16
    assert 16 < blocks["turma"] <= 256
    assert blocks["aluno"] > 256
    assert blocks["inscricao"] > 256
