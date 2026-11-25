# Relatório de Uso de Inteligência Artificial e Code Review

## Folha de Rosto

**Universidade Federal do Rio de Janeiro (UFRJ)**  
**Construção de Bancos de Dados — Prof. Milton Ramirez**  
**Avaliação 2:** Indexação e Processamento de Consultas — Bancada de Teste (`cbd-benchmark`)  
**Data:** Novembro de 2026  

| Nome Completo | DRE |
|---|---|
| Daniel Rebouças de Sousa Barros | `123273542` |
| Hugo Leandro Antunes | `123143543` |
| Jeson Wen Chen | `123051893` |
| João Batista Brasil Junior | `121091172` |
| Pedro Cintra Silveira | `123419342` |

---

## Sumário Executivo

Este relatório documenta integralmente o ciclo de geração assistida por Inteligência Artificial, auditoria humana (*Code Review*), bateria de testes (unitários, propriedades com Hypothesis, conformidade com SQLite e testes de estresse) e análise crítica de autoria da bancada `cbd-benchmark`, em cumprimento à **Seção 7.2 (item 3)** do enunciado da Avaliação 2.

Para garantir rastreabilidade auditável linha a linha no Git:
- **16 arquivos de log de prompts** foram registrados em [`ia-log/`](ia-log/), contendo ferramenta, modelo, data, issue/PR vinculado e o prompt literal enviado à IA.
- **21 commits brutos (`Origem: ai-raw`)** registram no histórico do Git o código exatamente como devolvido pela IA, antes de qualquer intervenção manual (`git log --grep="^Origem: ai-raw"`).
- **96 commits de revisão (`Origem: review`)** registram individualmente cada defeito identificado no código da IA, o método de detecção, o invariante violado e o trailer `Corrige: <hash>` apontando para o commit corrigido (`git log --grep="^Origem: review"`).
- **Squash merge foi desativado** nos Pull Requests para preservar o grafo de commits entre o código bruto e as refatorações.
- O arquivo [`POST_MORTEM.md`](POST_MORTEM.md) encontra-se na raiz do repositório.

---

## 1. Log dos Prompts Utilizados e Código Bruto Gerado (`§7.2, item 3.a`)

### 1.1 Índice Cronológico de Sessões, Prompts e Pull Requests (`ia-log/`)

| # | Data | Arquivo em `ia-log/` | Ferramenta / Modelo | PR | Escopo / Componente | Commits `Origem: ai-raw` (21 total) |
|---|---|---|---|---|---|---|
| 1 | 2026-11-02 | [`2026-11-02-arquivos-buffer.md`](ia-log/2026-11-02-arquivos-buffer.md) | Claude Code / Claude Opus 5.5 | #26, #32 | Interface `BlockId`, `FileManager` (blocos de tamanho fixo, cabeçalho, lista livre, seeks) e `BufferPool` (áreas `DATA`, `INDEX`, `CATALOG`, `WORK`, pin/unpin/dirty, políticas LRU e MRU). | `8725a31`, `9ab42b8`, `ac00da0`, `a34acfd` |
| 2 | 2026-11-07 | [`2026-11-07-base-de-dados.md`](ia-log/2026-11-07-base-de-dados.md) | Claude Code / Claude Opus 5.5 | #37 | Vocabulário de esquema (`INT`, `REAL`, `DATE`, `CHAR`, `VARCHAR`, multivalorados), gerador determinístico Faker `pt_BR` (`seed=1`), exportação CSV em `base/` e referência SQLite. | `a4975d6`, `c64330c`, `fa9f016` |
| 3 | 2026-11-12 | [`2026-11-12-registro-heap.md`](ia-log/2026-11-12-registro-heap.md) | ChatGPT Codex Native2 / GPT-5.6 Sol | #40 | `RecordId`, serialização binária com *null bitmap*, `SlottedPage` e primeiro `HeapFile` com `insert` e `scan`. | `c792f3a` |
| 4 | 2026-11-12 | [`2026-11-12-heap-remocao.md`](ia-log/2026-11-12-heap-remocao.md) | ChatGPT Codex Native2 / GPT-5.6 Sol | #40 | Remoção com compactação imediata da slotted page preservando `RecordId`, e mapa de espaço livre (`_free_space`) reconstruído via `BufferPool`. | `63e477a` |
| 5 | 2026-11-12 | [`2026-11-12-catalogo.md`](ia-log/2026-11-12-catalogo.md) | Codex | #40 | Mini catálogo persistente (`Catalog`) armazenado em slotted pages no disco simulado e acessado exclusivamente pela área `Area.CATALOG`. | `884e257` |
| 6 | 2026-11-15 | [`2026-11-15-bancada-custos-runner.md`](ia-log/2026-11-15-bancada-custos-runner.md) | Antigravity / Claude Opus 4.6 & Gemini 2.5 Pro | #58 | Fórmulas analíticas de custo (`bench/costs.py`) com citações de Silberschatz e Elmasri, e orquestrador de medição (`bench/runner.py`). | `f06753f` |
| 7 | 2026-11-15 | [`2026-11-15-bplus-hash.md`](ia-log/2026-11-15-bplus-hash.md) | Codex / GPT-6 | #57 | Árvore B+ primária (`BPlusFile`) e índice secundário (`BPlusIndex`), Hash estático primário (`HashFile`) e índice secundário (`HashIndex`). | `1a39251` |
| 8 | 2026-11-15 | [`2026-11-15-ordenacao-externa.md`](ia-log/2026-11-15-ordenacao-externa.md) | Antigravity | #66 | Ordenação externa (`ExternalSort`) em runs de $M$ blocos e intercalação de ordem $M-1$ em `Area.WORK`. | `26d74d9` |
| 9 | 2026-11-15 | [`2026-11-15-joins-nested-sort.md`](ia-log/2026-11-15-joins-nested-sort.md) | Antigravity | #66 | `BlockNestedLoopJoin` (grupos de $M-2$ blocos) e `SortMergeJoin` mestre-detalhe como iteradores `open/next/close`. | `fed0252` |
| 10 | 2026-11-15 | [`2026-11-15-partition-hash-join.md`](ia-log/2026-11-15-partition-hash-join.md) | Antigravity | #66 | `PartitionHashJoin` com $M-1$ partições em `Area.WORK`, reparticionamento recursivo e *fallback* para nested-loop em caso de *skew*. | `69a4cbd` |
| 11 | 2026-11-15 | [`2026-11-15-selecoes-monitor.md`](ia-log/2026-11-15-selecoes-monitor.md) | Antigravity | #66 | `EqualitySelection` e `RangeSelection`, resolução de ponteiros físicos/lógicos e reuso de organização primária em `SortMergeJoin` e `PartitionHashJoin`. | `549affe` |
| 12 | 2026-11-17 | [`2026-11-17-cabecalho-em-memoria.md`](ia-log/2026-11-17-cabecalho-em-memoria.md) | Claude Code / Claude Opus 5.5 | #64 | Descritor/cabeçalho (bloco 0) do arquivo aberto mantido em memória no `BufferPool` (`self._headers`) fora dos frames de dados/trabalho (Issue #60). | `e01df57` |
| 13 | 2026-11-18 | [`2026-11-18-revisao-bplus-hash.md`](ia-log/2026-11-18-revisao-bplus-hash.md) | Codex / GPT-6 | #57 | Sessão de revisão do PR #57 da árvore B+ e hash estático: documentação e renumeração do ADR 0012 (as 4 correções de código entraram com `Origem: review`). | `afbdaa6` |
| 14 | 2026-11-20 | [`2026-11-20-experimentos.md`](ia-log/2026-11-20-experimentos.md) | Claude Code / Claude Opus 5.5 | #69 | Script da matriz de experimentos (`bench/experiments.py`), gráficos (`bench/plots.py`) e bateria de estresse (`bench/stress.py`). | `378fe40` |
| 15 | 2026-11-20 | [`2026-11-20-revisao-experimentos.md`](ia-log/2026-11-20-revisao-experimentos.md) | Claude Code / Claude Opus 5.5 & Sonnet 5.5 | #69 | Sort-merge lendo pelo índice secundário em `d` e `e`, hash join em memória quando a construção cabe em $M-1$ blocos ($n_h = 0$), termo $4n_h$, manutenção completa e perfil de memória `tracemalloc`. | `d7282e4` |
| 16 | 2026-11-21 | [`2026-11-21-refatoracao-bancada.md`](ia-log/2026-11-21-refatoracao-bancada.md) | Claude Code / Claude Opus 5.5 | #69 | Refatoração declarativa de `experiments.py`, `BufferPool.set_policy`, `HashIndex.entry_schema` e teste automatizado do `stress.py`. | `dd20090` |

---

### 1.2 Transcrição dos Prompts Literais e Amostras do Código Bruto (`Origem: ai-raw`)

Abaixo estão transcritos os prompts literais de todas as 16 sessões de [`ia-log/`](ia-log/), organizados por camada da arquitetura, acompanhados dos respectivos commits `Origem: ai-raw` e de trechos brutos reais extraídos com `git show <commit>:<arquivo>`.

#### A. Camada 4 — Gerente de Arquivos e Buffer Pool (`ia-log/2026-11-02-arquivos-buffer.md` e `2026-11-17-cabecalho-em-memoria.md`)

- **Prompt literal 1 — Interface e Gerente de Arquivos (`2026-11-02-arquivos-buffer.md`, Etapa 1 e 2):**
  > *"Implementar a parte 1 da bancada: gerente de arquivos (`minidb/files/`) e buffer pool (`minidb/buffer/`), junto com o usuário e com tom didático: ele quer aprender a matéria enquanto faz. Antes de tudo, leia `AGENTS.md`, `CONTEXT.md`, `ROADMAP.md`, `docs/adr/0002-um-arquivo-do-so-por-estrutura.md` e `docs/notas/pesquisa-padroes-python.md`.*
  > *Ordem sugerida:*
  > *1. Esqueleto do projeto (ainda não existe código): `pyproject.toml` para Python 3.12+ com uv, ruff e pytest (Hypothesis como dependência de teste), e um workflow do GitHub Actions com `ruff check`, `ruff format --check` e `pytest`. São commits do grupo, sem trailer `Origem:`.*
  > *2. Interface primeiro, num PR pequeno, para o resto do grupo já programar em cima dela: `BlockId(file_id, block_no)`, criar e abrir arquivo, alocar e liberar bloco, e `pool.page(block_id, write=False)` como context manager que entrega um `bytearray` do tamanho do bloco. O tamanho do bloco é parâmetro, nunca uma constante espalhada pelo código: o grupo ainda vai escolher entre 2, 4 e 8 KB.*
  > *3. Gerente de arquivos, conforme o ADR 0002: um arquivo do SO por estrutura, bloco n na posição `n × tamanho_do_bloco`, bloco 0 como cabeçalho, blocos livres em lista encadeada a partir dele. Contadores de leituras e gravações físicas, por arquivo e globais, separando acesso sequencial de seek (as definições estão em `CONTEXT.md`: o acesso anterior é o último do disco inteiro).*
  > *4. Buffer pool: número de páginas, blocos por página e áreas (dados, índices, catálogo, trabalho), pin/unpin pelo `with`, dirty ligado por `write=True`, write-back na expulsão e gravação forçada. Duas políticas de substituição atrás de um `Protocol` (o ROADMAP sugere LRU × MRU, pelo Silberschatz, seção 13.5.2, p. 608–609). Métricas: requisições, acertos, faltas, taxa de acerto, gravações na expulsão e gravações forçadas..."*

- **Prompt literal 2 — Buffer Pool e Cabeçalho (`2026-11-02-arquivos-buffer.md`, Etapa 3):**
  > *"Implemente o buffer pool da bancada (`minidb/buffer/`) e o formato do cabeçalho e da lista de blocos livres (`minidb/files/`). Antes de escrever código, leia `AGENTS.md`, `CONTEXT.md`, `docs/adr/0006-gerente-de-arquivos.md`, `docs/adr/0007-gerente-de-buffer-pool.md`, `docs/adr/0003-operacoes-de-arquivo-do-enunciado.md`, `docs/adr/0005-primitivas-do-monitor-como-iteradores.md`, `minidb/files/file_manager.py` e `minidb/buffer/pool.py`. As decisões estão nos dois primeiros ADRs; o código segue o que eles dizem, inclusive os exemplos numéricos, que devem sair iguais da implementação.*
  > *O que implementar:*
  > *1. Em `minidb/files/`, as funções que leem e escrevem os quatro campos do cabeçalho e o ponteiro para o próximo bloco livre dentro de um bloco. Todo deslocamento é checado contra o tamanho do bloco.*
  > *2. Em `minidb/buffer/`, as políticas LRU e MRU, implementando o `ReplacementPolicy` de `pool.py`.*
  > *3. O `BufferPool`, com a interface de `pool.py` exatamente como está: mesmos nomes, parâmetros e docstrings..."*

- **Prompt literal 3 — Cabeçalho do Arquivo Aberto em Memória (`2026-11-17-cabecalho-em-memoria.md`, Issue #60):**
  > *"Não podemos fazer a implementação agora? como aquele pR ja vai ter mudancas, sinto que nao tem problema ter conflito de merge. por mim, fariamos agora, a nao ser que estejamos dependendo deles."*

- **Commits `Origem: ai-raw`:** `8725a31` (interface), `9ab42b8` (`FileManager`), `ac00da0` (testes de arquivos), `a34acfd` (`BufferPool`, `LRU`, `MRU`, `header.py`), `e01df57` (cabeçalho em memória).
- **Código bruto gerado (`git show a34acfd:minidb/buffer/pool.py` — `allocate` carregando o bloco 0 como página do pool, o que disputava frames com páginas de dados/trabalho):**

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

#### B. Camada 3 — Registro, Slotted Page, Heap, Catálogo, Árvore B+ e Hash Estático (`ia-log/2026-11-12-*.md`, `2026-11-15-bplus-hash.md` e `2026-11-18-revisao-bplus-hash.md`)

- **Prompt literal 4 — Formato de Registro e Scan do Heap (`2026-11-12-registro-heap.md`):**
  > *"Implemente o primeiro recorte da issue #28. Antes de escrever código, leia `AGENTS.md`, `CONTEXT.md`, `ROADMAP.md`, `docs/adr/0003-operacoes-de-arquivo-do-enunciado.md`, `docs/adr/0004-slotted-page-para-todos-os-registros.md`, `minidb/storage/schema.py` e a interface atual do `BufferPool`.*
  > *O recorte deve entregar `RecordId` como o par número do bloco e número do slot, a codificação e decodificação de todos os tipos usados pela base, uma slotted page e um heap mínimo capaz de carregar registros e fazer `scan` registro a registro. O cursor não pode manter página pinada entre chamadas. Cada bloco do scan deve gerar uma única requisição ao pool, copiando os registros do bloco antes do unpin.*
  > *Decisões de formato: registros `unspanned`; inteiros e datas com 4 bytes, `REAL` com 8, `CHAR(n)` fixo com preenchimento zero, `VARCHAR` com par `(deslocamento, tamanho)` de 16 bits; null bitmap com um bit por campo; campo multivalorado como quantidade seguida por `(tamanho, bytes)` de cada item. A slotted page tem cabeçalho `(quantidade de slots, início dos registros)` e slots `(posição, tamanho)`, todos com inteiros de 16 bits. Registros crescem do fim do bloco para o início e o diretório de slots cresce do início para o fim. Todo deslocamento lido deve ser validado contra os limites do registro ou do bloco..."*

- **Prompt literal 5 — Remoção, Compactação e Espaço Livre do Heap (`2026-11-12-heap-remocao.md`):**
  > *"Continue a issue #28 a partir do primeiro scan de heap já implementado. Implemente remoção, compactação e gerência de espaço livre sem antecipar o catálogo.*
  > *Escolha um free-space map em memória, indexado pelo número do bloco e contendo quantos bytes cabem na próxima inserção. Atualize-o em insert/delete e reconstrua-o ao abrir o heap lendo cada slotted page pelo BufferPool. A reconstrução pertence à montagem da configuração, fora da medição.*
  > *Ao remover, mantenha o número dos slots dos registros vivos, marque o slot removido como livre e compacte imediatamente os bytes dos registros vivos para o fim da página. Inserções devem reaproveitar slots removidos e procurar primeiro um bloco existente que comporte o registro. Aloque novo bloco só quando nenhum bloco do mapa tiver espaço..."*

- **Prompt literal 6 — Catálogo Persistente (`2026-11-12-catalogo.md`):**
  > *"Continue a issue #28 depois da implementação de registro, heap, remoção, compactação e mapa de espaço livre. Implemente o mini catálogo como arquivo do disco simulado e garanta que toda leitura e gravação de metadados passe pelo BufferPool na área CATALOG.*
  > *O catálogo deve persistir o Schema completo da tabela, a organização primária, os campos e parâmetros da organização e a descrição dos índices secundários. Mantenha a implementação pequena e legível. Use slotted pages já existentes para os registros do catálogo e uma serialização determinística em JSON UTF-8..."*

- **Prompt literal 7 — Árvore B+, Hash Estático e Índices Secundários (`2026-11-15-bplus-hash.md`):**
  > *"Trabalhe nessa issue e crie testes unitários para conferir se o que criamos está adequado. Crie numa branch desginada com nome apropriado para tal issue."*

- **Prompt literal 8 — Revisão do PR #57 da Árvore B+ e Hash (`2026-11-18-revisao-bplus-hash.md`):**
  > *"Acho que fizeram um comentário no meu PR, quero que você resolva e atualize o PR, caso esteja tudo certo, dê o merge de acordo com outros PRs que foram feitos e mergeados (se é merge rebase etc, utilize o padrão já adotado)"*

- **Commits `Origem: ai-raw`:** `c792f3a` (`record.py`, `page.py`, `heap.py`), `63e477a` (remoção e `_free_space` no heap), `884e257` (`catalog.py`), `1a39251` (`bplus.py`, `static_hash.py`), `afbdaa6` (documentação da validação no ADR 0012).
- **Código bruto gerado (`git show c792f3a:minidb/storage/heap.py` — `scan` que retinha `self._pending` após o fim do arquivo):**

```python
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

            block_no = self._next_block
            self._next_block += 1
            with self.pool.page(BlockId(file_id, block_no)) as page:
                copied = records(page)
            self._pending = [(RecordId(block_no, slot_no), data) for slot_no, data in copied]
            self._pending_index = 0
```

#### C. Camada 2 — Mini Monitor: Ordenação Externa, Junções e Seleções (`ia-log/2026-11-15-*.md`)

- **Prompt literal 9 — Ordenação Externa (`2026-11-15-ordenacao-externa.md`):**
  > *"Inicie a issue #30 pela ordenação externa usada pelo sort-merge. Implemente uma primitiva open/next/close que receba uma fonte do armazenamento e campos de ordenação.*
  > *Cada run inicial pode manter em memória no máximo os registros de M blocos da entrada, onde M é o número de frames da área WORK. Grave runs como arquivos do disco simulado usando HeapFile configurado para Area.WORK. Intercale no máximo M-1 runs por vez, materializando passadas adicionais quando necessário.*
  > *Force a gravação e esvazie a área WORK entre fases para que a passada seguinte leia as runs do disco. Registre snapshots separados dos contadores para geração de runs e intercalação. O next deve devolver uma linha por vez da run final e o resultado não deve ser materializado em uma lista pelo operador..."*

- **Prompt literal 10 — Nested-Loop e Sort-Merge (`2026-11-15-joins-nested-sort.md`):**
  > *"Continue a issue #30 implementando as junções nested-loop em blocos e sort-merge para o caso obrigatório mestre-detalhe.*
  > *O nested-loop deve receber explicitamente relação externa e interna, copiar no máximo M-2 blocos da externa por grupo, reler a interna por grupo e devolver uma linha por next sem materializar o resultado.*
  > *O sort-merge deve reutilizar a ordenação externa já implementada. Para o caso obrigatório, considere a relação mestre no lado esquerdo com chave UNIQUE e faça streaming sobre todas as linhas repetidas da relação detalhe. Separe contadores das fases sort e join.*
  > *Quando os nomes dos campos de junção forem iguais, omita a segunda cópia da coluna no resultado, como em JOIN ... USING/NATURAL JOIN. Compare os resultados como multiconjunto com SQLite e teste o limite M-2 do nested-loop."*

- **Prompt literal 11 — Partition-Hash Join (`2026-11-15-partition-hash-join.md`):**
  > *"Continue a issue #30 com o partition-hash join. Use M-1 partições por nível, materializadas como HeapFile em Area.WORK e acessadas apenas pelo BufferPool.*
  > *A bancada deve escolher explicitamente qual lado é a relação de construção. Quando uma partição da construção tiver no máximo M-1 blocos, carregue somente essa partição em uma tabela hash em memória e sonde a partição correspondente do outro lado. Quando não couber, reparticione recursivamente com outro nível de hash.*
  > *Detecte skew quando o reparticionamento não reduz a maior partição e use nested-loop em blocos naquele par para garantir término sem exceder M frames. Separe contadores de partition e join, e não materialize o resultado..."*

- **Prompt literal 12 — Seleções e Reuso (`2026-11-15-selecoes-monitor.md`):**
  > *"Conclua a issue #30 implementando as seleções do Mini Monitor (`EqualitySelection` e `RangeSelection`) com `open/next/close` e o reuso da organização primária nas junções (`SortMergeJoin` e `PartitionHashJoin`).*
  > *Nas seleções, cubra igualdade em campo UNIQUE e faixa em campos UNIQUE e NOT UNIQUE. Exercite os cenários sem índice (scan), com organização primária apropriada e com índice secundário (resolvendo postings físicos `RecordId` e lógicos). Hash acelera igualdade e cai para scan em faixa; B+ fornece faixa ordenada via `iter_range`.*
  > *No `SortMergeJoin`, permita marcar explicitamente uma entrada B+ já organizada pelo campo da junção (`left_ordered`, `right_ordered`) e pule a ordenação desse lado. No `PartitionHashJoin`, permita reaproveitar dois hashes primários compatíveis (`reuse_primary_hash=True`), juntando buckets correspondentes sem a partição inicial e reparticionando em `WORK` apenas se um bucket de build exceder `M - 1` blocos..."*

- **Commits `Origem: ai-raw`:** `26d74d9` (`sort.py`), `fed0252` (`BlockNestedLoopJoin` e `SortMergeJoin`), `69a4cbd` (`PartitionHashJoin`), `549affe` (`selection.py` e reuso em `join.py`).
- **Fragmentos brutos completos:** ver **Seção 2 do [`POST_MORTEM.md`](POST_MORTEM.md)** (Casos 1 a 4), onde estão reproduzidos os trechos exatos extraídos de `549affe:minidb/monitor/selection.py`, `69a4cbd:minidb/monitor/join.py`, `fed0252:minidb/monitor/join.py` e `26d74d9:minidb/monitor/sort.py`.

#### D. Camada 1 — Bancada: Base, Custos, Orquestrador, Experimentos e Estresse (`ia-log/2026-11-07-*.md`, `2026-11-15-bancada-*.md`, `2026-11-20-*.md`, `2026-11-21-*.md`)

- **Prompt literal 13 — Base de Dados, Disciplinas e Versionamento (`2026-11-07-base-de-dados.md`, Etapas 1, 2 e 3):**
  - *Etapa 1:*
    > *"Implemente a base de dados de teste da issue #34: o vocabulário de tipos de campo, o esquema das tabelas, o gerador e a carga no SQLite como implementação de referência. Antes de escrever código, leia `AGENTS.md`, `CONTEXT.md`, `PROPOSTA.md` (seções 3.1, 5 e 6.4) e `docs/adr/0004-slotted-page-para-todos-os-registros.md`. Arquivos: `minidb/storage/schema.py`... `bench/schema.py`: as sete tabelas. `bench/generate.py`: `generate(seed, scale)`... `bench/reference.py`: gera o DDL do SQLite a partir do esquema... Tabelas e campos: Curso (10, fixo)... Professor (500, fixo)... Disciplina (25 por curso, 250, fixo)... Turma (5.000 × scale)... Aluno (20.000 × scale)... Detalhes_do_Aluno (um por aluno)... Inscrição (cerca de 200.000 × scale)..."* (texto integral de 40 linhas em [`ia-log/2026-11-07-base-de-dados.md`](ia-log/2026-11-07-base-de-dados.md)).
  - *Etapa 2:*
    > *"Duas mudanças no gerador da base: 1. Cada curso tem as suas 25 disciplinas, com nomes reais da área, em ordem de currículo: as engenharias compartilham um ciclo básico de 15 (Cálculo, Física, Álgebra Linear…) e têm 10 específicas; os cursos do Instituto de Matemática, de Computação, de Física, de Química e do Observatório compartilham um básico de exatas de 10 e têm 15 específicas. A ementa é uma frase em português montada a partir do nome da disciplina, com até 80 bytes, no lugar do texto em latim do Faker. 2. Um comando `python -m bench.export --seed 1 --scale 1 --out data` grava um CSV por tabela..."*
  - *Etapa 3:*
    > *"Versione a base gerada com a seed 1 e `scale` = 1 em CSV, numa pasta `base/` na raiz, e deixe bem documentado como reproduzi-la, num lugar que apareça logo no README. O arquivo SQLite não é versionado: é binário e sai dos CSVs. Os CSVs usam fim de linha `\n`, para o diff ser estável entre Windows e macOS..."*

- **Prompt literal 14 — Fórmulas de Custo e Orquestrador (`2026-11-15-bancada-custos-runner.md`, Issue #31):**
  > *"Boa, então vamos fazer essa issue #31. Vamos planejar-lo"*  
  > *"Beleza, vamos dar sequência para a issue, crie uma nova branch para essa tarefa."*  
  > (Acompanhado do plano aprovado com as 12 fórmulas de `bench/costs.py` e o protocolo `Operator` / `measure` de `bench/runner.py`, transcrito integralmente em [`ia-log/2026-11-15-bancada-custos-runner.md`](ia-log/2026-11-15-bancada-custos-runner.md)).

- **Prompt literal 15 — Matriz de Experimentos, Gráficos e Estresse (`2026-11-20-experimentos.md`, PR #69):**
  > *"Prazo: o professor adiou a entrega para 29/11/2026. Troque 22/11 por 29/11 em toda a documentação (procure com grep "22 de novembro\|22/11").*
  > *Tarefa: fechar o código da bancada. As camadas de arquivos, buffer, armazenamento e o Mini Monitor estão prontas e testadas. Faltam três partes, todas guiadas pela PROPOSTA.md e pelas fórmulas e algoritmos dos livros em livros/ (Elmasri & Navathe; Silberschatz, Korth & Sudarshan):*
  > *1. Script dos experimentos em bench/, reusando make_base_pool, measure, measure_occupancy, write_results e bench/costs.py. Ele monta as configurações dos cenários a–e da junção e a–c da seleção sobre as cinco organizações primárias, cobre os três tamanhos de junção e as seletividades de 1% e 50%, repete cada medição até a variação ficar abaixo de 5% (mínimo de três vezes), mede a ocupação antes e depois de uma carga de manutenção e grava os CSVs em results/, com o custo estimado ao lado do medido.*
  > *2. Gráficos de medido × estimado a partir desses CSVs.*
  > *3. Evidência de estresse de que o código refatorado supera o código bruto da IA (commits "Origem: ai-raw"), como pede o POST_MORTEM..."*

- **Prompt literal 16 — Revisão e Refatoração da Matriz de Experimentos (`2026-11-20-revisao-experimentos.md` e `2026-11-21-refatoracao-bancada.md`, PR #69):**
  > *"Faça todas as correções, de 1 a 8. / faça no repositorio normal. pode ignorar o que estava em proposta.md."* (e na segunda rodada: *"Sim, aplique"*)  
  > *"Essas mudanças mudariam a matriz e as rodadas que duram bastante tempo? se não eu faria elas? pensaria se o código de definir cada experimento não pode ficar mais organizado, talvez. / Fazer as três / o teste de estresse vai pro CI? acho que nao pecisa. ele nao é longo?"*

- **Commits `Origem: ai-raw`:** `a4975d6`, `c64330c`, `fa9f016`, `f06753f`, `378fe40`, `d7282e4`, `dd20090`.

---

## 2. Code Review do Código da IA (`§7.2, item 3.b`)

O grupo realizou **96 commits de revisão (`Origem: review`)** sobre os 21 commits brutos da IA. A auditoria foi guiada pelos sete pontos de atenção da **Seção 7.1 do enunciado** e pela comparação sistemática entre as contagens medidas no `BufferPool` e as fórmulas analíticas dos livros-texto.

### 2.1 Auditoria Direta dos 7 Pontos de Atenção da Seção 7.1

| Ponto de Atenção do Enunciado (§7.1) | O que foi encontrado no Código da IA | Commits `Origem: review` que trataram | Como está garantido na versão final |
|---|---|---|---|
| **1. Leitura de blocos fora do Gerente de Buffer Pool** | No commit `a34acfd`, os testes gerados pela IA só conferiam `io.reads == pool.misses` em chamadas a `page()`, deixando de fora a leitura do cabeçalho em `open_file` e a da lista livre em `allocate`. No commit `f06753f`, `runner.py` importava `HeapFile` diretamente. | `751313e`, `903e342`, `430fb65` | `FileManager` é instanciado exclusivamente dentro de `BufferPool.__init__` (`minidb/buffer/pool.py:94`). Catálogo, tabelas, índices, runs de ordenação e partições de hash são todos arquivos do disco simulado lidos pelo `BufferPool`. A leitura do cabeçalho em `open_file()` incrementa requisição e falta da área do arquivo. |
| **2. Pin sem unpin correspondente, ou página alterada sem ligar o dirty bit** | Em `8725a31` / `a34acfd`, o `memoryview` entregue por `pool.page()` continuava válido após o fim do `with`, e o uso para LRU/MRU era registrado no `pin` em vez do `unpin`. Em `c792f3a` / `63e477a`, tentar inserir em página cheia ou remover registro ausente abria a página com `write=True`, ligando indevidamente o *dirty bit*. | `5921dd7`, `147952b`, `8429a4c`, `a3ced6b`, `eb3b824` | `pool.page()` é um `@contextmanager` que faz `unpin` no `finally`, invalida o `memoryview` com `view.release()` (`5921dd7`), atualiza a política LRU/MRU no `unpin` (`147952b`) e evita sujar páginas sem modificação. |
| **3. Busca binária sobre registros em vez de sobre blocos** | Na árvore B+ (`1a39251`), a descida da árvore lê um bloco de nó por nível (`_read_node`) e aplica `bisect_left`/`bisect_right` apenas sobre as chaves decodificadas **dentro daquele único bloco carregado**. Porém, em chaves `NOT UNIQUE`, `read(reference)` percorria linearmente todas as folhas com a chave repetida para filtrar a PK. | `9be02eb` | A organização B+ `NOT UNIQUE` desempata internamente pela chave primária (`reference_schema`), de modo que a descida com `bisect` nos nós localiza qualquer registro em exatamente $h$ leituras de blocos (validado por teste de regressão com 150 valores repetidos). |
| **4. Árvores B+ sem ocupação mínima, sem folhas encadeadas ou sem propagar divisões até a raiz** | Em `1a39251`, a IA calculava a capacidade das folhas como número fixo de registros pelo pior caso de `VARCHAR` (`space // (max_encoded_size(schema) + 4)`), dividindo folhas com menos da metade dos bytes reais ocupados, e mantinha um ramo morto que dividia folhas em 3 ou mais nós. | `ed51b4c`, `25c40ce` | `BPlusFile` e `BPlusIndex` dividem (sempre em duas metades equilibradas, `25c40ce`), redistribuem e fundem folhas pela ocupação real em bytes (`self._used(node) < self._minimum(node)`, `ed51b4c`), encadeiam folhas pelo ponteiro `node.link` no cabeçalho `_HEADER` e propagam divisões e fusões até `_ROOT`. Validado com Hypothesis. |
| **5. Hash que ignora a cadeia de overflow na busca ou na remoção** | Em `1a39251`, `HashFile` tinha um padrão fixo de 16 buckets. Em `549affe`, a seleção por igualdade sobre `HashFile` verificava um atributo inexistente `source.fields` (caindo em scan completo) e chamava `find()` em vez de `find_all()`. | `76cc00f`, `251309d`, `14eaf25` | `HashFile` exige número explícito de `buckets` (`76cc00f`), expõe `bucket()` percorrendo toda a cadeia `_chain` (`251309d`), e `EqualitySelection` usa `find_all()` percorrendo toda a cadeia de overflow (`14eaf25`). No caso de estresse `hash-overflow-longo`, as leituras caíram de 453 (scan) para 112 (cadeia do bucket). |
| **6. Junções com estruturas da linguagem maiores que a área de buffer reservada** | Quatro problemas encontrados: (a) em `69a4cbd`, `PartitionHashJoin` gravava linha a linha com `insert()` sem manter os fins de partição pinados, e a revisão `964d348` tentou contornar criando listas Python `buffers: list[list[tuple]]` fora do pool; (b) `ExternalSort` (`26d74d9`) lia a entrada pela `Area.DATA` enquanto guardava $M$ blocos em lista Python fora de `WORK`; (c) `HeapFile.scan` (`c792f3a`) retinha `self._pending` após o EOF (113 runs abertas na intercalação = 5.327 KiB retidos). | `251309d`, `1ae47ae`, `17e52c2`, `3bb2f1d` | `HeapFile.appender()` mantém o último bloco de cada run ou partição pinado nos próprios frames de `Area.WORK`; a entrada da ordenação é lida por `Area.WORK`; `HeapFile.scan` limpa `self._pending = []` no EOF (`held_kib` caiu de 5.327 para 328 KiB); `BlockNestedLoopJoin` agrupa no máximo $M-2$ blocos e `PartitionHashJoin` constrói tabela hash de no máximo $M-1$ blocos. |
| **7. Deslocamentos e tamanhos de campos variáveis acessados fora da faixa do bloco** | Em `9ab42b8`, o `FileManager` usava `os.pread`/`os.pwrite` (inexistentes no Windows) e `os.open` sem `O_BINARY` (corrompendo bytes `0x0A` e `0x1A` em blocos binários no Windows). Em `a4975d6`, `_check_scalar` não tratava tipo desconhecido. | `dd32b15`, `c59ae07`, `23e361b`, `a32df1c` | `FileManager` usa `open(..., "r+b", buffering=0)` portátil com checagem estrita de limites (`dd32b15`); `read_header`, `SlottedPage` e `decode_record` validam todo deslocamento e tamanho variável contra os limites do registro e do bloco de 4 KB. |

---

### 2.2 Catálogo dos 96 Commits de Revisão (`Origem: review`) por Camada

A contagem exata dos 96 commits `Origem: review` no histórico do Git distribui-se em: **27 commits** na Camada 4 (`files` e `buffer`), **23 commits** na Camada 3 (`storage`), **15 commits** na Camada 2 (`monitor`, `sort`, `join`, `selection`) e **31 commits** na Camada 1 (`bench`, `ia` e `docs`).

#### Camada 4: Gerente de Arquivos e Buffer Pool (27 commits `review` — PRs #26, #32, #36, #64, #66, #69)

| Commits `review` | Corrige (`ai-raw`) | Categoria | Descrição do Defeito no Código da IA e Correção Aplicada |
|---|---|---|---|
| `dd32b15`, `a429a3c`, `96bc92e`, `2307a04`, `53b413e` | `8725a31`, `9ab42b8` | Portabilidade binária e Contadores de Arquivos | `FileManager` usava `os.pread`/`os.pwrite` e abria arquivos sem `O_BINARY`, corrompendo bytes `0x0A`/`0x1A` no Windows (`dd32b15`); seeks não separavam `read_seeks` de `write_seeks` (`a429a3c`); `close()` fechava todos os arquivos e reutilizava `file_id` zerando `per_file` (`96bc92e`, `2307a04`). |
| `5921dd7`, `147952b`, `f30df74`, `3eb5ede`, `f33a9de` | `8725a31` | Semântica de Pin/Unpin e Áreas do Pool | `page()` não invalidava o `memoryview` no `unpin` (`5921dd7`); o instante de uso para LRU/MRU era marcado no `pin` em vez do `unpin` (`147952b`); a interface tinha uma única política global e não expunha a área por operação, métricas por área nem o número de frames $M$ (`f30df74`, `3eb5ede`, `f33a9de`). |
| `751313e`, `643dabf`, `c06f13a`, `abe8335`, `ac41012`, `40a96b6`, `7b9f09f` | `a34acfd`, `9ab42b8` | Invariantes e Legibilidade do Pool | Testes de `io.reads == pool.misses` estendidos para abertura de cabeçalho e lista livre (`751313e`); `MRU` herdava de `LRU` fazendo `isinstance(MRU(), LRU)` dar `True` (`643dabf`); área sem política só falhava no primeiro `unpin` em vez do construtor (`c06f13a`); unificação de `_count_request` (`abe8335`). |
| `353ced5`, `33ac7fa`, `3660631`, `a1dbb4e` | `e01df57` | Cabeçalhos em Memória (PR #64) | Ajustes sobre o commit `e01df57` (que moveu o cabeçalho do arquivo aberto para `self._headers` fora dos frames): formatação de limite de linha (`353ced5`), filtro uniforme de `_dirty_headers` no `force_write` (`33ac7fa`), campos nomeados em `Header` via `_set_header` (`3660631`) e remoção de retorno sem uso em `_new_block` (`a1dbb4e`). |
| `211e2d1`, `c34ffcf`, `6369d53`, `a005ab2`, `dfe8956`, `310adfb` | `8725a31`, `4e306f3`, `378fe40` | Vocabulário e Encapsulamento | Alinhamento com `CONTEXT.md` (`force_write` em vez de `flush`, `evict` em vez de `victim`), remoção de atribuição duplicada de `blocks_per_page` (`dfe8956`) e criação de `BufferPool.set_policy()` para trocar a política de `Area.DATA` sem acessar atributos internos (`310adfb`). |

#### Camada 3: Armazenamento — Registro, Heap, Catálogo, B+ e Hash (23 commits `review` — PRs #37, #40, #57, #66, #67, #68, #69)

| Commits `review` | Corrige (`ai-raw`) | Categoria | Descrição do Defeito no Código da IA e Correção Aplicada |
|---|---|---|---|
| `3bb2f1d` | `c792f3a` | Retenção de memória fora do Pool | `HeapFile.scan()` mantinha em `self._pending` a cópia do último bloco lido mesmo após atingir o fim do arquivo; na intercalação com $M=4$, 113 runs esgotadas seguravam 9.865 registros (5.327 KiB). Limpar `self._pending` no EOF reduziu `held_kib` para 328 KiB. |
| `ed51b4c`, `25c40ce` | `1a39251` | Ocupação de Folhas e Splits na B+ | A árvore B+ calculava a capacidade das folhas pelo tamanho máximo teórico do esquema (`max_encoded_size`), dividindo folhas com menos de 50% dos bytes ocupados (`ed51b4c`), e continha um segundo algoritmo morto que dividia folhas em 3+ nós (`25c40ce`). Passou a dividir sempre em duas metades equilibradas pelos bytes reais codificados. |
| `9be02eb`, `fd137ed` | `1a39251`, `549affe` | Complexidade de Busca em B+ `NOT UNIQUE` | O índice secundário percorria linearmente todas as folhas de uma chave `NOT UNIQUE` para filtrar a PK. `BPlusFile` passou a desempatar internamente pela PK completa (`reference_schema`), descendo em exatamente $h$ leituras (`9be02eb`), e `BPlusIndex.find_ordered` passou a devolver chaves sempre em tupla (`fd137ed`). |
| `76cc00f`, `adc1324` | `1a39251` | Dimensionamento de Hash e Modularização | `HashFile` e `HashIndex` aceitavam um padrão fixo de 16 buckets que alongava cadeias de overflow; passaram a exigir `buckets` explícito (`76cc00f`). `RecordId` foi centralizado em `page.py` (`adc1324`). |
| `251309d` | `26d74d9`, `4e306f3` | Escritor Pinado e Caminhos de Acesso | Criado `HeapFile.appender()` mantendo o último bloco pinado até encher (eliminando expulsões de fins de partição e runs); `scan(area=...)` em B+ e Hash; `HashFile.bucket()` público percorrendo a cadeia de overflow. |
| `8429a4c`, `a3ced6b`, `eb3b824`, `a3c5b1e`, `ab549fe` | `c792f3a`, `63e477a` | Dirty Bit e Requisições no Heap | Evita ligar *dirty bit* ao tentar inserir em página cheia (`8429a4c`) ou remover registro ausente (`a3ced6b`); unifica `delete()` em um único `pin` para não inflar a taxa de acerto (`eb3b824`); completa `find`, `find_next` e `find_all` no heap (`a3c5b1e`). |
| `b12b6cc`, `9abe267`, `adc503b`, `9d67b1e`, `f29fc9c`, `6cc5838` | `884e257` | Retenção do Catálogo em 1 Bloco | O catálogo era *append-only* e repetia chaves JSON por campo, crescendo para 4 blocos e sofrendo faltas nos 2 frames de `Area.CATALOG`. Refatorado para substituir entradas no primeiro bloco livre e serializar campos em lista (2,8 KB para as 7 tabelas, 0 faltas durante as medições). |
| `c59ae07`, `a0310a9`, `430fb65`, `a32df1c` | `a4975d6`, `c792f3a`, `63e477a`, `884e257`, `1a39251` | Validação e Simplificação | `ValueError` para tipo desconhecido (`c59ae07`), remoção de checagens duplicadas com o pool (`430fb65`) e unificação da codificação binária por tipo de campo (`a32df1c`). |

#### Camada 2: Mini Monitor — Ordenação, Junções e Seleções (15 commits `review` — PRs #66, #69)

| Commits `review` | Corrige (`ai-raw`) | Categoria | Descrição do Defeito no Código da IA e Correção Aplicada |
|---|---|---|---|
| `14eaf25`, `4b47e01` | `549affe` | Queda Silenciosa para Scan (*Mock mismatch*) | `EqualitySelection` e `RangeSelection` verificavam `getattr(source, "fields", None)` e `iter_range`, que só existiam nos *stubs* dos testes. Com `BPlusFile` e `HashFile` reais, toda seleção caía em scan completo ($b_r$ leituras). Corrigido para reconhecer as classes reais, usar `find_all` (percorrendo toda a cadeia de overflow do hash) e `find_ordered`. |
| `1ae47ae`, `964d348` | `fed0252`, `69a4cbd` | Particionamento na `Area.WORK` e Classes Reais | `964d348` tentou reduzir expulsões do `69a4cbd` guardando partições em listas Python `buffers` fora do pool; `1ae47ae` substituiu as listas por `HeapFile.appender()` pinado nos frames de `Area.WORK`, alinhou `SortMergeJoin` e o reuso de hash primário às classes reais (`BPlusFile`, `HashFile`) e moveu a primeira leitura do sort-merge de `open()` para `next()`. |
| `17e52c2`, `4e306f3` | `26d74d9` | Entrada da Ordenação na `Area.WORK` | `ExternalSort` lia a entrada pela `Area.DATA` e guardava $M$ blocos em listas fora de `Area.WORK`, além de gravar runs sem pin no bloco final. Corrigido com `block_groups(..., Area.WORK)` e `run.appender()`. |
| `253e7cd` | `26d74d9` | Corrupção da Ordem Física das Runs | `ExternalSort._write_run` usava `run.insert(row)`, que encaixava registros `VARCHAR` curtos em lacunas de blocos anteriores da run, quebrando a ordem lida pelo `scan()`. Corrigido para gravar sempre no fim da run. |
| `9b7f1ba`, `d7fbf6b`, `ce6a089`, `290b1ed` | `fed0252`, `69a4cbd`, `549affe`, `26d74d9` | Semântica SQL de `NULL` | `BlockNestedLoopJoin` casava `None == None` (473.978 linhas espúrias vs. 634 reais); `PartitionHashJoin` particionava chaves `NULL` em disco; `SortMergeJoin`, `RangeSelection` e `ExternalSort` abortavam com `TypeError` ao comparar `None` com `int`/`float`. |
| `0873e6e` | `549affe` | Scan Linear em Igualdade `UNIQUE` | `EqualitySelection._scan()` não encerrava a varredura após encontrar o único registro do campo `UNIQUE` (`DRE`), lendo 450 blocos em vez de 226. |
| `74ea456`, `3132d68`, `0963389` | `fed0252`, `69a4cbd`, `d7282e4` | Indexação do Grupo Externo, Skew e Limpeza | Indexação em memória por chave do grupo de $M-2$ blocos no nested-loop (`74ea456`), ajuste de volume para forçar reparticionamento e fallback de *skew* no teste (`3132d68`) e remoção de ramo morto no hash join sem partições (`0963389`). |

#### Camada 1: Bancada — Gerador, Fórmulas de Custo, Experimentos e Docs (31 commits `review` — PRs #37, #41, #58, #67, #68, #69)

| Commits `review` | Corrige (`ai-raw`) | Categoria | Descrição do Defeito no Código da IA e Correção Aplicada |
|---|---|---|---|
| `8aff7fb`, `4c2824e`, `31e60ed`, `42f6784`, `c7bdf08`, `04714e6` | `a4975d6` | Determinismo e Coerência da Base (`base/`) | `fake.date_of_birth()` dependia da data de hoje (`date.today()`), quebrando o determinismo da `seed=1` no dia seguinte (`8aff7fb`); alunos repetiam disciplinas já aprovadas (`4c2824e`); turmas tinham tamanhos desbalanceados entre 1 e 345 alunos (`31e60ed`); cidades do Faker não batiam com a UF (`42f6784`); nomes vinham com títulos `"Sr."/"Dr."` (`c7bdf08`); calibração da faixa de 1% no DRE (`04714e6`). |
| `30d9453`, `5f1d70f`, `220e01c`, `0d7de7a`, `4eda4fe`, `bc96d8a`, `903e342` | `f06753f` | Fórmulas de Custo e Orquestrador (PR #58) | Separação da fórmula de `external_sort` com e sem gravação da run final (`30d9453`); obrigatoriedade de `work_frames` em `partition_hash_join` e revisão das páginas citadas de Silberschatz e Elmasri (`5f1d70f`, `220e01c`); registro de métricas do pool por área e configuração na linha do CSV (`0d7de7a`, `4eda4fe`); proteção de `open()` com `try/finally` (`bc96d8a`). |
| `7279e98`, `e73511b`, `fe5c2b6`, `3f409c5`, `7dd98b8`, `48b719d` | `378fe40` | Matriz de Experimentos e Estresse (PR #69) | Uso dos limiares `CR > 9` e `CR < 5` do ADR 0008 (`fe5c2b6`); sort-merge pelo índice secundário em `d` e `e`, estimativa da faixa secundária com blocos reais (`BPlusIndex.range_blocks`) e manutenção completa nas 24 estruturas separando níveis da B+ (`7279e98`); estresse isolando o commit pai de cada revisão e medindo `held_kib` de `monitor`+`storage` (`e73511b`); cálculo de buckets por `HashIndex.entry_schema` (`7dd98b8`) e declaração tabular dos cenários (`48b719d`). |
| `fc1897b`, `79787a6`, `9873ade`, `fd6e70e`, `23e361b`, `bda6367`, `74e5972`, `669a1ab`, `62da035`, `5aa0c3f`, `9d17a0d`, `c20ba82` | `a4975d6`, `f06753f` | Legibilidade, Logs de IA e Simplificação | Desempacotamento seguro de `FieldType` pelo nome (`23e361b`), divisão do gerador em uma função por tabela (`74e5972`), eliminação de `CounterSnapshot` duplicado com `IOStats`/`PoolStats` (`5aa0c3f`), remoção de `data_blocks` ambíguo em `OccupancyRecord` (`c20ba82`) e registro literal de prompts e modelos no `ia-log/` (`669a1ab`, `62da035`). |

---

## 3. Bateria de Testes e Testes de Estresse (`§7.2, item 3.c`)

A suíte automatizada conta com **86 funções de teste (`def test_*`) distribuídas em 15 arquivos**, que se expandem via parametrização (`@pytest.mark.parametrize`) em **151 casos de teste coletados e aprovados no `pytest`** (tempo total de execução: ~4 min 55 s, com `ruff check` e `ruff format --check` limpos).

### 3.1 Suíte de Testes Automatizados (`tests/`)

| Arquivo de Teste | Camada | Funções `test_*` | Casos Executados (`pytest`) | Invariantes, Propriedades (Hypothesis) e Oráculos Verificados |
|---|---|---|---|---|
| [`tests/files/test_file_manager.py`](tests/files/test_file_manager.py) | Arquivos | 4 | 4 | Ida e volta binária de blocos (protegendo contra corrupção de `0x0A`/`0x1A` no Windows), contadores `reads`, `writes`, `read_seeks` e `write_seeks` por arquivo e globais, rejeição de leitura além do fim, fora da faixa do bloco ou em arquivo já fechado. |
| [`tests/files/test_header.py`](tests/files/test_header.py) | Arquivos | 1 | 1 | Ida e volta dos quatro campos do cabeçalho do bloco 0 e do ponteiro da lista encadeada de blocos livres, e recusa de deslocamentos fora do bloco. |
| [`tests/buffer/test_pool.py`](tests/buffer/test_pool.py) | Buffer Pool | 14 | 19 | Scan frio com $k=1$ e $k=2$ blocos por página; invariante `io.reads == pool.misses * blocks_per_page` (incluindo leitura de cabeçalho em `open_file` e lista livre em `allocate`); gravação de página *dirty* na expulsão e em `force_write()`; liberação de `memoryview` no `unpin` e `RuntimeError` quando todos os frames da área estão pinados; **propriedade Hypothesis** comparando `LRU` e `MRU` contra modelo de referência; reprodução exata dos exemplos numéricos do ADR 0007 (13/11/10 faltas e 35 vs. 25 leituras no nested-loop); `set_policy()`. |
| [`tests/storage/test_record_heap.py`](tests/storage/test_record_heap.py) | Armazenamento | 6 | 6 | *Round-trip* binário de todos os tipos (`INT`, `REAL`, `DATE`, `CHAR`, `VARCHAR`, *null bitmap* e listas multivaloradas); rejeição de deslocamento variável fora do registro e de registro maior que um bloco (*unspanned*); confirmação de que `HeapFile.scan` lê cada bloco uma vez, não mantém página pinada e solta a cópia do último bloco (`_pending == []`) ao terminar (`0963389` / `3bb2f1d`). |
| [`tests/storage/test_heap_delete.py`](tests/storage/test_heap_delete.py) | Armazenamento | 4 | 4 | Compactação imediata da slotted page preservando `RecordId` dos registros vizinhos; reaproveitamento de slot e bloco removido; reconstrução do mapa `_free_space` ao reabrir; confirmação de que `delete()` faz uma única requisição ao pool (`eb3b824`). |
| [`tests/storage/test_catalog.py`](tests/storage/test_catalog.py) | Armazenamento | 5 | 5 | Persistência de `Schema`, organização e índices usando exclusivamente `Area.CATALOG`; substituição de entradas sem crescimento de blocos; confirmação de que o catálogo completo das 7 tabelas da universidade cabe em 1 único bloco de 4 KB e não sofre faltas após carregado. |
| [`tests/storage/test_access_methods.py`](tests/storage/test_access_methods.py) | Armazenamento | 16 | 19 | **Propriedades Hypothesis** de inserção, busca e remoção com registros de tamanho variável mantendo ocupação mínima em bytes, folhas encadeadas e propagação de divisões/fusões na B+; regressão comprovando exatamente $h$ requisições e faltas para ler referência lógica entre 150 valores repetidos em B+ `NOT UNIQUE` (`9be02eb`); desempate por PK composta; liberação de cadeia de ponteiros vazia em `BPlusIndex`; resolução de ponteiros sobre `HashFile` com overflow; equivalência contra SQLite nas 5 organizações primárias + índices sobre 600 alunos reais. |
| [`tests/monitor/test_sort.py`](tests/monitor/test_sort.py) | Mini Monitor | 2 | 3 | Equivalência de multiconjunto e ordenação contra SQLite (incluindo `CR` e `siape_orientador` com `NULL`, e registros de tamanho variável por `nome`); batimento exato de leituras e gravações com `costs.external_sort(materialize_output=True)` mais os cabeçalhos das runs, confirmando que 100% da operação usa `Area.WORK`. |
| [`tests/monitor/test_join.py`](tests/monitor/test_join.py) | Mini Monitor | 9 | 12 | Equivalência contra SQLite e batimento de custos dos 3 algoritmos (`BlockNestedLoopJoin`, `SortMergeJoin`, `PartitionHashJoin`); reuso de `BPlusFile` ordenada e de `HashFile` com mesmo número de buckets; leitura ordenada pelo índice secundário (`right_index`); hash join em memória ($n_h = 0$) quando a construção cabe em $M-1$ blocos; reparticionamento recursivo e fallback para nested-loop em *skew* extremo; descarte de chaves `NULL`; validação de erros de configuração. |
| [`tests/monitor/test_selection.py`](tests/monitor/test_selection.py) | Mini Monitor | 3 | 39 | Parametrização exaustiva (39 combinações) de `EqualitySelection` e `RangeSelection` sobre `HeapFile`, `BPlusFile` (`UNIQUE` e `NOT UNIQUE`) e `HashFile` (`UNIQUE` e `NOT UNIQUE`), com e sem `HashIndex` e `BPlusIndex`, incluindo valores `NULL` e chaves ausentes, conferindo resultado contra SQLite e custo medido ($h$ blocos na B+, cadeia inteira do bucket no hash e parada imediata no bloco do registro no scan `UNIQUE`). |
| [`tests/bench/test_base.py`](tests/bench/test_base.py) | Bancada | 8 | 14 | Determinismo da `seed=1`; seletividades no SQLite (`CR > 9` em $1\% \pm 0,3\%$, `CR < 5` em $50\% \pm 2\%$, `DRE < 126000000` em $50\% \pm 2\%$); `PRAGMA foreign_key_check` vazio; média ponderada do CR; igualdade exata com os CSVs versionados em `base/`; categorias de tamanho das 7 tabelas carregadas no heap (`ab549fe`). |
| [`tests/bench/test_costs.py`](tests/bench/test_costs.py) | Bancada | 6 | 17 | Validação de todas as 12 funções analíticas de `bench/costs.py` (leituras, gravações e `transfers`), casos com e sem gravação final na ordenação, $n_h = 0$ e múltiplas passadas com termo $4n_h$ no hash join, sort-merge pelo índice secundário e rejeição de parâmetros inválidos. |
| [`tests/bench/test_runner.py`](tests/bench/test_runner.py) | Bancada | 4 | 4 | Configuração-base do pool (`data_policy` restrita à `Area.DATA`), medição de `open` e `next` com exportação CSV, medição de ocupação (`measure_occupancy`) e limpeza de `close()` mesmo se `open()` levantar exceção. |
| [`tests/bench/test_experiments.py`](tests/bench/test_experiments.py) | Bancada | 2 | 2 | Execução integrada da matriz completa em escala reduzida (`scale=0.05`), conferindo as 72 linhas de `juncoes.csv`, 52 de `selecoes.csv`, 4 de `politica.csv` e 38 de `ocupacao.csv`, e verificando após a manutenção de 20% que todas as estruturas primárias e todos os índices secundários devolvem o mesmo conjunto de DREs que o SQLite. |
| [`tests/bench/test_stress.py`](tests/bench/test_stress.py) | Bancada | 2 | 2 | Executa `measure_case` de `bench/stress.py` extraindo commits reais do Git (`sort-merge-chave-nula` em `9b7f1ba^` vs `9b7f1ba`, e `igualdade-para-no-registro` em `0873e6e^` vs `0873e6e`) e verifica que o arquivo `results/estresse.csv` versionado cobre todos os 16 casos sem regressão. |
| **Total** | **4 Camadas** | **86 funções** | **151 testes** | **100% aprovados (`pytest -q`)** |

### 3.2 Resultados da Bateria de Estresse (`results/estresse.csv`)

A tabela completa dos **16 cenários de estresse** executados por [`bench/stress.py`](bench/stress.py) — confrontando o código anterior à correção (`antes`, extraído via `git archive`) contra o código refatorado (`depois`) sob condições extremas ($M = 3$, $M = 4$, construção maior que $(M-1)^2$ blocos, 10.000 registros em 4 buckets de hash, *skew* com 100% das chaves iguais, registros de tamanho variável e chaves `NULL`) — encontra-se detalhada na **Seção 3 do [`POST_MORTEM.md`](POST_MORTEM.md)**.

Resumo quantitativo dos 16 casos de estresse:
- **5 casos que falhavam com exceção (`TypeError`) ou davam resultado incorreto** antes da revisão (`faixa-cr-nulo`, `sort-merge-chave-nula`, `ordenacao-cr-nulo`, `nested-loop-chave-nula` que produzia 473.978 linhas em vez de 634, e `ordenacao-tamanho-variavel` que corrompia a ordem física das runs) passaram a executar com **100% de exatidão (`correct = True`)** em relação ao SQLite.
- **6 casos de estresse de E/S** tiveram reduções drásticas de transferências de blocos:
  - `selecao-bplus`: **659 → 3 leituras** (-99,5%)
  - `hash-chave-nula`: **564 → 132 leituras** (-76,6%) e **532 → 72 gravações** (-86,5%)
  - `hash-overflow-longo`: **453 → 112 leituras** (-75,3%)
  - `igualdade-para-no-registro`: **450 → 226 leituras** (-49,8%)
  - `hash-reparticiona`: **6.039 → 3.726 leituras** (-38,3%) e **5.357 → 3.044 gravações** (-43,2%)
  - `hash-particoes-em-listas`: **2.208 → 1.501 leituras** (-32,0%) e **1.494 → 787 gravações** (-47,3%)
- **Retenção de memória em `ordenacao-multipassada` ($M = 4$):** caiu de **5.327 KiB para 328 KiB** (-93,8%).

---

## 4. Análise Crítica e Post-Mortem (`§7.2, item 3.d`)

O documento [`POST_MORTEM.md`](POST_MORTEM.md) na raiz do repositório apresenta os prompts-chave, os fragmentos de código brutos antes de qualquer modificação e as justificativas detalhadas das refatorações. A seguir, consolidamos os três pontos metodológicos e analíticos fundamentais para a interpretação dos resultados da bancada e do estresse.

### 4.1 Interpretação da Métrica de Memória `held_kib` vs. `work_area_kib`

Em [`results/estresse.csv`](results/estresse.csv), observa-se a coluna `held_kib` ao lado de `work_area_kib` ($M \times 4\text{ KiB}$, isto é, 12 KiB para $M = 3$, 16 KiB para $M = 4$ e 64 KiB para $M = 16$). É importante esclarecer o que `held_kib` mede para que não seja confundido com o uso de páginas do Buffer Pool:

1. **O limite de páginas de 4 KB da área de trabalho é imposto pelo `BufferPool`:** a área `Area.WORK` possui exatamente $M$ frames de `bytearray(4096)`. Se uma operação tentar manter pinados mais que $M$ frames simultaneamente na área, `BufferPool._evict()` levanta `RuntimeError("todos os frames da área ... estão pinados")` ([`minidb/buffer/pool.py:317`](minidb/buffer/pool.py#L317)). Além disso, `block_groups()` em [`minidb/monitor/common.py`](minidb/monitor/common.py) corta os grupos de leitura exatamente pela contagem de blocos distintos ($M-2$ blocos na externa do `BlockNestedLoopJoin`, $M-1$ blocos na tabela hash de construção do `PartitionHashJoin` e $M$ blocos na geração de runs do `ExternalSort`).
2. **Por que `held_kib` marca 328 KiB quando `work_area_kib` é 16 KiB ($M = 4$)?** Conforme documentado em [`bench/stress.py:25-28`](bench/stress.py#L25-L28), `held_kib` é coletado via `tracemalloc` somando o tamanho das alocações de **objetos Python (`tuple`, `int`, `float`, `str`, `dict`, `list`)** nos módulos `minidb/monitor` e `minidb/storage`. No CPython 64-bit, um registro que ocupa poucas dezenas de bytes serializado em uma slotted page de 4 KB transforma-se, ao ser decodificado por `decode_record()`, em uma tupla Python com cabeçalhos de objeto e ponteiros de 8 bytes — ocupando várias vezes mais memória na heap do interpretador Python do que os bytes do bloco de disco, além de incluir tuplas já liberadas que o alocador do Python retém em arenas internas para reuso.
3. **Finalidade de `held_kib`:** portanto, `held_kib` serve para **comparar a versão `antes` e a versão `depois` sob a mesma carga**, e não para ser comparado diretamente com `work_area_kib`. Foi essa medição que permitiu diagnosticar e corrigir o defeito `3bb2f1d` (`HeapFile._pending` retendo o último bloco das 113 runs já esgotadas na intercalação), reduzindo `held_kib` de **5.327 KiB para 328 KiB** (-93,8%).

### 4.2 Análise das Diferenças entre Custo Medido e Custo Estimado (`results/juncoes.csv` e `selecoes.csv`)

Das 84 medições principais da matriz (72 junções e 12 configurações de seleção), **58 medições ficam a até 5% do valor previsto pelas fórmulas analíticas** de [`bench/costs.py`](bench/costs.py). As 26 medições restantes apresentam diferença acima de 5% (quase sempre com o custo medido **abaixo** do estimado) por três causas físicas bem definidas, conforme sintetizado nos slides da apresentação ([`slides/slides.md:477-498`](slides/slides.md#L477-L498)):

| Grupo de Medições | Exemplo (Medido vs. Estimado) | Causa Física da Diferença |
|---|---|---|
| **6 medições:** Sort-Merge lendo pelo índice secundário (`d` e `e`) | `Curso ⋈ Aluno` (`d-B+`): **8.205 medido** vs. **20.066 estimado** | A fórmula analítica (Elmasri S6, p. 715) soma 1 leitura de bloco de dados por registro de `Aluno` (+20.000 leituras). Porém, como o índice secundário em `cod_curso` foi construído varrendo o arquivo de `Aluno` em ordem física de blocos, as referências associadas a um mesmo curso saem ordenadas por `block_no`, e leituras consecutivas atingem o mesmo bloco ainda residente na `Area.DATA` (16 frames). |
| **9 medições:** Operações com tabela organizada em Hash estático | Nested-Loop com `Curso` em hash, `Curso ⋈ Aluno` (`b-hash`): **927 medido** vs. **1.834 estimado** (e Sort-Merge em `Curso ⋈ Disciplina` `d-hash`: **43 medido** vs. **361 estimado**) | A fórmula analítica usa o total de blocos do arquivo hash (`data_blocks` = 20 buckets para `Curso`, incluindo buckets vazios e a folga do fator de carga). Na execução real, o nested-loop e o hash join pulam os buckets vazios (os 10 cursos ocupam no máximo 10 blocos, cabendo em 1 único grupo de $M-2=14$ blocos e lendo os 907 blocos de `Aluno` uma só vez em vez de duas!), e a ordenação externa grava as runs compactadas apenas com os registros existentes. |
| **2 medições:** Seleção por faixa pelo índice secundário em `CR` com `Aluno` em B+ primária por `DRE` | Faixa larga de 50% (`CR < 5`): **12.896 medido** vs. **30.660 estimado** | Para cada um dos ~10.000 alunos da faixa, `source.read(dre)` desce a árvore B+ primária de altura $h = 3$. A fórmula soma 3 leituras por aluno ($3 \times 10.000 \approx 30.000$). Com **LRU**, a raiz e os nós internos da B+ ficam retidos no pool entre as descidas (58% de taxa de acerto), lendo quase só as folhas. Ao trocar para **MRU** (`results/politica.csv`), os nós internos são expulsos (1% de acerto) e o medido sobe para **30.283 leituras**, confirmando a fórmula! |
| **9 medições restantes** | Diferenças entre **5% e 19%** | Em tabelas pequenas (`Curso`, `Disciplina`), a diferença absoluta é de apenas 1 ou 2 blocos (como o cabeçalho da run temporária ou arredondamento de blocos parcialmente cheios $4n_h$). |

### 4.3 Justificativa da Execução Única por Medição (Determinismo vs. Repetições)

A Seção 6.1 do enunciado pede repetir cada medição até a variação ficar abaixo de 5% (mínimo de 3 repetições). Conforme registrado em [`PROPOSTA_ERRATAS.md`](PROPOSTA_ERRATAS.md) (orientação do professor em sala) e no [ADR 0011](docs/adr/0011-formulas-de-custo-e-medicao.md):
- Com a semente fixa (`SEED = 1`) e a base congelada em [`base/*.csv`](base/), toda a execução da bancada é **estritamente determinística**: os algoritmos de armazenamento, índices, funções de hash (`crc32` e `blake2b`) e políticas de substituição (`LRU` e `MRU`) produzem **exatamente os mesmos números de requisições, acertos, faltas, leituras, gravações e seeks** em qualquer repetição (variância de 0%).
- Por isso, uma única execução por célula da matriz é suficiente para determinar as contagens exatas de blocos transferidos, registrando-se o tempo de relógio em segundos apenas como indicador informativo.
