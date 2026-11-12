# ROADMAP

Ordem de trabalho e entregáveis. Tarefas granulares ficam nas **issues**; este arquivo diz *o que* vem *antes de quê*.

> Data de entrega: **22/11/2026**.

## Entregáveis

- [x] **Repositório:** código, script de geração da base, script da bancada, CSVs em `results/`
- [ ] **Relatório técnico (PDF)**
  - [ ] (a) decisões de projeto, cada uma justificada contra as opções preteridas: blocos, blocagem, base, campos, chaves, estruturas e cabeçalhos, campos de ordenação, funções de hash, ordem das árvores, configurações do buffer pool
  - [ ] (b) tabelas e gráficos: medido × estimado
  - [ ] (c) conclusão: recomendações de organização, índices e buffer pool por tipo de carga
- [ ] **Relatório de IA (PDF)**
  - [ ] (a) log de prompts + código bruto (`ia-log/` + commits `Origem: ai-raw`)
  - [ ] (b) code review do código da IA (commits `Origem: review`)
  - [ ] (c) bateria de testes, incluindo estresse
  - [ ] (d) análise crítica e post-mortem
- [x] **`POST_MORTEM.md`** na raiz: prompts-chave e código bruto; justificativa da refatoração; estresse mostrando refatorado > ingênuo
- [ ] **Slides** postados no AVA + apresentação oral
- [ ] **Folha de rosto (PDF)** com nomes e DRE; **todos** os integrantes postam

## Escopo

O enunciado fecha o escopo: cinco organizações primárias, os métodos de acesso da tabela de cada uma, e só junção e seleção como operações. Tudo abaixo é obrigatório, salvo o que está marcado como prioridade menor ou opcional; a ordem é a de dependência.

### Base

- CI no GitHub Actions: `ruff check`, `ruff format --check` e `pytest` em todo push e PR
- Gerente de arquivos: blocos de tamanho fixo, cabeçalho, blocos livres, contadores de leituras e gravações por arquivo e globais, separando acessos sequenciais de seeks
- Buffer pool: número de páginas, blocos por página e áreas (dados, índices, catálogo, trabalho); pin/unpin/dirty, gravação na expulsão e gravação forçada; política de substituição escolhida para cada operação, entre LRU e MRU; métricas (requisições, acertos, faltas, taxa de acerto, gravações na expulsão e forçadas)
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
  - Prioridade menor: equijoin em campo UNIQUE, Aluno ⋈ Detalhes_do_Aluno pelo CPF, com os três algoritmos. Usa tabelas e campo que já estão no esquema, e cada aluno casa com um detalhe. As duas tabelas são grandes, então cobre só grande ⋈ grande, e o relatório declara essa cobertura parcial como escolha.
  - Opcional, só se sobrar tempo: equijoin em campo NOT UNIQUE. É muitos-para-muitos, o resultado pode passar do tamanho das entradas, e o sort-merge precisa casar grupos de valores repetidos dos dois lados.
- **Seleção:** igualdade em campo UNIQUE e faixa em campo NOT UNIQUE × cenários a–c × seletividades de 1% e 50%
  - A faixa em campo UNIQUE, opcional no enunciado, também é medida: usa a mesma primitiva da faixa em NOT UNIQUE sobre estruturas que já existem.

### Bancada

- Gerador da base com Faker pt_BR, seed explícita e fator `scale`. Escala 1: 10 cursos, 500 professores, 250 disciplinas, 5.000 turmas, 20.000 alunos, 20.000 detalhes de aluno e cerca de 200.000 inscrições, versionada em CSV em `base/`
- Orquestrador + CSV: uma linha por medição (identificação, contagens por fase, custo estimado e tempo), mais a ocupação em blocos de cada estrutura após a carga e após uma carga de manutenção, um arquivo por experimento em `results/`
- Fórmulas de custo dos livros ao lado do medido
- Repetições: no mínimo três, até a variação ficar abaixo de 5%

### Fora do escopo

O enunciado retira: arquivo ordenado, hash dinâmico, bitmap, índice ordenado de nível único, ISAM, índice composto e grid file; projeção, ordenação, conjuntos e agregação como operações; outer, semi, anti e theta join, junções múltiplas e indexed nested-loop; variação da seletividade da junção; BLOB e CLOB.

## Matriz de experimentos

A junção mestre-detalhe dá 3 algoritmos × 5 cenários × 3 tamanhos = 45 combinações, e o equijoin pelo CPF acrescenta 3 algoritmos em cada cenário em que roda. A seleção dá 15: 3 da igualdade, que devolve um registro, e 6 de cada faixa. A política de substituição não multiplica a matriz, porque cada operação roda com a política escolhida para ela; só o nested-loop é medido também com a preterida, para justificar a escolha. Cada cenário ainda pode ser realizado com B+ tree ou hash, e o grupo escolhe uma realização por cenário e a justifica.

Nenhum dos três algoritmos usa índice para buscar registros, então os cenários de acesso só mudam o custo quando o algoritmo aproveita a estrutura:

- **Nested-loop em blocos:** não aproveita nada. Muda só o tamanho do arquivo lido (folhas parcialmente cheias, blocos de overflow), e por isso as células dele variam pouco entre cenários.
- **Sort-merge:** pula a ordenação do lado organizado em B+ tree pelo campo da junção, que é lido pelas folhas em ordem. Ler em ordem por um índice secundário custa um acesso por registro e costuma perder para ordenar.
- **Partition-hash join:** pula o particionamento quando os dois lados estão em hash pelo campo da junção com a mesma função e o mesmo número de buckets.

As consultas de exemplo do enunciado cobrem parte da matriz:

| Tipo de junção | pequena ⋈ pequena | pequena ⋈ grande | grande ⋈ grande |
|---|---|---|---|
| Mestre-detalhe | Curso ⋈ Disciplina | Curso ⋈ Aluno | Aluno ⋈ Inscrição |
| UNIQUE (prioridade menor) | — | — | Aluno ⋈ Detalhes por CPF |
| NOT UNIQUE (opcional) | — | — | — |

Os equijoins ficam só com as células das consultas de exemplo: as demais pediriam tabelas ou campos novos no gerador para uma parte opcional. O equijoin NOT UNIQUE da consulta de exemplo, Turma ⋈ Aluno pelo professor, é média ⋈ grande, porque Turma tem cerca de 65 blocos, e fica fora das três combinações.

Na seleção por faixa em campo UNIQUE sobre heap, o índice secundário é hash e não serve para faixa, então o cenário c cai na varredura. O grupo mede assim mesmo, e o resultado entra na conclusão. Com *M* = 16 e blocos de 4 KB, Disciplina é pequena e Turma é média (estimativa no ADR 0008); a conferência com o número real de blocos vem com o heap.

## Pontos a esclarecer com o professor

1. Os equijoins usam campos "que não ditam a organização primária", mas os cenários b, c e d põem o campo da junção na organização primária. Os cenários b a d valem só para a junção mestre-detalhe? Até a resposta, o equijoin pelo CPF roda nos cenários a e e, os que não contradizem o texto.
2. "Índice secundário *clustering*" na B+ tree e no hash: um índice secundário não determina a ordem do arquivo, então não é de agrupamento nos dois livros. A leitura do grupo é uma B+ tree secundária sobre campo NOT UNIQUE, com uma entrada por valor.
3. A seleção por igualdade em campo UNIQUE devolve um registro, e as seletividades de 1% e 50% se aplicam só às seleções por faixa.
4. Os indicadores pedem a ocupação "antes e depois das cargas de manutenção", mas inserção e remoção não estão entre as operações medidas. O grupo roda uma carga de manutenção só para medir a ocupação.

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
| 21–22/11 | gráficos, relatórios, POST_MORTEM, slides, entrega | todos os entregáveis marcados acima |
