# ROADMAP

Ordem de trabalho e entregáveis. Tarefas granulares ficam nas **issues**; este arquivo diz *o que* vem *antes de quê*.

> Data de entrega: **29/11/2026**.

## Entregáveis

- [x] **Repositório:** código, script de geração da base, script da bancada, CSVs em `results/`
- [ ] **Relatório técnico (PDF)**
  - [ ] (a) decisões de projeto, cada uma justificada contra as opções preteridas: blocos, blocagem, base, campos, chaves, estruturas e cabeçalhos, campos de ordenação, funções de hash, ordem das árvores, configurações do buffer pool
  - [ ] (b) tabelas e gráficos: medido × estimado
  - [ ] (c) conclusão: recomendações de organização, índices e buffer pool por tipo de carga
- [x] **Relatório de IA (PDF)**
  - [x] (a) log de prompts + código bruto (`ia-log/` + commits `Origem: ai-raw`)
  - [x] (b) code review do código da IA (commits `Origem: review`)
  - [x] (c) bateria de testes, incluindo estresse
  - [x] (d) análise crítica e post-mortem
- [x] **`POST_MORTEM.md`** na raiz: prompts-chave e código bruto; justificativa da refatoração; estresse mostrando refatorado > ingênuo
- [ ] **Slides** postados no AVA + apresentação oral
- [ ] **Folha de rosto (PDF)** com nomes e DRE; **todos** os integrantes postam

## Escopo

O enunciado fecha o escopo: cinco organizações primárias, os métodos de acesso da tabela de cada uma, e só junção e seleção como operações. Tudo abaixo é obrigatório, salvo o que está marcado como prioridade menor ou opcional; a ordem é a de dependência.

### Base

- CI no GitHub Actions: `ruff check`, `ruff format --check` e `pytest` em todo push e PR
- Gerente de arquivos: blocos de tamanho fixo, cabeçalho, blocos livres, contadores de leituras e gravações por arquivo e globais, separando acessos sequenciais de seeks
- Buffer pool: número de páginas, blocos por página e áreas (dados, índices, catálogo, trabalho); pin/unpin/dirty, gravação na expulsão e gravação forçada; políticas LRU e MRU, com a LRU em todas as medições e a MRU medida à parte ([errata](PROPOSTA_ERRATAS.md)); métricas (requisições, acertos, faltas, taxa de acerto, gravações na expulsão e forçadas)
- Registro em slotted page, com campos variáveis, multivalorados (lista de e-mails, de telefones, de pré-requisitos) e null bitmap
- Catálogo como arquivo do disco simulado
- Log de IA e commits `ai-raw`/`review` desde o primeiro componente

### Organizações e métodos de acesso

| Organização primária | Acesso direto | Índice secundário |
|---|---|---|
| Heap | varredura | hash em campo UNIQUE; B+ tree em campo NOT UNIQUE |
| B+ tree (UNIQUE ou NOT UNIQUE) | pela própria árvore | B+ tree em campo NOT UNIQUE |
| Hash estático (UNIQUE ou NOT UNIQUE) | pelo bucket | B+ tree em campo NOT UNIQUE |

Daí saem três estruturas, cada uma usada como organização e como índice:

- **Heap**, com free-space map ou free list e critério de compactação
- **B+ tree** com folhas encadeadas, ocupação mínima e divisões propagadas até a raiz; como índice NOT UNIQUE, cada chave aparece uma vez na folha com a lista de ponteiros de registro
- **Hash estático** com cadeia de overflow, tamanho da tabela e função de hash escolhidos pela carga

A **ordenação externa** entra como pré-requisito do sort-merge, não como operação medida.

### Operações

- **Junção:** NATURAL JOIN mestre-detalhe por PK-FK × três algoritmos (nested-loop em blocos, sort-merge, partition-hash join) × cenários de acesso a–e × três combinações de tamanho (pequena ⋈ pequena, pequena ⋈ grande, grande ⋈ grande)
  - Os dois equijoins opcionais, em campo UNIQUE (Aluno ⋈ Detalhes_do_Aluno pelo CPF) e em campo NOT UNIQUE, ficam fora da matriz.
  - A tabela média também fica fora. O enunciado exige as três combinações acima e só sugere tabelas médias entre os níveis dos fatores. Turma ⋈ Inscrição mostraria o hash join com uma passada de particionamento e a ordenação com uma passada de intercalação, mas pediria medir de novo a matriz inteira, mais de uma hora, sem mudar as combinações exigidas.
- **Seleção:** igualdade em campo UNIQUE e faixa em campo NOT UNIQUE × cenários a–c × seletividades de 1% e 50%
  - A faixa em campo UNIQUE, opcional no enunciado, fica fora: repetiria o que a faixa em CR mostra sobre a B+ tree primária, e no heap o índice UNIQUE é hash, que não serve para faixa.

### Bancada

- Gerador da base com Faker pt_BR, seed explícita e fator `scale`. Escala 1: 10 cursos, 500 professores, 250 disciplinas, 5.000 turmas, 20.000 alunos, 20.000 detalhes de aluno e cerca de 200.000 inscrições, versionada em CSV em `base/`
- Orquestrador + CSV: uma linha por medição (identificação, contagens por fase, custo estimado e tempo), mais a ocupação em blocos de cada estrutura após a carga e após uma carga de manutenção, um arquivo por experimento em `results/`
- Fórmulas de custo dos livros ao lado do medido
- Uma execução por medição: com a seed fixa a contagem é determinística ([errata](PROPOSTA_ERRATAS.md))

### Fora do escopo

O enunciado retira: arquivo ordenado, hash dinâmico, bitmap, índice ordenado de nível único, ISAM, índice composto e grid file; projeção, ordenação, conjuntos e agregação como operações; outer, semi, anti e theta join, junções múltiplas e indexed nested-loop; variação da seletividade da junção; BLOB e CLOB.

## Matriz de experimentos

A junção mestre-detalhe usa Curso ⋈ Disciplina (pequena ⋈ pequena), Curso ⋈ Aluno (pequena ⋈ grande) e Aluno ⋈ Inscrição (grande ⋈ grande), as consultas de exemplo do enunciado. Cada combinação roda em oito configurações: a (heap e heap); b com a mestre em B+ tree ou em hash pela PK e a detalhe em heap; c com as duas organizadas pelo campo da junção, ambas em B+ tree ou ambas em hash; d como b, com um índice B+ secundário na FK da detalhe; e com as duas em heap e índices secundários nos dois lados. São 8 configurações × 3 algoritmos × 3 tamanhos = 72 medições. A relação externa do nested-loop e a de construção do hash join são a menor.

Os cenários de acesso só mudam o custo quando o algoritmo aproveita a estrutura:

- **Nested-loop em blocos:** não aproveita nada. Muda só o tamanho do arquivo lido (folhas parcialmente cheias, blocos de overflow), e por isso as células dele variam pouco entre cenários.
- **Sort-merge:** pula a ordenação do lado organizado em B+ tree pelo campo da junção, que é lido pelas folhas em ordem. Em d e e, lê a detalhe em ordem pelo índice secundário, como a variação do sort-merge nos dois livros: não ordena, mas faz um acesso por registro, que costuma perder para ordenar.
- **Partition-hash join:** pula o particionamento quando os dois lados estão em hash pelo campo da junção com a mesma função e o mesmo número de buckets, ou quando a construção cabe na área de trabalho.

No nested-loop e no partition-hash, d mede o mesmo que b e e mede o mesmo que a. O grupo mede assim mesmo, e a igualdade das contagens entra na conclusão.

A seleção roda sobre Aluno. A igualdade em DRE, com 10 chaves em posições igualmente espaçadas do heap, usa heap, B+ tree UNIQUE, hash UNIQUE e heap com índice hash. A faixa em CR, com 1% e 50%, usa heap, B+ tree NOT UNIQUE, hash NOT UNIQUE e o índice B+ em CR sobre heap, sobre a B+ tree UNIQUE por DRE e sobre o hash UNIQUE por DRE.

A política de substituição não multiplica a matriz: tudo roda com LRU, e a MRU é medida à parte no nested-loop de Aluno ⋈ Inscrição e na faixa de 50% pelo índice sobre a B+ tree primária. A carga de manutenção remove 20% dos alunos e insere 20% novos em todas as estruturas de Aluno e nos índices delas, e a ocupação é medida antes e depois, com os blocos de cada nível das B+ trees.

## Pontos a esclarecer com o professor

1. "Índice secundário *clustering*" na B+ tree e no hash: um índice secundário não determina a ordem do arquivo, então não é de agrupamento nos dois livros. A leitura do grupo é uma B+ tree secundária sobre campo NOT UNIQUE, com uma entrada por valor.
2. A seleção por igualdade em campo UNIQUE devolve um registro, e as seletividades de 1% e 50% se aplicam só às seleções por faixa.
3. Os indicadores pedem a ocupação "antes e depois das cargas de manutenção", mas inserção e remoção não estão entre as operações medidas. O grupo roda uma carga de manutenção só para medir a ocupação.

## Organização do grupo

Cada parte tem uma pessoa dona, que a entende a fundo:

| Parte | Dono |
|---|---|
| Arquivos e buffer pool | |
| Formato de registro, heap e catálogo | |
| B+ tree e hash estático | |
| Mini Monitor: ordenação externa, junções e seleção | |
| Bancada: gerador da base, orquestrador, fórmulas de custo e gráficos | |

As decisões internas de cada componente ficam com o dono, quando o componente começar. Elas aparecem listadas na issue e são registradas nela ou num ADR. O enunciado pede que o grupo decida, entre outras:

- tamanho do bloco entre 2 KB, 4 KB e 8 KB, e blocagem *spanned* ou *unspanned*;
- a política de substituição de cada operação, entre LRU, MRU, FIFO e Clock. No nested-loop, a MRU é a política ótima para a relação interna, o oposto do que a LRU supõe (Silberschatz, seção 13.5.2, p. 608–609);
- toss-immediate, retenção preferencial de páginas de índice e catálogo, e prefetching;
- ordem da B+ tree, ocupação mínima e carga em massa ou registro a registro;
- função de hash, tamanho dos buckets, tratamento de overflow e fator de carga.

Idealmente, o PR de uma parte é revisado por quem consome a interface dela (por exemplo, o dono do armazenamento revisa o buffer pool). Assim o entendimento se espalha pelo grupo, e cada revisão vira material para o relatório de IA.

## Fases

| Semana | Foco | Pronto quando |
|---|---|---|
| 1 (03–09/11) | interfaces entre camadas, gerente de arquivos, buffer pool, registro, heap, catálogo, gerador | um scan de heap reporta leituras físicas que batem com a fórmula |
| 2 (10–16/11) | B+ tree, hash estático, índices secundários, ordenação externa, seleção | B+ tree e hash passam nos testes de invariante com Hypothesis; seleções conferem com o SQLite |
| 3 (17–20/11) | junções, orquestrador completo, experimentos | a matriz de junções roda e gera CSV |
| 21–29/11 | gráficos, relatórios, POST_MORTEM, slides, entrega | todos os entregáveis marcados acima |
