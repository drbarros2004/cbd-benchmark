# Fórmulas de custo e orquestrador de medição da bancada

- **Ferramenta:** Antigravity
- **Modelo:** Claude Opus 4.6 e Gemini 2.5 Pro
- **Data:** 2026-11-15
- **Issue:** #31
- **Commits `ai-raw`:** `f06753f` (`git log --grep '^Prompt: ia-log/2026-11-15-bancada-custos-runner.md'`)

## Mensagens literais do usuário

1. Pedido de planejamento:
> Boa, então vamos fazer essa issue #31. Vamos planejar-lo

2. Aprovação e comando de execução:
> Beleza, vamos dar sequência para a issue, crie uma nova branch para essa tarefa.

## Plano aprovado que gerou o commit `ai-raw`

> ### 1. Criar a branch de trabalho
> - Criar e trocar para a branch `feat/issue-31-custos-e-orquestrador` a partir da `main` atualizada (`git checkout -b feat/issue-31-custos-e-orquestrador`).
>
> ### 2. Criar o registro de prompt em `ia-log/2026-11-15-bancada-custos-runner.md`
> - Seguir exatamente o cabeçalho padronizado do repositório (`Ferramenta:`, `Modelo:`, `Data: 2026-11-15`, `Issue: #31`, `Commits ai-raw:`, e seção `## Prompt literal`).
>
> ### 3. Implementar `bench/costs.py`
> - Criar o dataclass imutável `EstimatedCost(reads: int, writes: int = 0)` com `@property def transfers(self) -> int`.
> - Implementar as funções de custo analítico (todas com docstring de 1 linha em português citando livro, seção e página, conforme a seção *Fontes* do `AGENTS.md`, e validando parâmetros negativos/inválidos com `ValueError`):
>   1. `heap_scan(blocks: int) -> EstimatedCost`: `b_r` leituras (Silberschatz 7ª ed., seção 15.3.1, p. 695).
>   2. `linear_unique_selection(blocks: int, match_block: int | None = None) -> EstimatedCost`: `ceil(b_r / 2)` leituras na média ou `match_block` se informado (Silberschatz 7ª ed., seção 15.3.1, p. 695).
>   3. `bplus_primary_unique(height: int) -> EstimatedCost`: `height` leituras (`h_i + 1` no livro, em que `height` é o total de níveis da raiz à folha; Silberschatz 7ª ed., seção 15.3.1, p. 696).
>   4. `bplus_primary_range(height: int, leaf_blocks: int) -> EstimatedCost`: `height - 1 + leaf_blocks` leituras (`h_i + b` para igualdade não-chave A3 e faixa A5; Silberschatz 7ª ed., seção 15.3.1, p. 696 e 698).
>   5. `secondary_bplus_unique(height: int) -> EstimatedCost`: `height + 1` leituras (`h_i + 1` no índice mais 1 bloco de dados, A4; Silberschatz 7ª ed., seção 15.3.1, p. 697).
>   6. `secondary_bplus_range(height: int, leaf_blocks: int, result_rows: int) -> EstimatedCost`: `height - 1 + leaf_blocks + result_rows` leituras (`h_i + b` blocos de folhas/ponteiros mais 1 leitura de dados por registro, A4/A6; Silberschatz 7ª ed., seção 15.3.1, p. 697-698).
>   7. `primary_hash_selection(bucket_blocks: int) -> EstimatedCost`: `bucket_blocks` leituras no bucket e cadeia de overflow (Elmasri & Navathe 7ª ed., seção 18.2.1, p. 664).
>   8. `secondary_hash_unique(bucket_blocks: int) -> EstimatedCost`: `bucket_blocks + 1` leituras (Elmasri & Navathe 7ª ed., seção 18.2.1, p. 665).
>   9. `external_sort(blocks: int, work_frames: int) -> EstimatedCost`: criação de `ceil(blocks / work_frames)` runs e passadas de intercalação de ordem `work_frames - 1` até restar 1 run; `passes = 1 + merge_passes`; retorna `EstimatedCost(blocks * passes, blocks * passes)` (Silberschatz 7ª ed., seção 15.4.2, p. 702-703). Exige `work_frames >= 3`.
>   10. `block_nested_loop(outer_blocks: int, inner_blocks: int, work_frames: int) -> EstimatedCost`: `outer + ceil(outer / (work_frames - 2)) * inner` leituras (Silberschatz 7ª ed., seção 15.5.2, p. 707). Exige `work_frames >= 3`.
>   11. `sort_merge_join(left_blocks: int, right_blocks: int, work_frames: int, *, left_ordered: bool = False, right_ordered: bool = False) -> EstimatedCost`: soma o `external_sort` de cada lado não ordenado mais `left + right` leituras da intercalação final (Silberschatz 7ª ed., seção 15.5.3, p. 710).
>   12. `partition_hash_join(build_blocks: int, probe_blocks: int, work_frames: int | None = None, *, reused_primary_hash: bool = False) -> EstimatedCost`: se `reused_primary_hash=True`, retorna `EstimatedCost(build_blocks + probe_blocks, 0)`. Caso contrário, calcula o número de passadas de particionamento (`passes = 1` quando `work_frames is None` ou `ceil(build_blocks / (work_frames - 1)) <= work_frames - 1`; se maior, incrementa `passes` dividindo por `work_frames - 1` a cada nível recursivo até caber em `work_frames - 1` blocos, conforme Silberschatz 7ª ed., seção 15.5.5.3, p. 716) e retorna `EstimatedCost((passes + 1) * total, passes * total)`.
>
> ### 4. Implementar `bench/runner.py`
> - Definir a configuração-base conforme os ADRs 0006 e 0007:
>   - `BLOCK_SIZE = 4096`
>   - `BASE_FRAMES: dict[Area, int] = {Area.DATA: 16, Area.INDEX: 8, Area.CATALOG: 2, Area.WORK: 16}`
>   - `make_policies(*, nested_loop: bool = False) -> dict[Area, ReplacementPolicy]`: usa `MRU()` na área `Area.DATA` quando `nested_loop=True` e `LRU()` nas demais áreas e operações.
>   - `make_base_pool(directory: Path, *, block_size: int = BLOCK_SIZE, frames: Mapping[Area, int] = BASE_FRAMES, blocks_per_page: int = 1, nested_loop: bool = False) -> BufferPool`.
> - Definir `Operator(Protocol)` com `open(self) -> None`, `next(self) -> tuple | None`, `close(self) -> None`.
> - Definir `HeapScanOperator`: adaptador enxuto que percorre um `HeapFile` (`open` chama `heap.reset()`, `next` devolve a tupla de `heap.scan()` ou `None`, `close` chama `heap.reset()`).
> - Definir `CounterSnapshot` (dataclass frozen) com `reads`, `writes`, `read_seeks`, `write_seeks`, `requests`, `hits`, `misses`, `eviction_writes`, `forced_writes`, propriedades `transfers` e `hit_rate`, subtração `__sub__`, e função `counter_snapshot(pool: BufferPool) -> CounterSnapshot`.
> - Definir `OccupancyRecord` (dataclass frozen) com `structure: str`, `kind: str`, `stage: str`, `total_blocks: int`, `data_blocks: int`, `free_blocks: int`, `used_blocks: int` e funções `measure_occupancy(pool: BufferPool, structure: str, kind: str, stage: str, file_id: int) -> OccupancyRecord` e `write_occupancy(path: Path, records: Sequence[OccupancyRecord]) -> None`.
> - Definir `MeasurementSpec` e `MeasurementResult` (com método `row()` achatando métricas totais, custo estimado, parâmetros extras e contadores por fase `phase_<nome>_*`).
> - Implementar `measure(pool: BufferPool, operator: Operator, spec: MeasurementSpec) -> MeasurementResult`.
> - Implementar `write_results(path: Path, results: Sequence[MeasurementResult]) -> None` usando `csv.DictWriter` com `lineterminator="\n"`.
>
> ### 5. Documentar no ADR `docs/adr/0011-formulas-de-custo-e-medicao.md`
> ### 6. Criar testes em `tests/bench/test_costs.py` e `tests/bench/test_runner.py`
> ### 7. Verificação e Commit (`Origem: ai-raw`)
