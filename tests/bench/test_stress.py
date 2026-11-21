"""Teste do estresse: as duas versões de um caso rodam do git e são conferidas com o SQLite."""

import subprocess

import pytest

from bench import stress


def _needs(commit: str) -> None:
    found = subprocess.run(["git", "cat-file", "-e", commit], cwd=stress.REPO).returncode == 0
    if not found:
        pytest.skip(f"histórico sem o commit {commit}")


def test_version_before_a_fix_fails_and_the_fix_passes(tmp_path):
    # antes do 9b7f1ba, o sort-merge compara NULL com valores e quebra
    _needs("9b7f1ba^")
    before, after = stress.measure_case("sort-merge-chave-nula", tmp_path)
    assert not before["correct"] and "TypeError" in before["error"]
    assert after["correct"] and after["rows"] == after["expected_rows"]


def test_fix_reads_fewer_blocks_with_the_same_result(tmp_path):
    # antes do 0873e6e, a igualdade UNIQUE sem índice lia o heap inteiro
    _needs("0873e6e^")
    before, after = stress.measure_case("igualdade-para-no-registro", tmp_path)
    assert before["correct"] and after["correct"]
    assert after["reads"] < before["reads"]
