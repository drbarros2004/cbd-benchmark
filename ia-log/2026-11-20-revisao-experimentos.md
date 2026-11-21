# Correções da revisão da matriz de experimentos

- **Ferramenta:** Claude Code (app desktop)
- **Modelo:** Claude Opus 5.5 (`claude-opus-5-5`); revisão do PR #69 com dois subagentes Claude Sonnet 5.5
- **Data:** 2026-11-20
- **Commits `ai-raw`:** `git log --grep '^Prompt: ia-log/2026-11-20-revisao-experimentos.md'`

## Contexto

O usuário pediu uma revisão do branch `feat/experimentos` (PR #69) contra o `main`, com a PROPOSTA.md e a errata como autoridade, depois os livros, e os ADRs só como guia. A IA revisou, conferiu as páginas citadas nos PDFs dos livros e propôs a lista abaixo, já revisada com o usuário: a versão simples do sort-merge pelo índice ficou, e o merge-join híbrido saiu.

## Mensagem literal do usuário

> Faça todas as correções, de 1 a 8.

> faça no repositorio normal.
> pode ignorar o que estava em proposta.md.

## Lista a que a mensagem se refere

1. **Sort-merge lendo pelo índice secundário em d e e (versão simples).** Hoje o `SortMergeJoin` só aceita como entrada ordenada uma B+ primária (`minidb/monitor/join.py:266-271`). A mudança é aceitar também uma entrada lida em ordem pelo índice. No cenário e, só a detalhe usa o índice: a proposta (§4.2) exige hash no índice secundário de campo UNIQUE do heap, e um hash não se lê em ordem. O custo estimado sai da fórmula do Elmasri: altura + blocos do índice + um bloco por registro (S6, p. 715), calculada com os parâmetros reais. O relatório cita o merge-join híbrido (Silberschatz §15.5.4.3, p. 712) como a melhoria conhecida que ficou de fora, por não estar entre os três algoritmos da proposta. Base: proposta §1 (caminho de acesso escolhido pelo experimento) e §5 ("os índices disponíveis"); Elmasri J3, p. 669.
2. **Partition-hash quando a construção cabe na memória.** O Silberschatz (p. 717) diz que, nesse caso, *n_h* = 0: não há partições e o custo é *b_r* + *b_s*. O Monitor sempre particiona: Curso ⋈ Disciplina mede 74 transferências, e o livro dá 10. É o caso de tabela pequena da proposta (§5.1, §6.2: "cabe inteiramente na área de buffer reservada"). É uma otimização sobre a versão simples atual, e o ajuste vale no Monitor e em `costs.partition_hash_join`.
3. **Termo 4·*n_h* na fórmula do hash join** (`bench/costs.py:117-139`). O livro (p. 716) só manda ignorar esse termo quando ele é pequeno perto de *b_r* + *b_s*. Nas tabelas pequenas ele domina.
4. **Estimativa da faixa por índice com blocos reais** (`bench/experiments.py:413-414`). Hoje o código estima os blocos do índice em proporção às linhas. Em `CR > 9`, isso dá 10 blocos, mas há 82 valores distintos, cada um com seu bloco de ponteiros. Base: proposta §6.1 ("parâmetros reais"); Elmasri S6, p. 715 (um bloco de ponteiros por valor, refinamento por histograma).
5. **Estresse que isola cada defeito corrigido.** Para cada commit `Origem: review` do Monitor, rodar a versão anterior à correção contra a corrigida, com dados que disparam o defeito: chaves NULL (d7fbf6b, 9b7f1ba, ce6a089, 290b1ed), fim do scan após igualdade UNIQUE (0873e6e) e blocos de trabalho (964d348). Os empates atuais continuam no relatório como empates. Base: proposta §7.2, item 3.d ("mostrando que o código refatorado supera o código ingênuo").
6. **Memória do estresse medida só no Monitor.** Filtrar o tracemalloc pelos arquivos de `minidb/monitor` e comparar com *M* × tamanho do bloco. Isso também esclarece o pico de 5,6 MB na ordenação com área de trabalho de 16 KiB, que não consegui diagnosticar. Base: proposta §7.1 (estruturas da linguagem maiores que a área de buffer) e §7.2 (vazamentos de memória).
7. **Manutenção completa** (`bench/experiments.py:476-526`). Atualizar todos os índices de aluno: hoje `aluno.hash.dre.idx.cr` fica com ponteiros soltos. Atualizar o `record_count` do catálogo. Registrar o "depois" de todas as estruturas, e não só de 7 das 24. Separar a ocupação da B+ por nível: internos, folhas e blocos de ponteiros. Base: proposta §6.1, item 1 ("cada estrutura auxiliar (níveis de índice…) antes e depois").
8. **Correções rápidas:** ADR 0007, linhas 67 e 71, ainda citam a tabela que o PR removeu, e a linha 52 diz "perde feio"; em `bench/costs.py`, a citação da faixa secundária deve ser §15.3.2, p. 698, e não 15.3.1; no ADR 0011, linha 11, atribuir *h* − 1 + *b* + *n* ao Elmasri S6 (p. 715), já que o A6 do Silberschatz é (*h_i* + *n*); docstrings de uma linha (`costs.py:50-53` e os módulos `experiments.py`, `stress.py` e `plots.py`); `CR_LOW`/`CR_HIGH` → `CR_ABOVE`/`CR_BELOW`; "cenário" → "caso" em `bench/stress.py`; apagar o parâmetro `log` de `bars`; renomear ou embutir `primary_of`; corrigir a docstring de `data_policy`; estender `tests/bench/test_experiments.py:36` aos índices do heap depois da manutenção.

## O que a IA mudou no caminho

- **Item 6:** filtrar só `minidb/monitor` não bastava, porque os registros que o Monitor segura são alocados pelo armazenamento. O estresse mede a memória alocada em `minidb/monitor` e `minidb/storage`, amostrada a cada 500 requisições ao pool. O perfil achou a causa do pico: `HeapFile.scan` guardava a cópia do último bloco depois de chegar ao fim do arquivo, e numa passada de intercalação as runs já lidas ficam abertas até o fim da passada. Com *M* = 4, eram 113 runs e 9.865 registros copiados fora do pool. O scan agora solta a cópia ao terminar.
- **Item 7:** a manutenção remove e insere a mesma quantidade de alunos, então o `record_count` do catálogo não muda e não precisou de atualização.
- **Item 5:** 964d348 ficou de fora porque mexe nas áreas lidas e nas fases medidas, sem um dado que dispare um resultado diferente. Entraram também 253e7cd (ordem física das runs), 1ae47ae (partições em listas fora do pool) e 17e52c2 (entrada da ordenação fora da área de trabalho).

## Segunda rodada: achados da revisão dos commits novos

Uma sessão separada (Claude Opus 5.5, esforço alto) rodou `/mattpocock-skills:code-review` sobre `fe5c2b6..HEAD`. Dos achados, três viraram correção; o sort-merge pelo índice registro a registro ficou como decidido antes. Mensagem literal do usuário:

> Sim, aplique

- Código morto no hash join sem partições: a tabela nunca estoura o limite quando `data_blocks` cabe nele.
- Teste do scan do heap: ao terminar, ele não guarda cópia de bloco.
- Docstring da faixa secundária como adaptação da fórmula do Elmasri (p. 715).
