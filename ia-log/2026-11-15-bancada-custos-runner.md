# Fórmulas de custo e orquestrador de medição da bancada

- **Ferramenta:** Antigravity
- **Modelo:** Orchestrator (Argon)
- **Data:** 2026-11-15
- **Issue:** #31
- **Commits `ai-raw`:** ver `git log --grep '^Prompt: ia-log/2026-11-15-bancada-custos-runner.md'`

## Prompt literal

> Implemente as etapas 1 e 2 da issue #31: as fórmulas de custo analítico em `bench/costs.py` e o esqueleto do orquestrador de medição e exportação de CSV em `bench/runner.py`. Antes de escrever código, leia `AGENTS.md`, `CONTEXT.md`, `ROADMAP.md`, `docs/adr/0005-primitivas-do-monitor-como-iteradores.md`, `docs/adr/0006-gerente-de-arquivos.md`, `docs/adr/0007-gerente-de-buffer-pool.md` e `minidb/buffer/pool.py`.
>
> Em `bench/costs.py`, defina `EstimatedCost(reads, writes=0)` e as funções de custo para scan de heap, busca linear em campo UNIQUE, seleções em B+ tree (primária e secundária, igualdade e faixa), seleções em hash estático (primário e secundário), ordenação externa multi-passadas, block nested-loop join, sort-merge join e partition-hash join (com particionamento recursivo quando a relação de construção ultrapassa M*(M-1) blocos). Toda função de fórmula deve ter docstring de uma linha citando livro, seção e página.
>
> Em `bench/runner.py`, defina a configuração-base (blocos de 4096 bytes, 1 bloco por página, 16 frames em DATA, 8 em INDEX, 2 em CATALOG e 16 em WORK, MRU na área de dados do nested-loop e LRU no resto), o protocolo `Operator` (`open/next/close`), um adaptador `HeapScanOperator`, `CounterSnapshot` para capturar os contadores globais de E/S e do buffer pool, `OccupancyRecord` e `measure_occupancy`/`write_occupancy` para registrar ocupação de disco, e `measure`/`write_results` para executar uma primitiva com pool frio (esvaziando DATA, INDEX e WORK, preservando CATALOG, separando fases e gravando resultados em CSV com `lineterminator="\n"`).
>
> Registre as decisões no ADR `docs/adr/0011-formulas-de-custo-e-medicao.md` e adicione testes enxutos em `tests/bench/test_costs.py` e `tests/bench/test_runner.py` validando os exemplos numéricos dos ADRs, o scan de heap medido contra o custo estimado, a preservação da área de catálogo e a escrita dos CSVs.
