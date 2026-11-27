# Post-Mortem de IA — Indexação e Processamento de Consultas

**Universidade Federal do Rio de Janeiro (UFRJ)**  
**Disciplina:** Construção de Bancos de Dados — Prof. Milton Ramirez  
**Integrantes:**
- Daniel Rebouças de Sousa Barros — DRE `123273542`
- Hugo Leandro Antunes — DRE `123143543`
- Jeson Wen Chen — DRE `123051893`
- João Batista Brasil Junior — DRE `121091172`
- Pedro Cintra Silveira — DRE `123419342`

---

## 1. Visão geral e rastreabilidade

O código da bancada foi gerado com Claude Opus 5.5, Claude Sonnet 5.5, Claude Opus 4.6, Gemini 2.5 Pro, GPT-6 e GPT-5.6 Sol, pelas ferramentas Claude Code, Antigravity e Codex, e revisado pelo grupo. Quatro registros permitem refazer o caminho de cada trecho.

1. Os 16 registros de geração e de sessão de revisão estão em [`ia-log/`](ia-log/), em ordem cronológica, com ferramenta, modelo, data, issue ou PR e o prompt literal.
2. Toda geração inicial foi commitada exatamente como o modelo a devolveu, com os trailers `Origem: ai-raw` e `Prompt: ia-log/...`. São 21 commits (`git log --grep="^Origem: ai-raw"`).
3. Os 96 commits `Origem: review` registram correções e refinamentos, e o trailer `Corrige:` aponta os commits afetados, inclusive revisões intermediárias (`git log --grep="^Origem: review"`). O *squash merge* ficou desativado nos PRs para preservar esses commits.
4. A suíte tem 86 funções de teste, que somam 151 casos no `pytest`, com propriedades em Hypothesis e comparação de multiconjunto com o resultado da mesma consulta no SQLite. Além dela, o script [`bench/stress.py`](bench/stress.py) extrai com `git archive` a árvore `minidb/` de commits antigos, executa 16 casos-limite na versão anterior à correção (`antes`) e na corrigida (`depois`) e grava [`results/estresse.csv`](results/estresse.csv).

## 2. Defeitos de correção e de E/S

Nos seis casos desta seção, o código bruto (e, em alguns, uma primeira tentativa de revisão) violava invariantes do projeto, lia mais blocos do que o algoritmo exige, guardava dados fora do Buffer Pool ou devolvia um resultado diferente do SQLite. Os fragmentos podem ser conferidos com `git show <commit>:<arquivo>`.

### Caso 1: seleções testadas contra dublês e caindo em scan na árvore B+ e no hash (PR #66)

- **Prompt-chave:** [`ia-log/2026-11-15-selecoes-monitor.md`](ia-log/2026-11-15-selecoes-monitor.md)  
  > *"Conclua a issue #30 implementando as seleções do Mini Monitor (`EqualitySelection` e `RangeSelection`) com `open/next/close` e o reuso da organização primária nas junções (`SortMergeJoin` e `PartitionHashJoin`). Nas seleções, cubra igualdade em campo UNIQUE e faixa em campos UNIQUE e NOT UNIQUE. Exercite os cenários sem índice (scan), com organização primária apropriada e com índice secundário (resolvendo postings físicos `RecordId` e lógicos). Hash acelera igualdade e cai para scan em faixa; B+ fornece faixa ordenada via `iter_range`..."*
- **Commit bruto (`Origem: ai-raw`):** `549affe` (`minidb/monitor/selection.py` e `minidb/monitor/join.py`)
- **Commits de correção (`Origem: review`):** `0873e6e`, `4b47e01`, `14eaf25` e `1ae47ae` (PR #66)

#### Dois recortes literais de `549affe:minidb/monitor/selection.py`

Os recortes mostram `open()` e `_scan()`. O cabeçalho da classe, o construtor e os demais métodos ficam de fora.

```python
    def open(self) -> None:
        """Escolhe o caminho de acesso e posiciona a seleção."""
        if self._opened:
            raise RuntimeError("seleção por igualdade já está aberta")
        self._before = counter_snapshot(self.pool)
        if self.index is not None:
            posting = self.index.find(self.value)
            rows = () if posting is None else (self._resolve_posting(posting),)
            self._iterator = iter(rows)
        elif getattr(self.source, "fields", None) == self.fields and hasattr(self.source, "find"):
            found = self.source.find(self.value)
            rows = () if found is None else (found[1],)
            self._iterator = iter(rows)
        else:
            self.source.reset()
            self._iterator = self._scan()
        self.phases = {}
        self._opened = True
        self._finished = False
```

```python
    def _scan(self):
        while item := self.source.scan():
            row = item[1]
            if self._row_key(row) == self._target:
                yield row
```

#### Diagnóstico e correção

1. Os testes gerados para `selection.py` e `join.py` usavam dublês de teste (`_OrderedPrimaryStub`, `_HashPrimaryStub`), classes falsas com atributos e métodos que o armazenamento não tem: `source.fields`, `iter_range`, `iter_bucket`, `bucket_blocks`. Nas classes reais (`BPlusFile` e `HashFile`, do PR #57), os campos da chave ficam em `source.key_schema.key` e a faixa ordenada se chama `find_ordered`. Como `getattr(self.source, "fields", None)` devolvia `None` nessas classes, toda seleção por igualdade ou faixa sobre árvore B+ primária ou hash estático caía no ramo `else` (`self._scan()`) sem aviso, lendo o arquivo inteiro ($b_r$ blocos) em vez de descer a árvore ($h$ blocos) ou ler o bucket. O defeito foi encontrado rodando as seleções com as classes reais (`14eaf25`, `1ae47ae`).
2. A igualdade sobre hash e sobre índice secundário passou a usar `find_all(self.value)`, que percorre a cadeia de overflow inteira do bucket, e `self.source.read(reference)`, que resolve tanto o `RecordId` físico quanto a chave lógica da árvore B+ primária (`14eaf25`).
3. Em `_scan()`, depois de achar o único registro de um campo UNIQUE (`DRE`), o gerador fazia `yield row` e continuava a varredura, lendo à toa o resto do heap (`0873e6e`).

#### Código corrigido (`minidb/monitor/selection.py` após `0873e6e` e `14eaf25`)

```python
class EqualitySelection(_Selection):
    """Igualdade em campo UNIQUE pelo índice, pela organização primária ou por scan."""

    def __init__(self, source, fields: tuple[str, ...], value: object, index=None) -> None:
        super().__init__(source, fields, index)
        schema = source.schema
        if fields != schema.key and not (len(fields) == 1 and fields[0] in schema.unique):
            raise ValueError("a seleção por igualdade é em campo UNIQUE")
        self.value = self._key(value)
        self._primary = isinstance(source, BPlusFile | HashFile) and source.key_schema.key == fields

    def _select(self) -> Generator[tuple]:
        if self.index is not None:
            for reference in self.index.find_all(self.value):
                yield self.source.read(reference)
        elif self._primary:
            # no hash, find_all percorre a cadeia de overflow inteira
            for _, row in self.source.find_all(self.value):
                yield row
        else:
            for row in rows(self.source):
                if project(row, self._positions) == self.value:
                    yield row
                    return  # campo UNIQUE: o scan para no registro encontrado
```

Nos testes de estresse:
- em `selecao-bplus` (igualdade na árvore B+ primária), as leituras caíram de 659 (scan completo) para 3 (altura $h = 3$ da árvore);
- em `hash-overflow-longo` (4 buckets para 10.000 alunos), de 453 (scan do arquivo) para 112 (a cadeia de overflow do bucket procurado);
- em `igualdade-para-no-registro` (DRE no meio do heap, sem índice), de 450 ($b_r$) para 226 ($\lceil b_r / 2 \rceil$).

### Caso 2: fins de partição expulsos e listas fora do pool no partition-hash join (PR #66 e PR #69)

- **Prompt-chave:** [`ia-log/2026-11-15-partition-hash-join.md`](ia-log/2026-11-15-partition-hash-join.md)  
  > *"Continue a issue #30 com o partition-hash join. Use M-1 partições por nível, materializadas como HeapFile em Area.WORK e acessadas apenas pelo BufferPool. A bancada deve escolher explicitamente qual lado é a relação de construção. Quando uma partição da construção tiver no máximo M-1 blocos, carregue somente essa partição em uma tabela hash em memória e sonde a partição correspondente do outro lado..."*
- **Commits brutos (`Origem: ai-raw`):** `69a4cbd` (`minidb/monitor/join.py`) e `d7282e4` ($n_h = 0$ quando a construção cabe na memória)
- **Commits de revisão (`Origem: review`):** `964d348` (revisão intermediária que introduziu listas fora do pool), `251309d` e `1ae47ae` (correção definitiva com escritor pinado)

#### Fragmento bruto (`git show 69a4cbd:minidb/monitor/join.py`)

```python
    def _partition_source(
        self,
        source,
        positions: tuple[int, ...],
        partitions: list[HeapFile],
        level: int,
    ) -> None:
        source.reset()
        while item := source.scan():
            row = item[1]
            key = tuple(row[index] for index in positions)
            partition = self._partition_number(key, len(partitions), level)
            partitions[partition].insert(row)
```

#### Fragmento da revisão intermediária, com listas em memória (`git show 964d348:minidb/monitor/join.py`)

```python
        count = len(partitions)
        buffers: list[list[tuple]] = [[] for _ in range(count)]
        used = [0] * count
        capacity = max_record_size(self.pool.block_size)
        for row in rows:
            key = tuple(row[index] for index in positions)
            if _has_null(key):
                continue
            partition = self._partition_number(key, count, level)
            size = len(encode_record(schema, row)) + 4
            if used[partition] + size > capacity and buffers[partition]:
                for buffered_row in buffers[partition]:
                    partitions[partition].append(buffered_row)
                buffers[partition].clear()
                used[partition] = 0
            buffers[partition].append(row)
            used[partition] += size
```

#### Diagnóstico e correção

1. No código bruto (`69a4cbd`), cada linha lida chamava `partitions[partition].insert(row)` sem manter pinado o último bloco da partição, além de ler e gravar o bloco 0 (cabeçalho) a cada bloco novo. Com $M = 16$ frames em `Area.WORK` e 15 partições abertas, os fins das partições eram despinados, expulsos pela LRU e relidos e regravados a cada nova linha.
2. Para reduzir as expulsões, a primeira revisão (`964d348`) acumulou os registros em listas Python fora do `BufferPool` (`buffers: list[list[tuple]]`) e os despejava em rajadas com `append()`. A medição das junções contra as fórmulas de `bench/costs.py`, na revisão dos PRs #59 e #66, mostrou que isso violava o invariante de que os buffers de saída das $M-1$ partições são os próprios frames de `Area.WORK`, e que as rajadas não coincidiam com os blocos físicos: `Turma ⋈ Inscrição` media 2.208 leituras e 1.494 gravações.
3. A correção definitiva (`251309d` e `1ae47ae`) criou o context manager `HeapFile.appender()`, que mantém o último bloco de cada uma das $M-1$ partições pinado num frame de `Area.WORK` até ele encher e só solta o pin ao alocar o bloco seguinte. Em `d7282e4` (PR #69) entrou o caso $n_h = 0$ do livro (Silberschatz, p. 717): quando a relação de construção inteira cabe em $M-1$ blocos, como `Curso`, a tabela hash é montada em memória sem criar arquivos de partição.

#### Código corrigido (`minidb/monitor/join.py` após `1ae47ae`)

```python
    def _partition(
        self, source_rows: Iterable[tuple], schema, at: tuple[int, ...], level: int
    ) -> list[HeapFile]:
        parts = [
            HeapFile(self.pool, f"{self.name}_{next(self._files)}.heap", schema, area=Area.WORK)
            for _ in range(self._fan_out)
        ]
        for part in parts:
            part.create()
        # o fim de cada partição fica pinado até encher: é o buffer de saída dela
        with ExitStack() as stack:
            appenders = [stack.enter_context(part.appender()) for part in parts]
            for row in source_rows:
                key = project(row, at)
                if not has_null(key):
                    appenders[self._partition_of(key, level)](row)
        # a junção lê as partições do disco, como na fórmula
        self.pool.force_write()
        self.pool.clear(Area.WORK)
        return parts
```

Nos testes de estresse:
- em `hash-reparticiona` (`69a4cbd` bruto contra a versão de referência `3f409c5`, construção com mais de $(M-1)^2$ blocos), as leituras caíram de 6.039 para 3.726 (-38,3%) e as gravações de 5.357 para 3.044 (-43,2%);
- em `hash-particoes-em-listas` (`1ae47ae^` contra `1ae47ae`, `Turma ⋈ Inscrição` com $M = 16$), as leituras caíram de 2.208 para 1.501 (-32,0%) e as gravações de 1.494 para 787 (-47,3%).

### Caso 3: memória retida em `HeapFile.scan` e ordem física quebrada na ordenação externa (PR #66 e PR #69)

- **Prompt-chave:** [`ia-log/2026-11-15-ordenacao-externa.md`](ia-log/2026-11-15-ordenacao-externa.md)  
  > *"Inicie a issue #30 pela ordenação externa usada pelo sort-merge. Implemente uma primitiva open/next/close que receba uma fonte do armazenamento e campos de ordenação. Cada run inicial pode manter em memória no máximo os registros de M blocos da entrada, onde M é o número de frames da área WORK. Grave runs como arquivos do disco simulado usando HeapFile configurado para Area.WORK. Intercale no máximo M-1 runs por vez..."*
- **Commits brutos (`Origem: ai-raw`):** `26d74d9` (`minidb/monitor/sort.py`) e `c792f3a` (`minidb/storage/heap.py`)
- **Commits de correção (`Origem: review`):** `253e7cd`, `17e52c2` (PR #66) e `3bb2f1d` (PR #69)

#### Fragmentos brutos (`git show 26d74d9:minidb/monitor/sort.py` e `git show c792f3a:minidb/storage/heap.py`)

```python
# minidb/monitor/sort.py (commit ai-raw 26d74d9)
    def _write_run(self, rows: list[tuple], pass_no: int, run_no: int) -> HeapFile:
        rows.sort(key=self._key)
        run = HeapFile(
            self.pool,
            f"{self.name}_p{pass_no}_r{run_no}.heap",
            self.schema,
            area=Area.WORK,
        )
        run.create()
        for row in rows:
            run.insert(row)
        return run

# minidb/storage/heap.py (commit ai-raw c792f3a)
    def scan(self) -> tuple[RecordId, tuple] | None:
        """Devolve o próximo registro do scan, ou None ao chegar ao fim."""
        file_id = self._require_open()
        while True:
            if self._pending_index < len(self._pending):
                record_id, encoded = self._pending[self._pending_index]
                self._pending_index += 1
                return record_id, decode_record(self.schema, encoded)

            if self._next_block >= self.pool.num_blocks(file_id):
                return None
```

#### Diagnóstico e correção

1. Ao gravar uma run ordenada com `run.insert(row)`, o `HeapFile` procurava no mapa de espaço livre (`_free_space`) o primeiro bloco onde o registro coubesse. Quando um registro grande não cabia no bloco $k$ e ia para o bloco $k+1$, um registro curto que viesse depois na ordem da chave (um nome curto em `VARCHAR`, por exemplo) era encaixado na sobra do bloco $k$. A intercalação lê a run com `scan()` na ordem física dos blocos, e a sequência saía fora de ordem. A correção grava as runs em sequência no último bloco, com `run.appender()` (`253e7cd`).
2. No teste de estresse `ordenacao-multipassada` ($M = 4$, área de trabalho de 16 KiB), o `tracemalloc` acusou 5.327 KiB retidos. Ao chegar ao fim do arquivo, `HeapFile.scan()` devolvia `None` mas mantinha em `self._pending` a cópia dos registros do último bloco lido. Uma passada de intercalação só fecha os `HeapFile` das 113 runs ao final, e por isso 113 blocos (9.865 registros) continuavam na memória Python, fora do pool. Limpar `self._pending, self._pending_index = [], 0` antes do `return None` reduziu a memória retida para 328 KiB (-93,8%) (`3bb2f1d`).
3. O código bruto lia os blocos da entrada pela `Area.DATA` e copiava $M$ blocos para listas Python fora da `Area.WORK`. A correção lê a entrada pela própria área de trabalho, com `block_groups(self.source, run_blocks, Area.WORK)` (`17e52c2`).

### Caso 4: semântica de `NULL` nas junções, seleções e ordenação (PR #66)

- **Prompts-chave:** [`ia-log/2026-11-15-joins-nested-sort.md`](ia-log/2026-11-15-joins-nested-sort.md), [`ia-log/2026-11-15-partition-hash-join.md`](ia-log/2026-11-15-partition-hash-join.md), [`ia-log/2026-11-15-selecoes-monitor.md`](ia-log/2026-11-15-selecoes-monitor.md) e [`ia-log/2026-11-15-ordenacao-externa.md`](ia-log/2026-11-15-ordenacao-externa.md)
- **Commits brutos (`Origem: ai-raw`):** `fed0252`, `69a4cbd`, `549affe` e `26d74d9`
- **Commits de correção (`Origem: review`):** `9b7f1ba`, `d7fbf6b`, `ce6a089` e `290b1ed` (PR #66)

#### Fragmentos brutos (`git show fed0252:minidb/monitor/join.py` e `git show 549affe:minidb/monitor/selection.py`)

```python
# BlockNestedLoopJoin.next (commit ai-raw fed0252)
            while self._outer_index < len(self._outer_rows):
                outer_row = self._outer_rows[self._outer_index]
                self._outer_index += 1
                if self._outer_key(outer_row) == self._inner_key(self._inner_row):
                    return _combine(outer_row, self._inner_row, self._drop_inner)

# SortMergeJoin.next (commit ai-raw fed0252)
            left_key = self._left_key(self._left_row)
            right_key = self._right_key(self._right_row)
            if left_key < right_key:
                self._left_row = self._left_sort.next()

# RangeSelection._contains (commit ai-raw 549affe)
    def _contains(self, key: tuple) -> bool:
        if self._low is not None:
            if key < self._low or (key == self._low and not self.low_inclusive):
                return False
```

#### Diagnóstico e correção

Em Python, `(None,) == (None,)` dá `True`, e `(None,) < (10,)` levanta `TypeError: '<' not supported between instances of 'NoneType' and 'int'`. Em SQL, `NULL = NULL` é *unknown*, o predicado só conserva as linhas em que avalia como verdadeiro, e o `ORDER BY` põe o `NULL` numa posição fixa da ordem. O código bruto ignorou os campos anuláveis (`siape_orientador`, `cr`) em todas as primitivas do Monitor.

1. Ao juntar `Aluno` pelo campo opcional `siape_orientador` (70% dos alunos têm `NULL`), a comparação `self._outer_key(outer_row) == self._inner_key(self._inner_row)` do nested-loop (e o dicionário `_outer_by_key` introduzido em `74ea456`) casava as chaves `None` dos dois lados e produzia 473.978 linhas, contra 634 no SQLite. Depois da correção, a bancada produziu 634 linhas, com as mesmas 225 leituras (`9b7f1ba`).
2. O `PartitionHashJoin` (`69a4cbd`) gravava nas partições todas as linhas com chave `NULL`. No par medido (`d7fbf6b^` contra `d7fbf6b`), as duas versões já devolviam o resultado correto, e descartar as linhas com `has_null(key)` antes de particionar reduziu as leituras de 564 para 132 (-76,6%) e as gravações de 532 para 72 (-86,5%) (`d7fbf6b`).
3. O sort-merge, a seleção por faixa e a ordenação falhavam com `TypeError`. Na ordenação externa, a chave virou `tuple((row[i] is not None, row[i]) for i in self._positions)`, que põe o `NULL` antes dos outros valores sem comparar `None` com números. Nas junções e nas seleções por faixa, as linhas com `has_null(key)` são descartadas (`9b7f1ba`, `ce6a089`, `290b1ed`).

### Caso 5: bloco de cabeçalho disputando frames do Buffer Pool (PR #32 e PR #64)

- **Prompts-chave:** [`ia-log/2026-11-02-arquivos-buffer.md`](ia-log/2026-11-02-arquivos-buffer.md) e [`ia-log/2026-11-17-cabecalho-em-memoria.md`](ia-log/2026-11-17-cabecalho-em-memoria.md)
- **Commit bruto inicial (`Origem: ai-raw`):** `a34acfd` (PR #32, onde `allocate` e `free` pediam o bloco 0 via `self.page(BlockId(file_id, 0), write=True)`)
- **Commit de reimplementação (`Origem: ai-raw`, issue #60):** `e01df57` (PR #64), refinado pelos commits `Origem: review` `353ced5`, `33ac7fa`, `3660631` e `a1dbb4e`

#### Fragmento bruto inicial (`git show a34acfd:minidb/buffer/pool.py`)

```python
    def allocate(self, file_id: int) -> BlockId:
        """Aloca um bloco zerado, reaproveitando a lista de blocos livres."""
        with self.page(BlockId(file_id, 0), write=True) as view:
            header = read_header(view)
            if header.first_free:
                # o bloco reaproveitado guarda o próximo livre: é pedido como qualquer página
                block = BlockId(file_id, header.first_free)
                with self.page(block, write=True) as free_view:
                    next_free = read_next_free(free_view)
                    free_view[:] = bytes(self.block_size)
                header = header._replace(first_free=next_free, free_count=header.free_count - 1)
            else:
                block = BlockId(file_id, header.num_blocks)
                self._new_block(block)
                header = header._replace(num_blocks=header.num_blocks + 1)
                self._num_blocks[file_id] = header.num_blocks
            write_header(view, header)
        return block
```

#### Diagnóstico e decisão

O prompt de `a34acfd` deixou em aberto em que área do pool ficaria a página de cabeçalho (bloco 0) de cada arquivo, e o código gerado a tratou como uma página comum da área do arquivo (`# DECISÃO: o cabeçalho também vai para a área padrão do arquivo`).

O caso foi investigado no PR #59 com $M = 16$. A [medição da issue #60](ia-log/2026-11-17-cabecalho-em-memoria.md) usa tabelas sintéticas de 123 e 411 blocos e 15 arquivos de partição em `Area.WORK`. Cada vez que uma partição alocava um bloco em `allocate()`, o bloco 0 dela entrava num dos 16 frames de `Area.WORK` com `write=True` e expulsava um bloco de dados de outra partição. Foram 1.729 leituras e 1.225 gravações, contra 1.192 e 688 sem a disputa pelos frames: 537 leituras e 537 gravações a mais.

Na issue #60, o grupo decidiu que o `BufferPool` lê o bloco 0 uma única vez em `open_file()` (contando 1 requisição e 1 falta), guarda o `Header` em `self._headers[file_id]`, fora dos frames, e só grava os cabeçalhos modificados (`self._dirty_headers`) em `force_write()` e `close()`. A implementação gerada é o `e01df57`, e as revisões `353ced5`, `33ac7fa`, `3660631` e `a1dbb4e` a refinaram.

### Caso 6: capacidade da folha pelo pior caso de `VARCHAR` e busca linear entre duplicatas na árvore B+ (PR #57)

- **Prompts-chave:** [`ia-log/2026-11-15-bplus-hash.md`](ia-log/2026-11-15-bplus-hash.md) e [`ia-log/2026-11-18-revisao-bplus-hash.md`](ia-log/2026-11-18-revisao-bplus-hash.md)
- **Commit bruto (`Origem: ai-raw`):** `1a39251` (`minidb/storage/bplus.py`)
- **Commits de correção (`Origem: review`):** `ed51b4c`, `9be02eb`, `76cc00f`, `adc1324` (PR #57) e `25c40ce` (PR #67)

#### Fragmento bruto (`git show 1a39251:minidb/storage/bplus.py`)

```python
        space = pool.block_size - _HEADER.size - 4  # cabeçalho do nó e da slotted page
        self._leaf_capacity = space // (max_encoded_size(schema) + 4)
        self._internal_capacity = space // (max_encoded_size(self.key_schema) + _CHILD.size + 4)
```

#### Diagnóstico e correção

1. No commit bruto, a capacidade de uma folha (`self._leaf_capacity`) era um número fixo de linhas, o espaço do bloco dividido por `max_encoded_size(schema) + 4`. A conta supõe que todo `VARCHAR` e toda lista multivalorada estão sempre no tamanho máximo do esquema (474 bytes em `Aluno`). Os registros codificados de `Aluno` têm cerca de metade disso, e as folhas se dividiam com menos de 50% dos 4 KB ocupados, o que inflava o número de folhas e o custo da varredura. A revisão `ed51b4c` passou a medir a capacidade em bytes (`self._leaf_capacity = space`), e `self._used(node)` soma `len(row) + 4` dos registros reais da folha, que se divide e se funde pela ocupação em bytes (`self._used(node) < self._minimum(node)`). O `25c40ce` simplificou a divisão para cortar a folha sempre em duas.
2. Numa árvore B+ organizada por um campo `NOT UNIQUE` (como `CR`), o índice secundário guarda uma referência lógica, e a busca percorria todos os registros empatados naquela chave para achar a PK, lendo mais blocos. A revisão `9be02eb` desempata a organização pela chave primária (`self.reference_schema` combina `fields` e `schema.key`), e `read(reference)` e `delete(reference)` acham o registro numa única descida de $h$ nós. Quantas dessas leituras vão ao disco depende dos acertos do pool.

### Como as decisões foram validadas

As revisões também foram feitas com assistência de IA. Os registros separam a sugestão gerada, a decisão do grupo e a evidência de validação quando o histórico permite atribuir cada etapa. No [log da revisão dos experimentos](ia-log/2026-11-20-revisao-experimentos.md), por exemplo, consta a sugestão de comparar o pai de cada correção com o commit corrigido, e o grupo autorizou as alterações e a rodada seguinte de revisão.

| Caso | Problema detectado e decisão técnica | Evidência de validação |
|---|---|---|
| Seleção | A revisão confrontou os dublês com as interfaces reais e adotou os caminhos de acesso da árvore B+ e do hash. | A bateria usa as classes de armazenamento reais e o SQLite. O estresse confirma a mesma resposta com menos leituras. |
| Particionamento de hash | A revisão confrontou as gravações e as listas fora do pool com o limite de frames. A implementação passou a usar o escritor pinado. | O teste verifica gravação única por bloco de partição. O estresse compara `1ae47ae^` com `1ae47ae`. |
| Ordenação e scan | O perfil de alocações e a inspeção do cursor acharam as cópias retidas. A revisão também exigiu preservar a ordem física das runs. | O teste de scan verifica que os registros pendentes são liberados. O estresse de tamanho variável confere a ordem, e o caso multipassado compara a memória amostrada. |
| Chaves nulas | O resultado de referência e as exceções revelaram a diferença de semântica. As correções tiram as chaves nulas das comparações e definem sua posição na ordenação. | A bateria compara cardinalidade e checksum com o SQLite e verifica a ordem nos casos de ordenação. |
| Cabeçalho | O grupo discutiu na issue #60 manter o cabeçalho com o arquivo aberto e pediu a implementação. A primeira saída dessa solução é `ai-raw`, e o histórico separa seus refinamentos de revisão. | A medição sintética mantém os 549 blocos de partição nos dois lados, com 537 leituras e 537 gravações a menos. |
| Árvore B+ | A revisão adotou a ocupação pelos bytes reais e o desempate da referência pela chave primária. | Os testes de registros variáveis e de referência lógica verificam que as linhas se preservam e que a busca faz uma descida. |

## 3. Revisão de design e de legibilidade

Parte da revisão mexeu em código que já estava correto. Todo integrante precisava conseguir ler e explicar o código entregue, e por isso o grupo também corrigiu hierarquias de classe que afirmavam algo falso e trechos que funcionavam mas exigiam uma pausa para entender. Nessas correções o comportamento não podia mudar, e cada commit diz como isso foi conferido.

### Caso 7: herança entre as políticas LRU e MRU (PR #36)

- **Prompt-chave:** [`ia-log/2026-11-02-arquivos-buffer.md`](ia-log/2026-11-02-arquivos-buffer.md)  
  > *"Em `minidb/buffer/`, as políticas LRU e MRU, implementando o `ReplacementPolicy` de `pool.py`."*
- **Commit bruto (`Origem: ai-raw`):** `a34acfd` (`minidb/buffer/policies.py`)
- **Commit de correção (`Origem: review`):** `643dabf` (PR #36)

#### Fragmento bruto (`git show a34acfd:minidb/buffer/policies.py`)

```python
class LRU:
    """Expulsa o frame usado há mais tempo."""

    def __init__(self) -> None:
        # dict como conjunto ordenado: do frame usado há mais tempo ao usado por último
        self._order: dict[int, None] = {}

    def access(self, frame: int) -> None:
        """Move o frame para o fim da ordem de uso."""
        self._order.pop(frame, None)
        self._order[frame] = None

    def evict(self, candidates: set[int]) -> int:
        """O candidato usado há mais tempo."""
        return next(f for f in self._order if f in candidates)


class MRU(LRU):
    """Expulsa o frame usado por último; mesma ordem de uso da LRU, lida pela outra ponta."""

    def evict(self, candidates: set[int]) -> int:
        """O candidato usado por último."""
        return next(f for f in reversed(self._order) if f in candidates)
```

#### Diagnóstico e correção

As duas políticas guardam a mesma ordem de uso dos frames e só escolhem a vítima em pontas opostas: a LRU expulsa o frame usado há mais tempo, e a MRU, o usado por último. Para reaproveitar o `access`, o código gerado fazia a `MRU` herdar da `LRU`. Em Python, herdar é declarar que toda MRU é uma LRU, então `isinstance(MRU(), LRU)` dava `True`, e um trecho que conferisse o tipo para tratar a LRU receberia a política que faz o contrário. Nenhum trecho do repositório fazia essa checagem, e as contagens estavam certas. O problema estava no que a hierarquia dizia a quem lesse o código.

A correção leva a ordem de uso para a base `_UsageOrder`, e LRU e MRU herdam dela, cada uma com o seu `evict`. O pool continua dependendo só do `Protocol` `ReplacementPolicy`.

```python
class _UsageOrder:
    """Ordem de uso dos frames, do usado há mais tempo ao usado por último."""

    def __init__(self) -> None:
        # dict como conjunto ordenado
        self._order: dict[int, None] = {}

    def access(self, frame: int) -> None:
        """Move o frame para o fim da ordem de uso."""
        self._order.pop(frame, None)
        self._order[frame] = None


class LRU(_UsageOrder):
    """Expulsa o frame usado há mais tempo."""

    def evict(self, candidates: set[int]) -> int:
        """O candidato usado há mais tempo."""
        return next(f for f in self._order if f in candidates)


class MRU(_UsageOrder):
    """Expulsa o frame usado por último."""

    def evict(self, candidates: set[int]) -> int:
        """O candidato usado por último."""
        return next(f for f in reversed(self._order) if f in candidates)
```

### Caso 8: trechos reescritos para leitura (PRs #36, #40, #41 e #69)

- **Prompts-chave:** [`ia-log/2026-11-02-arquivos-buffer.md`](ia-log/2026-11-02-arquivos-buffer.md), [`ia-log/2026-11-07-base-de-dados.md`](ia-log/2026-11-07-base-de-dados.md), [`ia-log/2026-11-12-registro-heap.md`](ia-log/2026-11-12-registro-heap.md), [`ia-log/2026-11-12-heap-remocao.md`](ia-log/2026-11-12-heap-remocao.md), [`ia-log/2026-11-12-catalogo.md`](ia-log/2026-11-12-catalogo.md) e [`ia-log/2026-11-20-experimentos.md`](ia-log/2026-11-20-experimentos.md)
- **Commits brutos (`Origem: ai-raw`):** `a34acfd`, `9ab42b8`, `a4975d6`, `c792f3a`, `63e477a`, `884e257` e `378fe40` (o `48b719d` também corrige a revisão `7279e98`)
- **Commits de correção (`Origem: review`):** `ac41012`, `74e5972`, `a0310a9` e `48b719d`

#### Fragmento bruto (`git show a34acfd:minidb/buffer/pool.py`)

```python
        stats = self._stats[frame.area]
        stats.requests += 1
        stats.hits += hit
        stats.misses += not hit
```

#### Diagnóstico e correção

Os contadores do pool somavam booleanos a inteiros. O código funciona porque `True` vale 1 em Python, mas quem lê `stats.misses += not hit` precisa parar para traduzir "soma 1 quando não foi acerto". O gerente de arquivos fazia o mesmo com os seeks, em linhas como `stats.read_seeks += seek and not write`. Em `ac41012`, um `if` passou a dizer qual contador sobe:

```python
        if hit:
            stats.hits += 1
        else:
            stats.misses += 1
```

O mesmo cuidado apareceu em outras revisões. Todas passaram pelo CI do PR (`ruff` e `pytest`), e nas duas maiores a garantia de que nada mudou veio também de uma comparação de saída:

| Commit | Antes | Depois | Como foi conferido |
|---|---|---|---|
| `ac41012` | contadores do pool e do gerente de arquivos somando booleanos | um `if` por contador | CI do PR #36 |
| `74e5972` | `generate()` com cerca de 170 linhas, funções aninhadas e sorteios repetidos | uma função por tabela (`_professors`, `_courses`, `_sections`, `_enroll`), e `generate()` com 63 linhas | a ordem dos sorteios é a mesma, e o teste da base versionada confirma que `base/` não mudou |
| `a0310a9` | o 8 de `len(encoded) + 8 > block_size` solto no código, e a soma `_HEADER.size + n * _SLOT.size` repetida umas 8 vezes | `max_record_size` e `_slot_offset`, com nome que diz o que calculam; docstrings de `HeapFile` que contradiziam o código corrigidas | CI do PR #40 |
| `48b719d` | `run_joins` montando, dentro do laço, uma lista de tuplas com operador, custo e lados de cada algoritmo | `JOIN_SCENARIOS`, `JOIN_ALGORITHMS` e as demais tabelas declaram a matriz de experimentos | a matriz numa base de 5% sai idêntica coluna por coluna, inclusive nos seeks |

## 4. Evidência dos testes de estresse (`results/estresse.csv`)

O script [`bench/stress.py`](bench/stress.py) executa 16 casos, comparando a versão anterior a cada correção (`antes`, extraída do Git com `git archive <commit> minidb`) com a versão corrigida (`depois`). Cada execução compara a contagem e a soma dos checksums das linhas com o resultado da mesma consulta no SQLite e, nos casos de ordenação, verifica também a ordem das chaves. Os dados de entrada e o número de frames são os mesmos nos dois lados de cada par.

| Caso de estresse | Primitiva | Condição / carga | Commit antes → depois | Correto antes → depois? | Leituras (antes → depois) | Gravações (antes → depois) | Memória `held_kib` (antes → depois) | Tempo em s (antes → depois) |
|---|---|---|---|---|---|---|---|---|
| `selecao-bplus` | `seleção` | Igualdade sobre a árvore B+ primária (`scale=0.5`) | `549affe` → `3f409c5`¹ | Sim → Sim | **659 → 3** (-99,5%) | 0 → 0 | 15 → 0 | 2,7 → 0,0 |
| `hash-overflow-longo` | `seleção` | 4 buckets para 10.000 alunos (`scale=0.5`) | `549affe` → `3f409c5`¹ | Sim → Sim | **453 → 112** (-75,3%) | 0 → 0 | 0 → 0 | 1,5 → 0,5 |
| `igualdade-para-no-registro` | `seleção` | DRE no meio do heap, sem índice (`scale=0.5`) | `0873e6e^` → `0873e6e` | Sim → Sim | **450 → 226** (-49,8%) | 0 → 0 | 0 → 0 | 1,9 → 1,2 |
| `faixa-cr-nulo` | `seleção` | `CR NULL` em 10% dos alunos (`scale=0.5`) | `ce6a089^` → `ce6a089` | **Não (`TypeError`)** → Sim | **Falhou → 450** | — → 0 | — → 214 | — → 3,0 |
| `nested-loop-chave-nula` | `nested-loop` | `orientador NULL` nos dois lados (`scale=0.05`) | `9b7f1ba^` → `9b7f1ba` | **Não (473.978 vs 634 linhas)** → Sim | 225 → 225 | 0 → 0 | 622 → 462 | **210,8 → 0,9** |
| `sort-merge-chave-nula` | `sort-merge` | `orientador NULL` na detalhe (`scale=0.05`) | `9b7f1ba^` → `9b7f1ba` | **Não (`TypeError`)** → Sim | **Falhou → 170** | — → 114 | — → 384 | — → 1,8 |
| `hash-chave-nula` | `partition-hash` | `orientador NULL` nos dois lados (`scale=0.05`) | `d7fbf6b^` → `d7fbf6b` | Sim → Sim | **564 → 132** (-76,6%) | **532 → 72** (-86,5%) | 292 → 276 | 4,8 → 1,4 |
| `hash-reparticiona` | `partition-hash` | Construção $> (M-1)^2$ blocos (`M=16, scale=0.5`) | `69a4cbd` → `3f409c5`¹ | Sim → Sim | **6.039 → 3.726** (-38,3%) | **5.357 → 3.044** (-43,2%) | 1.226 → 712 | 204,7 → 143,0 |
| `hash-particoes-em-listas` | `partition-hash` | `Turma ⋈ Inscrição` (`M=16, scale=0.5`) | `1ae47ae^` → `1ae47ae` | Sim → Sim | **2.208 → 1.501** (-32,0%) | **1.494 → 787** (-47,3%) | 670 → 723 | 93,1 → 71,0 |
| `hash-chave-frequente` | `partition-hash` | 10 valores de `cod_curso` na construção (`M=16`) | `69a4cbd` → `3f409c5`¹ | Sim → Sim | 1.580 → 1.669 (+5,6%)* | 1.519 → 1.638 | 710 → 914 | 25,2 → 21,4 |
| `hash-chaves-iguais` | `partition-hash` | Um único valor de `cod_curso` (*skew* extremo) | `69a4cbd` → `3f409c5`¹ | Sim → Sim | 1.353 → 1.353 | 962 → 962 | 593 → 668 | 19,2 → 15,2 |
| `ordenacao-multipassada` | `ordenação` | `Inscrição` com `M = 4` (`scale=0.5`, 712 blocos) | `26d74d9` → `3f409c5`¹ | Sim → Sim | 4.984 → 4.984 | 4.541 → 4.541 | **5.327 → 328** (-93,8%) | 351,9 → 230,9 |
| `ordenacao-entrada-em-listas` | `ordenação` | `Inscrição` com `M = 4` (`17e52c2^` vs `17e52c2`) | `17e52c2^` → `17e52c2` | Sim → Sim | 4.984 → 4.984 | 4.541 → 4.541 | **5.328 → 4.120** (-22,7%)** | 316,8 → 215,9 |
| `ordenacao-cr-nulo` | `ordenação` | `CR NULL` em 10% dos alunos (`scale=0.5`) | `290b1ed^` → `290b1ed` | **Não (`TypeError`)** → Sim | **Falhou → 1.839** | — → 1.421 | — → 368 | — → 19,1 |
| `ordenacao-tamanho-variavel` | `ordenação` | `Aluno` por `nome`, tamanho variável (`M = 4`) | `253e7cd^` → `253e7cd` | **Não (ordem quebrada)** → Sim | 3.294 → 3.307 | 3.016 → 3.029 | 655 → 419 | 41,6 → 37,2 |
| `sort-merge-m3` | `sort-merge` | Menor área de trabalho possível (`M = 3`) | `fed0252` → `3f409c5`¹ | Sim → Sim | 4.758 → 4.755 | 4.611 → 4.608 | 588 → 441 | 60,7 → 50,5 |

*\*`hash-chave-frequente`:* em `69a4cbd`, `insert()` reaproveitava lacunas de blocos anteriores das partições pelo mapa `_free_space`. Na versão posterior, cada partição usa `appender()` só no último bloco, pinado em `Area.WORK`, e termina em menos tempo (21,4 s contra 25,2 s).  
*\*\*Memória amostrada:* `held_kib` é o maior total amostrado de alocações rastreadas pelo `tracemalloc` com origem em `minidb/monitor` ou `minidb/storage`. `work_area_kib` é a capacidade dos frames de trabalho. Em `ordenacao-entrada-em-listas`, o par isola `17e52c2`. A referência de `ordenacao-multipassada` inclui a correção posterior `3bb2f1d`.

¹ O CSV histórico registra `HEAD` nesses sete resultados. `3f409c5` identifica o código versionado imediatamente anterior ao commit `59026cf`, que adicionou os números da revisão, e os dois têm o mesmo código em `minidb/` e `bench/`. Como o programa usa a árvore de trabalho para `HEAD`, o CSV não prova que a execução histórica rodou numa árvore limpa. A referência fixa identifica o código versionado para reexecução.

Os 16 casos posteriores satisfizeram o critério de correção, contra 11 dos anteriores. Sete pares comparam diretamente com a geração bruta, e os outros nove isolam uma correção diante do seu commit pai. A seleção na árvore B+ cai de 659 para 3 leituras com a mesma resposta, e a ordenação multipassada cai de 5.327 para 328 KiB em `held_kib` com a mesma E/S. A ordenação de registros variáveis recupera a ordem correta com 13 leituras e 13 gravações a mais. Em `hash-chave-frequente`, a E/S e a memória amostrada aumentam, apesar do tempo menor. Por isso os casos medem correção, E/S e memória de forma independente.

## 5. Lições

1. Quando uma primitiva e o teste dela são gerados na mesma sessão (`549affe`, `fed0252`, `69a4cbd`), os dublês do teste repetem as suposições erradas do código (`source.fields`, `iter_range`, `iter_bucket`). Os testes conferiam o código contra essas suposições, e só a execução das primitivas com `BPlusFile` e `HashFile` mostrou que as seleções caíam em scan.
2. Alguns defeitos de E/S devolvem exatamente as mesmas tuplas que o SQLite, e só aparecem na contagem de blocos. Os fins de partição sem pin (`69a4cbd` e `964d348`, corrigidos em `1ae47ae`) e o scan que não parava no registro UNIQUE (`549affe`, corrigido em `0873e6e`) apareceram ao comparar a medição com as fórmulas de Silberschatz e Elmasri em [`bench/costs.py`](bench/costs.py). O cabeçalho disputando frames (`a34acfd`, resolvido em `e01df57`) apareceu medindo as leituras e gravações extras na issue #60.
3. Mesmo quando o algoritmo respeita os $M$ frames, referências esquecidas em cursores esgotados (`HeapFile._pending`, de `c792f3a` a `3bb2f1d`) acumulam megabytes quando dezenas de runs ficam abertas ao mesmo tempo.
4. Nos Casos 7 e 8, o código gerado passava nos testes e ainda assim era difícil de explicar: uma hierarquia que afirmava algo falso, booleanos somados como inteiros, constantes sem nome, uma função de 170 linhas. Nas refatorações maiores, uma comparação de saída (a base versionada, a matriz de experimentos idêntica coluna por coluna) garantiu que ler melhor não mudou nenhum número.
