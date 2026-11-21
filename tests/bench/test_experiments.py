"""Testes da matriz de experimentos numa base pequena."""

from bench import experiments
from bench.generate import generate
from bench.schema import TABLES


def _counts(results):
    return {
        (dict(r.spec.parameters)["size"], r.spec.scenario, r.spec.algorithm): (
            r.io.reads,
            r.io.writes,
        )
        for r in results
    }


def test_matrix_matches_reference_and_only_sort_merge_reads_the_secondary_index(tmp_path):
    bench = experiments.Bench(tmp_path, generate(1, 0.01))
    # check() levanta erro se alguma medição diverge do SQLite
    counts = _counts(experiments.run_joins(bench))
    for size, *_ in experiments.JOINS:
        for algorithm in ("nested-loop", "partition-hash"):
            assert counts[size, "d-B+", algorithm] == counts[size, "b-B+", algorithm]
            assert counts[size, "e", algorithm] == counts[size, "a", algorithm]
        # sem ordenar a detalhe, d não grava runs dela
        assert counts[size, "d-B+", "sort-merge"][1] < counts[size, "b-B+", "sort-merge"][1]
    selections = experiments.run_selections(bench)
    assert {r.spec.operation for r in selections} == {"igualdade", "faixa"}
    bench.pool.close()


def test_maintenance_keeps_every_aluno_structure_and_index_with_the_same_rows(tmp_path):
    bench = experiments.Bench(tmp_path, generate(1, 0.01))
    experiments.run_selections(bench)
    bench.index("aluno.heap", "cod_curso")
    maintained = experiments.maintain(bench)
    names = TABLES["aluno"].names
    dre = names.index("dre")
    expected = sorted(row[dre] for row in bench.tables["aluno"])
    for name, entry in bench.entries.items():
        if not name.startswith("aluno."):
            continue
        data = bench.files[name]
        data.reset()
        assert sorted(row[dre] for _, row in iter(data.scan, None)) == expected
        for described in entry.indexes:
            assert described.name in maintained
            index, at = bench.files[described.name], names.index(described.fields[0])
            for row in bench.tables["aluno"]:
                found = [data.read(ref)[dre] for ref in index.find_all(row[at])]
                assert row[dre] in found
    bench.pool.close()
