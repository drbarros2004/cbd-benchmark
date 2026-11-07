"""Base gerada: reprodutível, íntegra e com as seletividades que a matriz pede."""

import pytest

from bench.generate import generate
from bench.reference import load
from bench.schema import TABLES
from minidb.storage import check_row


@pytest.fixture(scope="module")
def base():
    return generate(seed=1, scale=1)


@pytest.fixture(scope="module")
def db(base):
    # a carga já confere chaves primárias e UNIQUE: uma repetição levanta IntegrityError
    return load(base)


def test_same_seed_same_data():
    assert generate(7, 0.01) == generate(7, 0.01)
    assert generate(7, 0.01) != generate(8, 0.01)


@pytest.mark.parametrize(
    ("where", "expected", "tolerance"),
    [("cr > 9", 0.01, 0.003), ("cr < 5", 0.5, 0.02), ("dre < 126000000", 0.5, 0.02)],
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
