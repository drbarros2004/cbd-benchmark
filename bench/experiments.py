"""Matriz de experimentos: monta as configurações, mede as junções e seleções e grava os CSVs.

Uma execução por medição, com a base da seed 1 (PROPOSTA_ERRATAS.md):
`uv run python -m bench.experiments`.
"""

import random
import shutil
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from math import ceil
from pathlib import Path

from bench import costs
from bench.costs import EstimatedCost
from bench.generate import generate
from bench.reference import load
from bench.runner import (
    MeasurementResult,
    MeasurementSpec,
    make_base_pool,
    measure,
    measure_occupancy,
    row_checksum,
    write_occupancy,
    write_results,
)
from bench.schema import TABLES
from minidb.buffer import LRU, MRU, Area, ReplacementPolicy
from minidb.monitor import (
    BlockNestedLoopJoin,
    EqualitySelection,
    PartitionHashJoin,
    RangeSelection,
    SortMergeJoin,
)
from minidb.storage import (
    BPlusFile,
    BPlusIndex,
    Catalog,
    CatalogEntry,
    CatalogIndex,
    Field,
    FieldType,
    HashFile,
    HashIndex,
    HeapFile,
    IndexType,
    Organization,
    Schema,
)
from minidb.storage.record import max_encoded_size

SEED = 1
DISK = Path("data/experimentos")
RESULTS = Path("results")
SLACK = 1.2  # folga de 20% nos buckets contra overflow
COURSE_BUCKETS = 20  # só 10 cursos: com 12 buckets o CRC32 junta três, com 20 separa todos
SLOT_BYTES = 4  # par (posição, tamanho) de cada registro na slotted page
EQUALITY_KEYS = 10
# faixas em CR: > 9 devolve cerca de 1% e < 5 cerca de 50%, pela calibração do gerador
CR_LOW, CR_HIGH = 9.0, 5.0
MAINTENANCE = 0.2

# (tamanho, mestre, detalhe, campo da junção): a mestre tem a PK, a detalhe a FK
JOINS = (
    ("pequena-pequena", "curso", "disciplina", "cod_curso"),
    ("pequena-grande", "curso", "aluno", "cod_curso"),
    ("grande-grande", "aluno", "inscricao", "dre"),
)


class Bench:
    """Estruturas de uma base carregadas num pool, criadas uma vez e reusadas pelas medições."""

    def __init__(self, directory: Path, tables: dict[str, list[tuple]]) -> None:
        self.pool = make_base_pool(directory)
        self.tables = tables
        self.reference = load(tables)
        self.catalog = Catalog(self.pool)
        self.catalog.create()
        self.files: dict[str, object] = {}
        self.entries: dict[str, CatalogEntry] = {}
        self._blocks: dict[str, int] = {}
        self.buckets: dict[str, int] = {}

    def heap(self, table: str) -> HeapFile:
        """Heap da tabela, carregado na ordem da base."""
        name = f"{table}.heap"
        if name not in self.files:
            heap = HeapFile(self.pool, name, TABLES[table])
            heap.create()
            with heap.appender() as add:
                for row in self.tables[table]:
                    add(row)
            self._register(name, heap, table, Organization.HEAP)
        return self.files[name]

    def bplus(self, table: str, field: str, *, unique: bool) -> BPlusFile:
        """B+ primária da tabela pelo campo, carregada registro a registro."""
        name = f"{table}.bplus.{field}"
        if name not in self.files:
            tree = BPlusFile(self.pool, name, TABLES[table], (field,), unique=unique)
            tree.create()
            for row in self.tables[table]:
                tree.insert(row)
            self._register(name, tree, table, Organization.BPLUS, (field,))
        return self.files[name]

    def hash(self, table: str, field: str, *, unique: bool, buckets: int) -> HashFile:
        """Hash estático primário da tabela pelo campo."""
        name = f"{table}.hash.{field}"
        if name not in self.files:
            hashed = HashFile(
                self.pool, name, TABLES[table], (field,), unique=unique, buckets=buckets
            )
            hashed.create()
            for row in self.tables[table]:
                hashed.insert(row)
            self.buckets[name] = buckets
            params = (("buckets", buckets),)
            self._register(name, hashed, table, Organization.HASH, (field,), params)
        return self.files[name]

    def index(self, source: str, field: str) -> HashIndex | BPlusIndex:
        """Índice secundário sobre a estrutura source: hash se o campo é a PK do heap, senão B+."""
        name = f"{source}.idx.{field}"
        if name in self.files:
            return self.files[name]
        data = self.files[source]
        schema = data.schema
        if isinstance(data, HeapFile) and schema.key == (field,):
            # a entrada é a chave e o ponteiro (bloco, slot), mais o slot da página
            pointer = (Field("$block", FieldType.INT), Field("$slot", FieldType.INT))
            entry = Schema(name, (schema.fields[schema.names.index(field)], *pointer), (field,))
            entry_bytes = max_encoded_size(entry) + SLOT_BYTES
            buckets = _buckets(len(self.tables[schema.name]), self.pool.block_size // entry_bytes)
            built = HashIndex(self.pool, name, schema, (field,), buckets=buckets)
            self.buckets[name] = buckets
        else:
            primary = data if isinstance(data, BPlusFile) else None
            built = BPlusIndex(self.pool, name, schema, (field,), primary=primary)
        built.create()
        at = schema.names.index(field)
        data.reset()
        while item := data.scan():
            record_id, row = item
            built.insert(row[at], data.reference(row) if primary_of(data) else record_id)
        self.files[name] = built
        kind = IndexType.HASH if isinstance(built, HashIndex) else IndexType.BPLUS
        entry = self.entries[source]
        indexes = (*entry.indexes, CatalogIndex(name, kind, (field,), kind == IndexType.HASH))
        self._put(replace(entry, indexes=indexes))
        return built

    def blocks(self, name: str) -> int:
        """Blocos que um scan lê da estrutura, contados numa varredura fora da medição."""
        data = self.files[name]
        if isinstance(data, HashFile):
            return data.data_blocks - 1  # todos os buckets e o overflow, sem os metadados
        if name not in self._blocks:
            data.reset()
            seen = set()
            while item := data.scan():
                seen.add(item[0].block_no)
            self._blocks[name] = len(seen)
        return self._blocks[name]

    def check(self, result: MeasurementResult, sql: str, params: tuple = ()) -> None:
        """Confere linhas e checksum da medição com a mesma consulta no SQLite."""
        rows = checksum = 0
        for row in self.reference.execute(sql, params):
            rows += 1
            checksum += row_checksum(row)
        if (rows, checksum) != (result.result_rows, result.checksum):
            raise AssertionError(f"{result.spec} difere da referência: {rows} linhas esperadas")

    def _register(self, name, data, table, organization, fields=(), params=()) -> None:
        self.files[name] = data
        schema = replace(TABLES[table], name=name)
        count = len(self.tables[table])
        self._put(CatalogEntry(schema, organization, fields, params, record_count=count))

    def _put(self, entry: CatalogEntry) -> None:
        self.entries[entry.schema.name] = entry
        self.catalog.put(entry)


def primary_of(data) -> bool:
    """A estrutura é uma B+ primária, cujos índices guardam a chave e não o ponteiro."""
    return isinstance(data, BPlusFile)


def _buckets(records: int, per_block: float) -> int:
    """Número de buckets (n_r / f_r) · 1,2 (Silberschatz 7ª ed., seção 14.5, p. 660)."""
    return ceil(records / per_block * SLACK)


def name_of(bench: Bench, data) -> str:
    return next(name for name, item in bench.files.items() if item is data)


@contextmanager
def data_policy(bench: Bench, policy: type[ReplacementPolicy]) -> Iterator[None]:
    """Troca a política da área de dados, esvaziada para a política nova conhecer os frames."""
    bench.pool.policies[Area.DATA] = policy()
    try:
        yield
    finally:
        bench.pool.force_write()
        bench.pool.clear(Area.DATA)
        bench.pool.policies[Area.DATA] = LRU()


def spec(experiment, operation, algorithm, scenario, estimated, **parameters) -> MeasurementSpec:
    return MeasurementSpec(
        experiment,
        operation,
        algorithm,
        scenario,
        SEED,
        1,
        estimated,
        tuple(parameters.items()),
    )


def join_configs(bench: Bench, master: str, detail: str, field: str) -> list[tuple]:
    """Os cenários a–e: a organização primária fica na mestre em b e d."""
    if field == "cod_curso":
        buckets = COURSE_BUCKETS
    else:
        heap = bench.heap(master)
        buckets = _buckets(len(bench.tables[master]), len(bench.tables[master]) / heap.data_blocks)
    master_heap, detail_heap = bench.heap(master), bench.heap(detail)
    master_tree = bench.bplus(master, field, unique=True)
    master_hash = bench.hash(master, field, unique=True, buckets=buckets)
    # nos pares de c-hash, a detalhe usa os buckets da mestre para reusar as partições
    detail_tree = bench.bplus(detail, field, unique=False)
    detail_hash = bench.hash(detail, field, unique=False, buckets=buckets)
    bench.index(f"{detail}.heap", field)  # d e e
    bench.index(f"{master}.heap", field)  # e
    return [
        ("a", master_heap, detail_heap),
        ("b-B+", master_tree, detail_heap),
        ("b-hash", master_hash, detail_heap),
        ("c-B+", master_tree, detail_tree),
        ("c-hash", master_hash, detail_hash),
        ("d-B+", master_tree, detail_heap),
        ("d-hash", master_hash, detail_heap),
        ("e", master_heap, detail_heap),
    ]


def join_sql(left: str, right: str, field: str) -> str:
    """Junção natural na ordem de colunas do Monitor: a esquerda inteira e a direita sem o campo."""
    columns = [f"r.{name}" for name in TABLES[right].names if name != field]
    return f"SELECT l.*, {', '.join(columns)} FROM {left} l JOIN {right} r ON l.{field} = r.{field}"


def run_joins(bench: Bench) -> list[MeasurementResult]:
    """Nested-loop, sort-merge e partition-hash sobre os cinco cenários e os três tamanhos."""
    results = []
    frames = bench.pool.frames(Area.WORK)
    for size, master, detail, field in JOINS:
        fields = (field,)
        for scenario, left, right in join_configs(bench, master, detail, field):
            names = name_of(bench, left), name_of(bench, right)
            blocks = bench.blocks(names[0]), bench.blocks(names[1])
            # a externa do nested-loop e a construção do hash join são a menor
            small, large = (left, right) if blocks[0] <= blocks[1] else (right, left)
            b_small, b_large = sorted(blocks)
            reuse = scenario == "c-hash"
            ordered = isinstance(left, BPlusFile), isinstance(right, BPlusFile)
            runs = [
                (
                    "nested-loop",
                    BlockNestedLoopJoin(small, large, fields, fields),
                    costs.block_nested_loop(b_small, b_large, frames),
                    (small, large),
                ),
                (
                    "sort-merge",
                    SortMergeJoin(
                        left,
                        right,
                        fields,
                        fields,
                        left_ordered=ordered[0],
                        right_ordered=ordered[1],
                    ),
                    costs.sort_merge_join(
                        *blocks, frames, left_ordered=ordered[0], right_ordered=ordered[1]
                    ),
                    (left, right),
                ),
                (
                    "partition-hash",
                    PartitionHashJoin(small, large, fields, fields, reuse_primary_hash=reuse),
                    costs.partition_hash_join(b_small, b_large, frames, reused_primary_hash=reuse),
                    (small, large),
                ),
            ]
            for algorithm, operator, estimated, (first, second) in runs:
                result = measure(
                    bench.pool,
                    operator,
                    spec(
                        "juncao",
                        "natural-join",
                        algorithm,
                        scenario,
                        estimated,
                        size=size,
                        left=name_of(bench, first),
                        right=name_of(bench, second),
                        left_blocks=bench.blocks(name_of(bench, first)),
                        right_blocks=bench.blocks(name_of(bench, second)),
                    ),
                )
                bench.check(result, join_sql(first.schema.name, second.schema.name, field))
                results.append(result)
                print(size, scenario, algorithm, result.io)
    return results


def run_selections(bench: Bench) -> list[MeasurementResult]:
    """Igualdade em dre e faixa em cr, nos cenários a–c, sobre aluno."""
    rows = bench.tables["aluno"]
    heap = bench.heap("aluno")
    dre_buckets = _buckets(len(rows), len(rows) / heap.data_blocks)
    tree_dre = bench.bplus("aluno", "dre", unique=True)
    hash_dre = bench.hash("aluno", "dre", unique=True, buckets=dre_buckets)
    results = []

    # DREs no meio de cada décimo do heap: a média das posições físicas é b_r / 2
    heap.reset()
    order = [item[1][0] for item in iter(heap.scan, None)]
    step = len(order) / EQUALITY_KEYS
    keys = [order[int(step * i + step / 2)] for i in range(EQUALITY_KEYS)]
    index_dre = bench.index("aluno.heap", "dre")
    chain = ceil((index_dre.data_blocks - 1) / bench.buckets["aluno.heap.idx.dre"])
    hash_chain = ceil(bench.blocks("aluno.hash.dre") / dre_buckets)
    equality = [
        ("a", heap, None, costs.linear_unique_selection(heap.data_blocks)),
        ("b-B+", tree_dre, None, costs.bplus_primary_unique(tree_dre.height)),
        ("b-hash", hash_dre, None, costs.primary_hash_selection(hash_chain)),
        ("c", heap, index_dre, costs.secondary_hash_unique(chain)),
    ]
    for scenario, data, index, estimated in equality:
        for key in keys:
            result = measure(
                bench.pool,
                EqualitySelection(data, ("dre",), key, index=index),
                spec(
                    "selecao",
                    "igualdade",
                    "dre",
                    scenario,
                    estimated,
                    structure=name_of(bench, data),
                    index=name_of(bench, index) if index else "",
                    key=key,
                ),
            )
            bench.check(result, "SELECT * FROM aluno WHERE dre = ?", (key,))
            results.append(result)

    tree_cr = bench.bplus("aluno", "cr", unique=False)
    hash_cr = bench.hash("aluno", "cr", unique=False, buckets=dre_buckets)
    ranges = [
        ("a", heap, None),
        ("b-B+", tree_cr, None),
        ("b-hash", hash_cr, None),
        ("c-heap", heap, bench.index("aluno.heap", "cr")),
        ("c-B+", tree_dre, bench.index("aluno.bplus.dre", "cr")),
        ("c-hash", hash_dre, bench.index("aluno.hash.dre", "cr")),
    ]
    for label, low, high, sql in (
        ("1%", CR_LOW, None, "SELECT * FROM aluno WHERE cr > ?"),
        ("50%", None, CR_HIGH, "SELECT * FROM aluno WHERE cr < ?"),
    ):
        bound = low if high is None else high
        expected = bench.reference.execute(sql.replace("*", "COUNT(*)"), (bound,)).fetchone()[0]
        for scenario, data, index in ranges:
            estimated = range_cost(bench, data, index, low, high, expected)
            result = measure(
                bench.pool,
                RangeSelection(
                    data, ("cr",), low, high, low_inclusive=False, high_inclusive=False, index=index
                ),
                spec(
                    "selecao",
                    "faixa",
                    "cr",
                    scenario,
                    estimated,
                    structure=name_of(bench, data),
                    index=name_of(bench, index) if index else "",
                    selectivity=label,
                    bound=bound,
                ),
            )
            bench.check(result, sql, (bound,))
            results.append(result)
    return results


def range_cost(bench: Bench, data, index, low, high, rows: int) -> EstimatedCost:
    """Fórmula da faixa pelo caminho de acesso que a seleção usa."""
    if index is not None:
        # shortcut: os blocos do índice na faixa são proporcionais às linhas, sem contar folhas
        index_blocks = max(1, ceil(rows / len(bench.tables["aluno"]) * index.data_blocks))
        descent = data.height if primary_of(data) else 1
        return costs.secondary_bplus_range(index.height, index_blocks, rows, descent)
    if isinstance(data, BPlusFile) and data.key_schema.key == ("cr",):
        found = data.find_ordered(low, high, include_lower=False, include_upper=False)
        leaves = {record_id.block_no for record_id, _ in found}
        return costs.bplus_primary_range(data.height, max(1, len(leaves)))
    return costs.heap_scan(bench.blocks(name_of(bench, data)))


def run_policy(bench: Bench, joins, selections) -> list[MeasurementResult]:
    """As duas medições com MRU na área de dados, ao lado das mesmas com LRU da matriz."""
    nested = next(
        r
        for r in joins
        if r.spec.algorithm == "nested-loop"
        and r.spec.scenario == "a"
        and dict(r.spec.parameters)["size"] == "grande-grande"
    )
    ranged = next(
        r
        for r in selections
        if r.spec.operation == "faixa"
        and r.spec.scenario == "c-B+"
        and dict(r.spec.parameters)["selectivity"] == "50%"
    )
    params = dict(ranged.spec.parameters)
    high = params["bound"]
    aluno, inscricao = bench.heap("aluno"), bench.heap("inscricao")
    tree, index = bench.files["aluno.bplus.dre"], bench.files["aluno.bplus.dre.idx.cr"]
    results = [replace(nested, spec=replace(nested.spec, experiment="politica"))]
    results.append(replace(ranged, spec=replace(ranged.spec, experiment="politica")))
    with data_policy(bench, MRU):
        mru_nested = measure(
            bench.pool,
            BlockNestedLoopJoin(aluno, inscricao, ("dre",), ("dre",)),
            replace(nested.spec, experiment="politica"),
        )
        mru_range = measure(
            bench.pool,
            RangeSelection(tree, ("cr",), None, high, high_inclusive=False, index=index),
            replace(ranged.spec, experiment="politica"),
        )
    bench.check(mru_nested, join_sql("aluno", "inscricao", "dre"))
    bench.check(mru_range, "SELECT * FROM aluno WHERE cr < ?", (high,))
    return [*results, mru_nested, mru_range]


def occupancy(bench: Bench, names, stage: str) -> list:
    """Ocupação de cada estrutura, com o overflow separado nos hashes."""
    records = []
    for name in names:
        data = bench.files[name]
        kind = type(data).__name__
        records.append(
            measure_occupancy(
                bench.pool, name, kind, stage, data.file_id, bench.buckets.get(name, 0)
            )
        )
    return records


MAINTAINED = (
    "aluno.heap",
    "aluno.bplus.dre",
    "aluno.bplus.cr",
    "aluno.hash.dre",
    "aluno.hash.cr",
    "aluno.heap.idx.dre",
    "aluno.heap.idx.cr",
)


def maintain(bench: Bench) -> None:
    """Remove 20% dos alunos e insere 20% novos nas estruturas de aluno e nos índices do heap."""
    rows = bench.tables["aluno"]
    names = TABLES["aluno"].names
    dre, cr = names.index("dre"), names.index("cr")
    rng = random.Random(SEED)
    count = int(len(rows) * MAINTENANCE)
    removed = rng.sample(rows, count)
    first = max(row[dre] for row in rows) + 1
    # alunos novos: dados de alunos sorteados com DRE e CPF inéditos
    added = [(first + i, f"9{i:010d}", *row[2:]) for i, row in enumerate(rng.sample(rows, count))]
    heap = bench.files["aluno.heap"]
    heap_indexes = [
        (bench.files[f"aluno.heap.idx.{field}"], names.index(field))
        for field in ("dre", "cr", "cod_curso")
    ]
    gone = {row[dre] for row in removed}
    heap.reset()
    record_ids = {}
    while item := heap.scan():
        if item[1][dre] in gone:
            record_ids[item[1][dre]] = item[0]
    tree_dre, tree_cr = bench.files["aluno.bplus.dre"], bench.files["aluno.bplus.cr"]
    hash_dre, hash_cr = bench.files["aluno.hash.dre"], bench.files["aluno.hash.cr"]
    for row in removed:
        record_id = record_ids[row[dre]]
        heap.delete(record_id)
        for index, at in heap_indexes:
            index.delete(row[at], record_id)
        tree_dre.delete(tree_dre.reference(row))
        tree_cr.delete(tree_cr.reference(row))
        hash_dre.delete(hash_dre.find(row[dre])[0])
        same_cr = hash_cr.find_all(row[cr])
        hash_cr.delete(next(rid for rid, item in same_cr if item[dre] == row[dre]))
    for row in added:
        record_id = heap.insert(row)
        for index, at in heap_indexes:
            index.insert(row[at], record_id)
        for data in (tree_dre, tree_cr, hash_dre, hash_cr):
            data.insert(row)


def main() -> None:
    shutil.rmtree(DISK, ignore_errors=True)
    DISK.mkdir(parents=True)
    bench = Bench(DISK, generate(SEED))
    joins = run_joins(bench)
    write_results(RESULTS / "juncoes.csv", joins)
    selections = run_selections(bench)
    write_results(RESULTS / "selecoes.csv", selections)
    write_results(RESULTS / "politica.csv", run_policy(bench, joins, selections))
    records = occupancy(bench, bench.files, "carga")
    maintain(bench)
    records += occupancy(bench, MAINTAINED, "manutencao")
    write_occupancy(RESULTS / "ocupacao.csv", records)
    bench.pool.close()


if __name__ == "__main__":
    main()
