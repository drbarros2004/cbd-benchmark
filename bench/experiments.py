"""Matriz de experimentos: monta as configurações, mede as junções e seleções e grava os CSVs."""

# Uma execução por medição, com a base da seed 1: `uv run python -m bench.experiments`.

import random
import shutil
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, replace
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
    HashFile,
    HashIndex,
    HeapFile,
    IndexType,
    Organization,
)
from minidb.storage.record import max_encoded_size

SEED = 1
DISK = Path("data/experimentos")
RESULTS = Path("results")
SLACK = 1.2  # folga de 20% nos buckets contra overflow
COURSE_BUCKETS = 20  # só 10 cursos: com 12 buckets o CRC32 junta três, com 20 separa todos
SLOT_BYTES = 4  # par (posição, tamanho) de cada registro na slotted page
EQUALITY_KEYS = 10
# CR acima de 9 devolve cerca de 1% e abaixo de 5 cerca de 50%, pela calibração do gerador
CR_ABOVE, CR_BELOW = 9.0, 5.0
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
            entry_bytes = max_encoded_size(HashIndex.entry_schema(schema, (field,))) + SLOT_BYTES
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
            built.insert(row[at], reference(data, record_id, row))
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


def reference(data, record_id, row: tuple):
    """O que o índice secundário guarda: a chave na B+ primária, o ponteiro nas demais."""
    return data.reference(row) if isinstance(data, BPlusFile) else record_id


def _buckets(records: int, per_block: float) -> int:
    """Número de buckets (n_r / f_r) · 1,2 (Silberschatz 7ª ed., seção 14.5, p. 660)."""
    return ceil(records / per_block * SLACK)


def name_of(bench: Bench, data) -> str:
    return next(name for name, item in bench.files.items() if item is data)


@contextmanager
def data_policy(bench: Bench, policy: type[ReplacementPolicy]) -> Iterator[None]:
    """Troca a política da área de dados durante o bloco e devolve a LRU no fim."""
    bench.pool.set_policy(Area.DATA, policy())
    try:
        yield
    finally:
        bench.pool.set_policy(Area.DATA, LRU())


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


# cenário -> (organização da mestre, organização da detalhe, o sort-merge lê a detalhe pelo índice)
JOIN_SCENARIOS = {
    "a": ("heap", "heap", False),
    "b-B+": ("bplus", "heap", False),
    "b-hash": ("hash", "heap", False),
    "c-B+": ("bplus", "bplus", False),
    "c-hash": ("hash", "hash", False),
    "d-B+": ("bplus", "heap", True),
    "d-hash": ("hash", "heap", True),
    "e": ("heap", "heap", True),
}


def join_structures(bench: Bench, master: str, detail: str, field: str) -> tuple:
    """As organizações da mestre e da detalhe pelo campo da junção e o índice B+ da detalhe."""
    if field == "cod_curso":
        buckets = COURSE_BUCKETS
    else:
        heap = bench.heap(master)
        buckets = _buckets(len(bench.tables[master]), len(bench.tables[master]) / heap.data_blocks)
    masters = {"heap": bench.heap(master)}
    details = {"heap": bench.heap(detail)}
    masters["bplus"] = bench.bplus(master, field, unique=True)
    masters["hash"] = bench.hash(master, field, unique=True, buckets=buckets)
    # nos pares de c-hash, a detalhe usa os buckets da mestre para reusar as partições
    details["bplus"] = bench.bplus(detail, field, unique=False)
    details["hash"] = bench.hash(detail, field, unique=False, buckets=buckets)
    index = bench.index(f"{detail}.heap", field)  # d e e
    # e: o índice da mestre é hash, porque o campo é UNIQUE, e não se lê em ordem
    bench.index(f"{master}.heap", field)
    return masters, details, index


@dataclass(frozen=True)
class JoinCase:
    """Os dois lados de uma configuração de junção, com o que as fórmulas precisam deles."""

    left: object  # a mestre, com o campo UNIQUE
    right: object  # a detalhe
    fields: tuple[str, ...]
    blocks: tuple[int, int]  # blocos que um scan lê de cada lado
    frames: int
    reuse: bool  # c-hash: os buckets dos dois hashes primários já são as partições
    index: BPlusIndex | None  # o índice pelo qual o sort-merge lê a detalhe
    index_cost: EstimatedCost | None

    def by_size(self) -> tuple:
        """Os lados do menor para o maior: externa e interna, construção e sondagem."""
        if self.blocks[0] <= self.blocks[1]:
            return self.left, self.right
        return self.right, self.left


def join_case(bench: Bench, left, right, field: str, *, reuse: bool, index) -> JoinCase:
    """Mede os blocos dos lados e o custo de ler a detalhe pelo índice, fora da medição."""
    blocks = bench.blocks(name_of(bench, left)), bench.blocks(name_of(bench, right))
    index_cost = None
    if index is not None:
        rows = len(bench.tables[right.schema.name])
        index_cost = costs.secondary_bplus_range(index.height, index.range_blocks(), rows)
    frames = bench.pool.frames(Area.WORK)
    return JoinCase(left, right, (field,), blocks, frames, reuse, index, index_cost)


def nested_loop(case: JoinCase) -> tuple:
    """A externa é a menor, porque cada grupo dela custa uma leitura inteira da interna."""
    small, large = case.by_size()
    operator = BlockNestedLoopJoin(small, large, case.fields, case.fields)
    return operator, costs.block_nested_loop(*sorted(case.blocks), case.frames), (small, large)


def sort_merge(case: JoinCase) -> tuple:
    """A mestre à esquerda; a B+ primária e o índice dispensam a ordenação do seu lado."""
    ordered = {
        "left_ordered": isinstance(case.left, BPlusFile),
        "right_ordered": isinstance(case.right, BPlusFile),
    }
    operator = SortMergeJoin(
        case.left, case.right, case.fields, case.fields, right_index=case.index, **ordered
    )
    cost = costs.sort_merge_join(*case.blocks, case.frames, right_index=case.index_cost, **ordered)
    return operator, cost, (case.left, case.right)


def partition_hash(case: JoinCase) -> tuple:
    """A construção é a menor; em c-hash, os buckets dos hashes primários são as partições."""
    small, large = case.by_size()
    operator = PartitionHashJoin(
        small, large, case.fields, case.fields, reuse_primary_hash=case.reuse
    )
    cost = costs.partition_hash_join(
        *sorted(case.blocks), case.frames, reused_primary_hash=case.reuse
    )
    return operator, cost, (small, large)


# algoritmo -> função que devolve o operador, o custo estimado e os lados na ordem do resultado
JOIN_ALGORITHMS = {
    "nested-loop": nested_loop,
    "sort-merge": sort_merge,
    "partition-hash": partition_hash,
}


def join_sql(left: str, right: str, field: str) -> str:
    """Junção natural na ordem de colunas do Monitor: a esquerda inteira e a direita sem o campo."""
    columns = [f"r.{name}" for name in TABLES[right].names if name != field]
    return f"SELECT l.*, {', '.join(columns)} FROM {left} l JOIN {right} r ON l.{field} = r.{field}"


def run_joins(bench: Bench) -> list[MeasurementResult]:
    """Cada algoritmo em cada cenário de JOIN_SCENARIOS, nos três tamanhos de JOINS."""
    results = []
    for size, master, detail, field in JOINS:
        masters, details, index = join_structures(bench, master, detail, field)
        for scenario, (master_kind, detail_kind, by_index) in JOIN_SCENARIOS.items():
            case = join_case(
                bench,
                masters[master_kind],
                details[detail_kind],
                field,
                reuse=scenario == "c-hash",
                index=index if by_index else None,
            )
            for algorithm, plan in JOIN_ALGORITHMS.items():
                operator, estimated, (first, second) = plan(case)
                uses_index = algorithm == "sort-merge" and case.index is not None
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
                        right_index=name_of(bench, case.index) if uses_index else "",
                    ),
                )
                bench.check(result, join_sql(first.schema.name, second.schema.name, field))
                results.append(result)
                print(size, scenario, algorithm, result.io)
    return results


# cenário -> (estrutura de aluno, índice secundário dela ou None)
EQUALITY_SCENARIOS = {
    "a": ("aluno.heap", None),
    "b-B+": ("aluno.bplus.dre", None),
    "b-hash": ("aluno.hash.dre", None),
    "c": ("aluno.heap", "aluno.heap.idx.dre"),
}
RANGE_SCENARIOS = {
    "a": ("aluno.heap", None),
    "b-B+": ("aluno.bplus.cr", None),
    "b-hash": ("aluno.hash.cr", None),
    "c-heap": ("aluno.heap", "aluno.heap.idx.cr"),
    "c-B+": ("aluno.bplus.dre", "aluno.bplus.dre.idx.cr"),
    "c-hash": ("aluno.hash.dre", "aluno.hash.dre.idx.cr"),
}
# seletividade -> (limite inferior, limite superior, a mesma consulta no SQLite), limites exclusivos
RANGE_BOUNDS = {
    "1%": (CR_ABOVE, None, "SELECT * FROM aluno WHERE cr > ?"),
    "50%": (None, CR_BELOW, "SELECT * FROM aluno WHERE cr < ?"),
}


def run_selections(bench: Bench) -> list[MeasurementResult]:
    """Igualdade em dre e faixa em cr, nos cenários a–c, sobre aluno."""
    rows = bench.tables["aluno"]
    heap = bench.heap("aluno")
    dre_buckets = _buckets(len(rows), len(rows) / heap.data_blocks)
    bench.bplus("aluno", "dre", unique=True)
    bench.hash("aluno", "dre", unique=True, buckets=dre_buckets)
    # DREs no meio de cada décimo do heap: a média das posições físicas é b_r / 2
    heap.reset()
    order = [item[1][0] for item in iter(heap.scan, None)]
    step = len(order) / EQUALITY_KEYS
    keys = [order[int(step * i + step / 2)] for i in range(EQUALITY_KEYS)]
    bench.index("aluno.heap", "dre")
    results = []
    estimates = {s: equality_cost(bench, *names) for s, names in EQUALITY_SCENARIOS.items()}
    for scenario, (name, index_name) in EQUALITY_SCENARIOS.items():
        data, index = bench.files[name], bench.files.get(index_name)
        for key in keys:
            result = measure(
                bench.pool,
                EqualitySelection(data, ("dre",), key, index=index),
                spec(
                    "selecao",
                    "igualdade",
                    "dre",
                    scenario,
                    estimates[scenario],
                    structure=name,
                    index=index_name or "",
                    key=key,
                ),
            )
            bench.check(result, "SELECT * FROM aluno WHERE dre = ?", (key,))
            results.append(result)

    bench.bplus("aluno", "cr", unique=False)
    bench.hash("aluno", "cr", unique=False, buckets=dre_buckets)
    for source in ("aluno.heap", "aluno.bplus.dre", "aluno.hash.dre"):
        bench.index(source, "cr")
    for label, (low, high, sql) in RANGE_BOUNDS.items():
        bound = low if high is None else high
        expected = bench.reference.execute(sql.replace("*", "COUNT(*)"), (bound,)).fetchone()[0]
        for scenario, (name, index_name) in RANGE_SCENARIOS.items():
            data, index = bench.files[name], bench.files.get(index_name)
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
                    range_cost(bench, data, index, low, high, expected),
                    structure=name,
                    index=index_name or "",
                    selectivity=label,
                    bound=bound,
                ),
            )
            bench.check(result, sql, (bound,))
            results.append(result)
    return results


def equality_cost(bench: Bench, name: str, index_name: str | None) -> EstimatedCost:
    """Fórmula da igualdade UNIQUE pelo caminho de acesso que a seleção usa."""
    data = bench.files[name]
    if index_name is not None:
        index = bench.files[index_name]
        return costs.secondary_hash_unique(
            ceil((index.data_blocks - 1) / bench.buckets[index_name])
        )
    if isinstance(data, HashFile):
        return costs.primary_hash_selection(ceil(bench.blocks(name) / bench.buckets[name]))
    if isinstance(data, BPlusFile):
        return costs.bplus_primary_unique(data.height)
    return costs.linear_unique_selection(data.data_blocks)


def range_cost(bench: Bench, data, index, low, high, rows: int) -> EstimatedCost:
    """Fórmula da faixa pelo caminho de acesso que a seleção usa."""
    if index is not None:
        # os blocos reais da faixa no índice: as folhas e uma lista de ponteiros por valor
        index_blocks = index.range_blocks(low, high, include_lower=False, include_upper=False)
        descent = data.height if isinstance(data, BPlusFile) else 1
        return costs.secondary_bplus_range(index.height, max(1, index_blocks), rows, descent)
    if isinstance(data, BPlusFile) and data.key_schema.key == ("cr",):
        found = data.find_ordered(low, high, include_lower=False, include_upper=False)
        leaves = {record_id.block_no for record_id, _ in found}
        return costs.bplus_primary_range(data.height, max(1, len(leaves)))
    return costs.heap_scan(bench.blocks(name_of(bench, data)))


def run_policy(bench: Bench, joins, selections) -> list[MeasurementResult]:
    """O nested-loop grande e a faixa de 50% pelo índice sobre a B+, com LRU (da matriz) e MRU."""
    nested = _pick(joins, size="grande-grande", scenario="a", algorithm="nested-loop")
    ranged = _pick(selections, selectivity="50%", scenario="c-B+")
    low, high, sql = RANGE_BOUNDS["50%"]
    name, index_name = RANGE_SCENARIOS["c-B+"]
    with data_policy(bench, MRU):
        join = BlockNestedLoopJoin(bench.heap("aluno"), bench.heap("inscricao"), ("dre",), ("dre",))
        mru_nested = measure(bench.pool, join, nested.spec)
        selection = RangeSelection(
            bench.files[name],
            ("cr",),
            low,
            high,
            high_inclusive=False,
            index=bench.files[index_name],
        )
        mru_range = measure(bench.pool, selection, ranged.spec)
    bench.check(mru_nested, join_sql("aluno", "inscricao", "dre"))
    bench.check(mru_range, sql, (high,))
    measured = (nested, ranged, mru_nested, mru_range)
    return [replace(r, spec=replace(r.spec, experiment="politica")) for r in measured]


def _pick(results: list[MeasurementResult], **match) -> MeasurementResult:
    """A medição cujo cenário, algoritmo e parâmetros batem com match."""
    for result in results:
        fields = {"scenario": result.spec.scenario, "algorithm": result.spec.algorithm}
        if match.items() <= (fields | dict(result.spec.parameters)).items():
            return result
    raise LookupError(match)


def occupancy(bench: Bench, names, stage: str) -> list:
    """Ocupação de cada estrutura, com o overflow dos hashes e os níveis das B+."""
    records = []
    for name in names:
        data = bench.files[name]
        tree = isinstance(data, BPlusFile | BPlusIndex)
        records.append(
            measure_occupancy(
                bench.pool,
                name,
                type(data).__name__,
                stage,
                data.file_id,
                bench.buckets.get(name, 0),
                data.level_blocks() if tree else (),
            )
        )
    return records


def maintain(bench: Bench) -> list[str]:
    """Remove 20% dos alunos e insere 20% novos em todas as estruturas de aluno e seus índices."""
    rows = bench.tables["aluno"]
    names = TABLES["aluno"].names
    dre = names.index("dre")
    rng = random.Random(SEED)
    count = int(len(rows) * MAINTENANCE)
    removed = rng.sample(rows, count)
    first = max(row[dre] for row in rows) + 1
    # alunos novos: dados de alunos sorteados com DRE e CPF inéditos
    added = [(first + i, f"9{i:010d}", *row[2:]) for i, row in enumerate(rng.sample(rows, count))]
    gone = {row[dre] for row in removed}
    maintained = []
    for name, entry in list(bench.entries.items()):
        if not name.startswith("aluno."):
            continue
        data = bench.files[name]
        indexes = [(bench.files[i.name], names.index(i.fields[0])) for i in entry.indexes]
        # os ponteiros do heap e do hash sobrevivem às remoções; a B+ é removida pela chave
        data.reset()
        doomed = [item for item in iter(data.scan, None) if item[1][dre] in gone]
        for record_id, row in doomed:
            key = reference(data, record_id, row)
            for index, at in indexes:
                index.delete(row[at], key)
            data.delete(key)
        for row in added:
            key = reference(data, data.insert(row), row)
            for index, at in indexes:
                index.insert(row[at], key)
        maintained += [name, *(i.name for i in entry.indexes)]
    bench.tables["aluno"] = [row for row in rows if row[dre] not in gone] + added
    return maintained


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
    records += occupancy(bench, maintain(bench), "manutencao")
    write_occupancy(RESULTS / "ocupacao.csv", records)
    bench.pool.close()


if __name__ == "__main__":
    main()
