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

## 1. Visão Geral e Rastreabilidade

O desenvolvimento da bancada seguiu uma disciplina estrita de auditoria sobre o código gerado por modelos de linguagem (Claude Opus 5.5, Claude Sonnet 5.5, Claude Opus 4.6, Gemini 2.5 Pro, GPT-6 e GPT-5.6 Sol via Claude Code, Antigravity e Codex):

1. **Registro de prompts (`ia-log/`):** todos os 16 registros de geração e sessão de revisão foram arquivados cronologicamente em [`ia-log/`](ia-log/) com ferramenta, modelo, data, issue/PR e prompt literal.
2. **Saída bruta intacta (`Origem: ai-raw`):** toda geração inicial da IA foi commitada exatamente como devolvida pelo modelo, sem edições manuais, identificada no rodapé do commit pelo trailer `Origem: ai-raw` e `Prompt: ia-log/...` (**21 commits** no histórico; consulte `git log --grep="^Origem: ai-raw"`).
3. **Revisão atômica (`Origem: review`):** os commits `Origem: review` registram correções, validações e refinamentos. O trailer `Corrige:` identifica os commits afetados, incluindo revisões intermediárias (**96 commits** de revisão; consulte `git log --grep="^Origem: review"`). *Squash merge* foi desativado nos Pull Requests para preservar o grafo de autoria.
4. **Verificação contínua e estresse (`bench/stress.py`):** além das 86 funções de teste automatizadas que totalizam **151 casos executados no `pytest`** (incluindo testes baseados em propriedades com Hypothesis e validação de multiconjunto contra SQLite), o script [`bench/stress.py`](bench/stress.py) extrai via `git archive` a árvore `minidb/` dos commits antigos, executa 16 casos-limite na versão anterior à correção (`antes`) e na versão refatorada (`depois`) e grava [`results/estresse.csv`](results/estresse.csv).

---

## 2. Code Review Crítico: Prompts-Chave, Código Bruto e Refatoração

Abaixo estão os seis casos mais representativos em que o código bruto gerado pela IA (e, quando aplicável, uma primeira tentativa de revisão intermediária) violava invariantes de bancos de dados, apresentava complexidade de E/S incorreta, retinha memória fora do Buffer Pool ou produzia resultados divergentes do SQLite. Todos os fragmentos de código abaixo podem ser verificados diretamente com `git show <commit>:<arquivo>`.

---

### Caso 1 — Acoplamento com Dublês de Teste (*Mocks*) e Queda Silenciosa para Scan em B+ e Hash (PR #66)

- **Prompt-chave:** [`ia-log/2026-11-15-selecoes-monitor.md`](ia-log/2026-11-15-selecoes-monitor.md)  
  > *"Conclua a issue #30 implementando as seleções do Mini Monitor (`EqualitySelection` e `RangeSelection`) com `open/next/close` e o reuso da organização primária nas junções (`SortMergeJoin` e `PartitionHashJoin`). Nas seleções, cubra igualdade em campo UNIQUE e faixa em campos UNIQUE e NOT UNIQUE. Exercite os cenários sem índice (scan), com organização primária apropriada e com índice secundário (resolvendo postings físicos `RecordId` e lógicos). Hash acelera igualdade e cai para scan em faixa; B+ fornece faixa ordenada via `iter_range`..."*
- **Commit bruto (`Origem: ai-raw`):** `549affe` (`minidb/monitor/selection.py` e `minidb/monitor/join.py`)
- **Commits de correção (`Origem: review`):** `0873e6e`, `4b47e01`, `14eaf25` e `1ae47ae` (PR #66)

#### Dois recortes literais de `549affe:minidb/monitor/selection.py`

Os recortes mostram `open()` e `_scan()`. O cabeçalho da classe, o construtor e os demais métodos ficam fora desses recortes.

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

#### Diagnóstico do Code Review e Justificativa da Refatoração

1. **Incompatibilidade de interface com o armazenamento real (`14eaf25`, `1ae47ae`):** a IA escreveu os testes de `selection.py` e `join.py` contra classes dublês (`_OrderedPrimaryStub`, `_HashPrimaryStub`) que tinham atributos e métodos inventados (`source.fields`, `iter_range`, `iter_bucket`, `bucket_blocks`). Nas classes reais de armazenamento (`BPlusFile` e `HashFile`, implementadas no PR #57), os campos da chave ficam em `source.key_schema.key` e a faixa ordenada chama-se `find_ordered`. Como `getattr(self.source, "fields", None)` devolvia `None` nas estruturas reais, **toda seleção por igualdade ou faixa sobre árvore B+ primária ou hash estático caía silenciosamente no ramo `else` (`self._scan()`)**, lendo o arquivo inteiro ($b_r$ blocos) em vez de descer a árvore ($h$ blocos) ou acessar o bucket.
2. **Cadeia de overflow do hash e resolução de referências (`14eaf25`):** a igualdade sobre hash e índice secundário passou a usar `find_all(self.value)`, que percorre toda a cadeia de overflow do bucket, e `self.source.read(reference)`, que resolve diretamente tanto `RecordId` físico quanto chave lógica da B+ primária.
3. **Varredura linear sem parada em atributo UNIQUE (`0873e6e`):** em `_scan()` acima, após encontrar o único registro correspondente ao campo UNIQUE (`DRE`), o gerador fazia `yield row` mas **não encerrava a varredura**, lendo inutilmente a segunda metade do heap.

#### Código refatorado (`minidb/monitor/selection.py` após `0873e6e` e `14eaf25`)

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

- **Impacto medido no estresse:**
  - `selecao-bplus` (igualdade na B+ primária): caiu de **659 leituras** (scan completo) para **3 leituras** (altura $h = 3$ da árvore).
  - `hash-overflow-longo` (4 buckets para 10.000 alunos): caiu de **453 leituras** (scan do arquivo) para **112 leituras** (apenas a cadeia de overflow do bucket alvo).
  - `igualdade-para-no-registro` (DRE no meio do heap sem índice): caiu de **450 leituras** ($b_r$) para **226 leituras** ($\lceil b_r / 2 \rceil$).

---

### Caso 2 — Expulsão Prematura de Fins de Partição e Listas Fora do Pool no Partition-Hash Join (PR #66 e PR #69)

- **Prompt-chave:** [`ia-log/2026-11-15-partition-hash-join.md`](ia-log/2026-11-15-partition-hash-join.md)  
  > *"Continue a issue #30 com o partition-hash join. Use M-1 partições por nível, materializadas como HeapFile em Area.WORK e acessadas apenas pelo BufferPool. A bancada deve escolher explicitamente qual lado é a relação de construção. Quando uma partição da construção tiver no máximo M-1 blocos, carregue somente essa partição em uma tabela hash em memória e sonde a partição correspondente do outro lado..."*
- **Commits brutos (`Origem: ai-raw`):** `69a4cbd` (`minidb/monitor/join.py`) e `d7282e4` ($n_h = 0$ quando a construção cabe na memória)
- **Commits de revisão (`Origem: review`):** `964d348` (revisão intermediária que introduziu listas fora do pool), `251309d` e `1ae47ae` (correção definitiva com escritor pinado)

#### Fragmento bruto devolvido pela IA (`git show 69a4cbd:minidb/monitor/join.py`)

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

#### Fragmento da revisão intermediária que tentou corrigir com listas em memória (`git show 964d348:minidb/monitor/join.py`)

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

#### Diagnóstico do Code Review e Justificativa da Refatoração

1. **No código bruto (`69a4cbd`):** cada linha lida da entrada chamava `partitions[partition].insert(row)` sem manter o último bloco da partição pinado, além de ler e gravar o bloco 0 (cabeçalho) a cada alocação de bloco novo. Com $M = 16$ frames em `Area.WORK` e 15 partições abertas, os blocos finais das partições eram constantemente despinados, expulsos pela política LRU e relidos/regravados a cada nova linha.
2. **Na tentativa intermediária (`964d348`):** para reduzir expulsões, a primeira revisão criou `buffers: list[list[tuple]]` acumulando registros em listas Python fora do `BufferPool` e despejando-os em rajadas com `append()`. Na revisão do PR #59/#66 contra `bench/costs.py`, constatou-se que isso violava o invariante de que os buffers de saída das $M-1$ partições devem ser os próprios frames de `Area.WORK` (§7.1 do enunciado) e ainda gerava rajadas desalinhadas com os blocos físicos (`Turma ⋈ Inscrição` media 2.208 leituras e 1.494 gravações).
3. **Solução definitiva (`251309d` e `1ae47ae`):** foi implementado o context manager `HeapFile.appender()`, que mantém o último bloco de cada uma das $M-1$ partições **pinado no frame da `Area.WORK`** até encher, soltando o pin apenas ao alocar o bloco seguinte (que se torna imediatamente a vítima da expulsão). Além disso, em `d7282e4` (PR #69), adicionou-se a otimização do livro (Silberschatz p. 717, $n_h = 0$): quando a relação de construção inteira já cabe em $M-1$ blocos (ex.: `Curso`), o algoritmo constrói a tabela hash em memória sem criar arquivos de partição.

#### Código refatorado (`minidb/monitor/join.py` após `1ae47ae`)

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

- **Impacto medido no estresse:**
  - `hash-reparticiona` (`69a4cbd` bruto vs. a versão de referência `3f409c5`, construção $> (M-1)^2$ blocos): leituras caíram de **6.039 para 3.726** (-38,3%) e gravações de **5.357 para 3.044** (-43,2%).
  - `hash-particoes-em-listas` (`1ae47ae^` vs. `1ae47ae`, `Turma ⋈ Inscrição` com $M = 16$): leituras caíram de **2.208 para 1.501** (-32,0%) e gravações de **1.494 para 787** (-47,3%).

---

### Caso 3 — Retenção de Memória em `HeapFile.scan` e Quebra de Ordem Física na Ordenação Externa (PR #66 e PR #69)

- **Prompt-chave:** [`ia-log/2026-11-15-ordenacao-externa.md`](ia-log/2026-11-15-ordenacao-externa.md)  
  > *"Inicie a issue #30 pela ordenação externa usada pelo sort-merge. Implemente uma primitiva open/next/close que receba uma fonte do armazenamento e campos de ordenação. Cada run inicial pode manter em memória no máximo os registros de M blocos da entrada, onde M é o número de frames da área WORK. Grave runs como arquivos do disco simulado usando HeapFile configurado para Area.WORK. Intercale no máximo M-1 runs por vez..."*
- **Commits brutos (`Origem: ai-raw`):** `26d74d9` (`minidb/monitor/sort.py`) e `c792f3a` (`minidb/storage/heap.py`)
- **Commits de correção (`Origem: review`):** `253e7cd`, `17e52c2` (PR #66) e `3bb2f1d` (PR #69)

#### Fragmentos brutos devolvidos pela IA (`git show 26d74d9:minidb/monitor/sort.py` e `git show c792f3a:minidb/storage/heap.py`)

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

#### Diagnóstico do Code Review e Justificativa da Refatoração

1. **Corrupção da ordem física das runs com registros de tamanho variável (`253e7cd`):** ao gravar uma run ordenada com `run.insert(row)`, o `HeapFile` procurava no mapa de espaço livre (`_free_space`) o **primeiro bloco** onde o registro coubesse. Quando um registro grande não cabia no bloco $k$ (alocando o bloco $k+1$) e, mais adiante na ordem de chave, surgia um registro curto (ex.: nome curto em `VARCHAR`), `insert()` encaixava o registro curto na sobra do bloco $k$ anterior! Quando a fase de intercalação lia a run com `scan()` na ordem física dos blocos ($1, 2, \dots$), a sequência saía fora de ordem. A correção passou a gravar runs sequencialmente no último bloco via `run.appender()`.
2. **Retenção de 113 blocos em `HeapFile._pending` após o fim do scan (`3bb2f1d`):** ao medir a memória no teste de estresse `ordenacao-multipassada` ($M = 4$, área de trabalho de 16 KiB), o `tracemalloc` acusou **5.327 KiB** retidos. O perfil revelou que, ao chegar ao fim do arquivo (`self._next_block >= self.pool.num_blocks(file_id)`), `HeapFile.scan()` retornava `None` mas mantinha em `self._pending` a cópia de todos os registros do último bloco lido. Como uma passada de intercalação só fecha os objetos `HeapFile` das 113 runs ao final da passada, 113 blocos (9.865 registros) continuavam alocados na memória Python fora do pool. Limpar `self._pending, self._pending_index = [], 0` antes do `return None` reduziu a memória retida para **328 KiB** (-93,8%).
3. **Leitura da entrada pela área de trabalho (`17e52c2`):** o código bruto lia os blocos da entrada pela `Area.DATA` enquanto copiava $M$ blocos para listas Python fora da `Area.WORK`. A refatoração passou a ler a entrada pela própria `Area.WORK` (`block_groups(self.source, run_blocks, Area.WORK)`).

---

### Caso 4 — Semântica Trivalente de `NULL` Violada nas Junções, Seleções e Ordenação (PR #66)

- **Prompts-chave:** [`ia-log/2026-11-15-joins-nested-sort.md`](ia-log/2026-11-15-joins-nested-sort.md), [`ia-log/2026-11-15-partition-hash-join.md`](ia-log/2026-11-15-partition-hash-join.md), [`ia-log/2026-11-15-selecoes-monitor.md`](ia-log/2026-11-15-selecoes-monitor.md) e [`ia-log/2026-11-15-ordenacao-externa.md`](ia-log/2026-11-15-ordenacao-externa.md)
- **Commits brutos (`Origem: ai-raw`):** `fed0252`, `69a4cbd`, `549affe` e `26d74d9`
- **Commits de correção (`Origem: review`):** `9b7f1ba`, `d7fbf6b`, `ce6a089` e `290b1ed` (PR #66)

#### Fragmentos brutos devolvidos pela IA (`git show fed0252:minidb/monitor/join.py` e `git show 549affe:minidb/monitor/selection.py`)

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

#### Diagnóstico do Code Review e Justificativa da Refatoração

Em Python, `(None,) == (None,)` avalia para `True`, enquanto `(None,) < (10,)` levanta `TypeError: '<' not supported between instances of 'NoneType' and 'int'`. Em SQL, `NULL = NULL` é *unknown* e o predicado só conserva linhas quando avalia como verdadeiro e `NULL` possui ordem total em `ORDER BY`. O código bruto da IA ignorou campos anuláveis (`siape_orientador`, `cr`) em todas as primitivas do Monitor:

1. **Produto cartesiano espúrio no Nested-Loop (`9b7f1ba`):** ao juntar `Aluno` pelo campo opcional `siape_orientador` (70% dos alunos têm `NULL`), a comparação `self._outer_key(outer_row) == self._inner_key(self._inner_row)` (e o dicionário `_outer_by_key` introduzido em `74ea456`) casava as chaves `None` da externa com as chaves `None` da interna, produzindo **473.978 linhas**, contra **634** na referência SQLite. Depois da correção, a bancada produziu 634 linhas. Ambas as versões registraram 225 leituras.
2. **Particionamento inútil de chaves nulas no Hash Join (`d7fbf6b`):** o `PartitionHashJoin` (`69a4cbd`) gravava nas partições em disco todas as linhas com chave `NULL` e podia fazer comparações indevidas entre chaves nulas. No par medido (`d7fbf6b^` → `d7fbf6b`), ambas as versões já devolviam o resultado correto. Descartar linhas com `has_null(key)` antes de particionar reduziu as leituras de **564 para 132** (-76,6%) e as gravações de **532 para 72** (-86,5%).
3. **Falha com `TypeError` no Sort-Merge, Faixa e Ordenação (`9b7f1ba`, `ce6a089`, `290b1ed`):** na ordenação externa, a chave foi normalizada para `tuple((row[i] is not None, row[i]) for i in self._positions)`, posicionando `NULL` antes dos valores escalares sem comparar `None` com números. Nas junções e seleções de faixa, linhas com `has_null(key)` são descartadas.

---

### Caso 5 — Bloco de Cabeçalho Competindo por Frames do Buffer Pool (PR #32 → PR #64)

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

#### Diagnóstico do Code Review e Justificativa da Refatoração

No commit bruto `a34acfd`, o prompt deixou em aberto em qual área do pool ficaria a página de cabeçalho (bloco 0) de cada arquivo, e a IA a colocou como uma página comum na área padrão do arquivo (`# DECISÃO: o cabeçalho também vai para a área padrão do arquivo`).

O caso foi investigado no PR #59 com $M = 16$. A [medição da issue #60](ia-log/2026-11-17-cabecalho-em-memoria.md) usa tabelas sintéticas de 123 e 411 blocos e 15 arquivos de partição em `Area.WORK`. Toda vez que uma partição alocava um bloco novo em `allocate()`, o bloco 0 daquela partição entrava em um dos 16 frames de `Area.WORK` com `write=True`, expulsando um bloco de dados de outra partição e gerando **537 leituras e 537 gravações físicas extras** (1.729 leituras e 1.225 gravações medidas contra 1.192 e 688 sem a contenção de cabeçalhos).

Por decisão de projeto na issue #60 (`e01df57` e revisões `353ced5`, `33ac7fa`, `3660631`, `a1dbb4e`), o `BufferPool` passou a ler o bloco 0 uma única vez em `open_file()` (contando 1 requisição e 1 falta), mantendo o `Header` aberto em `self._headers[file_id]` fora dos frames e gravando os cabeçalhos modificados (`self._dirty_headers`) apenas em `force_write()` e `close()`.

---

### Caso 6 — Capacidade Fixa pelo Pior Caso de `VARCHAR` e Busca Linear de Duplicatas na Árvore B+ (PR #57)

- **Prompts-chave:** [`ia-log/2026-11-15-bplus-hash.md`](ia-log/2026-11-15-bplus-hash.md) e [`ia-log/2026-11-18-revisao-bplus-hash.md`](ia-log/2026-11-18-revisao-bplus-hash.md)
- **Commit bruto (`Origem: ai-raw`):** `1a39251` (`minidb/storage/bplus.py`)
- **Commits de correção (`Origem: review`):** `ed51b4c`, `9be02eb`, `76cc00f`, `adc1324` (PR #57) e `25c40ce` (PR #67)

#### Fragmento bruto devolvido pela IA (`git show 1a39251:minidb/storage/bplus.py`)

```python
        space = pool.block_size - _HEADER.size - 4  # cabeçalho do nó e da slotted page
        self._leaf_capacity = space // (max_encoded_size(schema) + 4)
        self._internal_capacity = space // (max_encoded_size(self.key_schema) + _CHILD.size + 4)
```

#### Diagnóstico do Code Review e Justificativa da Refatoração

1. **Folhas subutilizadas por reserva do tamanho máximo de `VARCHAR` (`ed51b4c`, `25c40ce`):** no commit bruto `1a39251`, a capacidade de uma folha (`self._leaf_capacity`) era um número fixo de linhas calculado dividindo o espaço do bloco por `max_encoded_size(schema) + 4` — isto é, supondo que todo campo `VARCHAR` e toda lista multivalorada estivessem sempre preenchidos até o limite máximo do esquema (474 bytes em `Aluno`). Na prática, os registros codificados de `Aluno` têm cerca de metade desse tamanho, de modo que as folhas sofriam *split* com menos de 50% dos 4 KB ocupados, inflando o número de blocos de folha e o custo de varredura. A revisão `ed51b4c` alterou `self._leaf_capacity = space` (em bytes) e `self._used(node)` para somar `len(row) + 4` dos registros reais da folha, dividindo e fundindo folhas pela ocupação em bytes (`self._used(node) < self._minimum(node)`).
2. **Busca linear ao resolver referências lógicas em B+ `NOT UNIQUE` (`9be02eb`):** quando a tabela era organizada em árvore B+ por um campo `NOT UNIQUE` (como `CR`), o índice secundário guardava uma referência lógica e a busca percorria todos os registros empatados naquela chave para filtrar a PK, multiplicando as leituras de blocos. A revisão `9be02eb` passou a desempatar internamente a organização B+ `NOT UNIQUE` pela chave primária (`self.reference_schema` combinando `fields` + `schema.key`), permitindo que `read(reference)` e `delete(reference)` localizem o registro exato em uma única descida de $h$ nós. O custo físico depende dos acertos do pool.

---

### Como as decisões foram validadas

As revisões foram feitas com assistência de IA. Os registros distinguem a proposta do agente, a decisão do grupo e a evidência de validação quando o histórico permite atribuir cada etapa. No [log da revisão dos experimentos](ia-log/2026-11-20-revisao-experimentos.md), por exemplo, a IA propôs comparar o pai de cada correção com o commit corrigido, e o usuário autorizou as alterações e a rodada seguinte de revisão.

| Caso | Problema detectado e decisão técnica | Evidência de validação |
|---|---|---|
| Seleção | A revisão confrontou os dublês com as interfaces reais e adotou caminhos de acesso de B+ e hash. | A bateria usa as classes de armazenamento reais e o SQLite. O estresse confirma resposta igual com menos leituras. |
| Particionamento de hash | A revisão confrontou as gravações e as listas fora do pool com o limite de frames. A implementação passou a usar o escritor pinado. | O teste verifica gravação única por bloco de partição. O estresse isolado compara `1ae47ae^` com `1ae47ae`. |
| Ordenação e scan | O perfil de alocações e a inspeção do cursor identificaram as cópias retidas. A revisão também exigiu preservar a ordem física das runs. | O teste de scan verifica que os registros pendentes são liberados. O estresse de tamanho variável confere a ordem, e o caso multipassado compara a memória amostrada. |
| Chaves nulas | O resultado de referência e as exceções revelaram diferenças de semântica. As correções excluem chaves nulas das comparações SQL e definem sua posição na ordenação. | A bateria compara cardinalidade e checksum com SQLite e verifica a ordem nos casos de ordenação. |
| Cabeçalho | O grupo discutiu na issue #60 manter o cabeçalho com o arquivo aberto e solicitou a implementação. A primeira saída dessa solução é `ai-raw`; o histórico distingue seus refinamentos de revisão. | A medição sintética conserva 549 blocos de partição nos dois lados, com queda de 537 leituras e 537 gravações. |
| Árvore B+ | A revisão adotou ocupação por bytes reais e desempate da referência pela chave primária. | Os testes de registros variáveis e de referência lógica verificam preservação das linhas e busca em uma descida. |

---

## 3. Evidência dos Testes de Estresse (`results/estresse.csv`)

O script [`bench/stress.py`](bench/stress.py) executa 16 casos de estresse comparando a versão anterior a cada correção (`antes`, extraída do Git com `git archive <commit> minidb`) contra a versão corrigida (`depois`). Cada execução compara a contagem e a soma dos checksums das linhas com a referência SQLite. Nos casos de ordenação, o programa também verifica a ordem das chaves. Os dados de entrada e o número de frames são os mesmos nos dois lados de cada par.

| Caso de Estresse | Primitiva | Condição / Carga | Commit antes → depois | Correto antes → depois? | Leituras (Antes → Depois) | Gravações (Antes → Depois) | Memória `held_kib` (Antes → Depois) | Tempo (s) (Antes → Depois) |
|---|---|---|---|---|---|---|---|---|
| `selecao-bplus` | `seleção` | Igualdade sobre a B+ primária (`scale=0.5`) | `549affe` → `3f409c5`¹ | Sim → Sim | **659 → 3** (-99,5%) | 0 → 0 | 15 → 0 | 2,7 → 0,0 |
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

*\*Nota sobre `hash-chave-frequente`:* em `69a4cbd`, `insert()` reaproveitava lacunas de blocos anteriores das partições via `_free_space` map; na versão posterior, cada partição usa `appender()` estritamente no último bloco pinado em `Area.WORK`, concluindo em menos tempo (21,4 s vs. 25,2 s).
*\*\*Memória amostrada:* `held_kib` é o maior total amostrado de alocações rastreadas por `tracemalloc` com origem em `minidb/monitor` ou `minidb/storage`. `work_area_kib` é a capacidade dos frames de trabalho. Em `ordenacao-entrada-em-listas` o par isola `17e52c2`. A referência de `ordenacao-multipassada` inclui a correção posterior `3bb2f1d`.

¹ O CSV histórico registra `HEAD` nesses sete resultados. `3f409c5` identifica o código versionado imediatamente anterior ao commit `59026cf`, que adicionou os números da revisão. Os dois têm o mesmo código de `minidb/` e `bench/`. Como o programa usa a árvore de trabalho para `HEAD`, o CSV não permite provar que a execução histórica estava em uma árvore limpa. A referência fixa identifica o código versionado para reexecução.

**Interpretação dos pares.** Os 16 casos posteriores satisfizeram o critério de correção, ante 11 dos anteriores. Sete pares comparam diretamente com geração bruta e os outros nove isolam uma correção diante do seu commit pai. A seleção B+ reduz de 659 para 3 leituras mantendo a resposta. A ordenação multipassada reduz de 5.327 para 328 KiB em `held_kib` com a mesma E/S. A ordenação de registros variáveis recupera a ordem correta com 13 leituras e 13 gravações adicionais. Em `hash-chave-frequente`, E/S e memória amostrada aumentam apesar do menor tempo observado. Esses casos medem correção, E/S e memória de forma independente.

---

## 4. Síntese das Lições de Autoria

1. **Testes gerados pela mesma sessão de IA mascaram erros de integração:** quando a IA escreve uma primitiva e o respectivo teste unitário na mesma sessão (`549affe`, `fed0252`, `69a4cbd`), ela frequentemente cria *stubs* que espelham suas próprias suposições equivocadas (`source.fields`, `iter_range`, `iter_bucket`), atingindo 100% de aprovação nos testes unitários enquanto cai silenciosamente em *scan* com as classes reais (`BPlusFile` e `HashFile`).
2. **Fórmulas analíticas são o melhor oráculo de code review para SGBDs:** defeitos sutis de E/S — como cabeçalhos disputando frames com páginas de dados (`a34acfd` → `e01df57`), fins de partição sem pin (`69a4cbd` / `964d348` → `1ae47ae`) ou varredura linear que não para após achar chave UNIQUE (`549affe` → `0873e6e`) — devolvem exatamente as mesmas tuplas que o SQLite. Eles foram descobertos porque cada medição foi confrontada com as fórmulas fechadas de Silberschatz e Elmasri em [`bench/costs.py`](bench/costs.py).
3. **Limites de memória exigem auditoria de referências residuais:** mesmo quando o algoritmo principal respeita $M$ frames, referências esquecidas em cursores esgotados (`HeapFile._pending` em `c792f3a` → `3bb2f1d`) acumulam megabytes ao longo de dezenas de runs abertas simultaneamente.
