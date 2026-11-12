# Post-mortem do desenvolvimento assistido por IA

## Escopo e rastreabilidade

O desenvolvimento preserva duas classes de commit. `Origem: ai-raw` identifica o corte bruto produzido pela IA e aponta para o prompt literal em `ia-log/`. `Origem: review` identifica uma correção posterior e aponta, por `Corrige:`, para o commit bruto que originou o defeito. O histórico mantém esses commits separados para que seja possível reproduzir a sequência entre geração, revisão, teste e correção.

Em 12/11/2026, o histórico já contém cortes brutos e revisões para gerente de arquivos, buffer pool, gerador da base, heap, catálogo, hash, B+ tree, ordenação externa, junções, seleções e bancada. Os comandos abaixo recuperam as duas trilhas.

```bash
git log --all --grep="^Origem: ai-raw"
git log --all --grep="^Origem: review"
```

## Prompts-chave

| Parte | Prompt literal | Corte bruto | Revisões exemplares |
|---|---|---|---|
| Arquivos e buffer pool | `ia-log/2026-11-02-arquivos-buffer.md` | `9ab42b8`, `8725a31`, `a34acfd` | `dd32b15`, `5921dd7`, `f30df74` |
| Base e esquema | `ia-log/2026-11-07-base-de-dados.md` | `a4975d6` | `8aff7fb`, `42f6784`, `4c2824e` |
| B+ tree | `ia-log/2026-11-12-bplus-insercao.md` | `a6be21e` | `7ecb781`, `bc84e6b`, `5fae65c` |
| Mini Monitor | `ia-log/2026-11-12-joins-nested-sort.md`, `ia-log/2026-11-12-partition-hash-join.md` | `1e44a2b`, `3cf7ab6` | `173e6f7`, `ebbe124` |
| Repetições da bancada | `ia-log/2026-11-12-repeticoes-bancada.md` | `8db3d51` | `558ee17`, `4d3e8fc` |

## Código bruto e revisão

### E/S do gerente de arquivos no Windows

O corte `9ab42b8` usava chamadas POSIX diretamente.

```python
self._fds.append(os.open(self.directory / name, os.O_RDWR | flags))

data = os.pread(fd, self.block_size, block.block_no * self.block_size)

if os.pwrite(fd, buf, block.block_no * self.block_size) != self.block_size:
    raise OSError(f"gravação incompleta de {block}")
```

Ao executar a suíte no Windows, `dd32b15` substituiu esse caminho por arquivos binários sem buffer do Python, com `seek`, `readinto` e `write`. A correção eliminou a dependência de `pread` e `pwrite` e preservou o contrato de ler e gravar exatamente um bloco.

### Estado terminal do scan da B+ tree

O corte `a6be21e` reutilizava o valor zero tanto para indicar scan ainda não iniciado quanto para indicar fim da cadeia de folhas.

```python
if self._scan_leaf == 0:
    self._scan_leaf = self._leftmost_leaf()
elif not self._scan_pending:
    return None

leaf = self._scan_leaf
rows, next_leaf = self._read_leaf(leaf)
self._scan_pending = [
    (RecordId(leaf, slot_no), encoded)
    for slot_no, encoded in enumerate(rows, start=1)
]
self._scan_leaf = next_leaf
```

A propriedade com Hypothesis expôs que, depois de consumir a última folha, o scan podia voltar à primeira. `7ecb781` separou o estado inicial do estado terminal. O teste continua exercitando ordem, busca e término da varredura sobre sequências geradas automaticamente.

### Reconstrução física em cada repetição

O corte `8db3d51` criava um diretório por repetição e carregava toda a organização antes de cada medição.

```python
cell_dir = workspace / f"{case.operation}-{scenario}-r{repetition}"
if cell_dir.exists():
    shutil.rmtree(cell_dir)
cell_dir.mkdir(parents=True)
pool = _pool(cell_dir)
catalog = Catalog(pool)
catalog.create()
table = build_table(pool, catalog, _entry(case, scenario, len(rows)), rows)
```

Essa reconstrução ficava fora do snapshot medido, mas multiplicava o custo de preparação. A primeira corrida oficial em `scale = 1` mostrou uma construção B+ iniciada por volta de 12:52 e concluída por volta de 13:08, seguida imediatamente pela criação da mesma configuração para a repetição seguinte. `558ee17` passou a manter a configuração somente leitura entre medições e a executar a carga de manutenção depois de todas as repetições que a compartilham. `4d3e8fc` atualizou o ADR correspondente.

### Comparações desnecessárias no block nested-loop

O corte `1e44a2b` implementava corretamente o padrão de E/S do block nested-loop, mas comparava cada linha da relação interna com todas as linhas dos até `M - 2` blocos externos carregados. A corrida oficial em `scale = 1` tornou esse custo de CPU dominante no caso `Aluno ⋈ Inscricao`, embora a contagem de transferências físicas estivesse correta.

`e2877d1` manteve exatamente o mesmo agrupamento de blocos e as mesmas releituras da relação interna, mas passou a indexar em memória as linhas do grupo externo pela chave de junção. Cada linha interna consulta apenas as linhas externas que podem casar. No caso `large_large/a` com `scale = 0.1`, a versão revisada produziu as 19.953 linhas esperadas em 1,559 s. Um teste de regressão cobre múltiplas linhas externas com a mesma chave para preservar multiplicidade e ordem dentro do grupo.

## Bateria de testes e estresse

Depois da revisão de reuso, a suíte completa produziu o seguinte resultado.

```text
106 passed in 19.33s
ruff check -> All checks passed!
ruff format --check -> 55 files already formatted
git diff --check -> sem saída
```

Os testes de propriedade e estresse incluem o buffer pool em `tests/buffer/test_pool.py`, inserção e remoção da B+ tree em `tests/storage/test_bplus.py`, cadeias de overflow do hash em `tests/storage/test_hash.py` e reparticionamento e skew do partition-hash join em `tests/monitor/test_join.py`.

O smoke de bancada abaixo força exatamente três repetições em todas as células, usando uma base pequena para que o custo medido seja o do fluxo completo e não o tempo de geração de uma base grande.

```bash
python -m bench.run all --seed 1 --scale 0.001 \
  --out .postmortem-smoke/results \
  --workspace .postmortem-smoke/data \
  --min-repetitions 3 --max-repetitions 3 --tolerance 0.05
```

No ambiente Windows usado no desenvolvimento, essa execução com `uv run` levou 4,679 s e gerou 45 linhas de seleção e 135 de junção. A versão bruta reconstruía uma configuração por célula e repetição. Com três repetições, isso corresponde a 45 construções na seleção e 135 pares de construções na junção. A versão revisada usa cinco configurações físicas distintas na seleção e quinze pares na junção. O número de construções cai por um fator de nove nos dois experimentos, sem mudar as 180 medições produzidas.

## Análise crítica

Os cortes brutos aceleraram a cobertura horizontal do trabalho e mantiveram interfaces coerentes entre camadas, mas os defeitos encontrados mostram que testes de exemplo não bastam para estruturas persistentes. Os casos mais importantes apareceram em propriedades, execução real no Windows, comparação com SQLite e confrontação com as fórmulas de custo.

As revisões também mostraram um padrão recorrente. Problemas pequenos de formatação foram detectados imediatamente pelo Ruff, enquanto problemas de semântica exigiram invariantes explícitos. A B+ tree precisou de propriedades sobre ordem, ocupação e término. O hash precisou de cadeias de overflow. A bancada precisou de uma execução em escala maior para revelar trabalho de preparação redundante que não aparecia em testes pequenos.

O reuso das configurações físicas preserva a comparabilidade porque as operações medidas são somente leitura e `measure()` força as gravações pendentes e esvazia `DATA`, `INDEX` e `WORK` antes de cada repetição. Assim o disco simulado permanece idêntico e o buffer volta ao estado frio. A manutenção acontece depois das medições e continua fora dos contadores da operação.

## Corrida oficial em escala completa

Em 12/11/2026, a bancada oficial foi executada com `seed = 1`, `scale = 1`, mínimo de três repetições, máximo de dez e tolerância de 5%. As transferências são determinísticas nesta configuração, então todas as células estabilizaram após exatamente três repetições. `results/selection.csv` contém 45 medições, correspondentes às 15 células de seleção. `results/join.csv` contém 135 medições, correspondentes às 45 células de NATURAL JOIN. Todas as 45 células de junção produziram a mesma cardinalidade do SQLite de referência.

`bench.analyze` agregou as 180 medições em 60 células e gerou `results/summary.csv`, `results/summary.md` e oito gráficos SVG. O nested-loop coincidiu com a estimativa de transferências em todos os cenários. O sort-merge ficou entre 0% e 6,67% da estimativa e coincidiu exatamente quando as duas entradas já estavam em B+ no campo da junção. O partition-hash apresentou os maiores desvios porque o custo básico do livro não inclui todo o trabalho observado com reparticionamentos, arquivos temporários e skew. Nas seleções, scan e fallback de hash para faixa coincidiram com a estimativa, enquanto a B+ secundária em `CR > 9` ficou 40,72% acima da fórmula abstrata por também acessar o arquivo de postings.

## Pendências antes da entrega

Os CSVs oficiais, o resumo medido × estimado, os gráficos e o post-mortem estão prontos. Ainda faltam os PDFs dos relatórios, os slides e a folha de rosto com nomes e DRE.
