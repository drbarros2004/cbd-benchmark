"""Testes da matriz de experimentos numa base pequena."""

from bench import experiments
from bench.generate import generate


def _counts(results):
    return {
        (dict(r.spec.parameters)["size"], r.spec.scenario, r.spec.algorithm): (
            r.io.reads,
            r.io.writes,
        )
        for r in results
    }


def test_matrix_matches_reference_and_secondary_indexes_change_nothing(tmp_path):
    bench = experiments.Bench(tmp_path, generate(1, 0.01))
    # check() levanta erro se alguma medição diverge do SQLite
    counts = _counts(experiments.run_joins(bench))
    for size, *_ in experiments.JOINS:
        for algorithm in ("nested-loop", "sort-merge", "partition-hash"):
            # nenhum dos três algoritmos usa índice secundário
            assert counts[size, "d-B+", algorithm] == counts[size, "b-B+", algorithm]
            assert counts[size, "e", algorithm] == counts[size, "a", algorithm]
    selections = experiments.run_selections(bench)
    assert {r.spec.operation for r in selections} == {"igualdade", "faixa"}
    bench.pool.close()


def test_maintenance_keeps_every_aluno_structure_with_the_same_rows(tmp_path):
    bench = experiments.Bench(tmp_path, generate(1, 0.01))
    experiments.run_selections(bench)
    bench.index("aluno.heap", "cod_curso")
    experiments.maintain(bench)
    contents = []
    for name in experiments.MAINTAINED[:5]:
        data = bench.files[name]
        data.reset()
        contents.append(sorted(row[0] for _, row in iter(data.scan, None)))
    assert all(content == contents[0] for content in contents)
    assert len(contents[0]) == len(bench.tables["aluno"])
    bench.pool.close()
