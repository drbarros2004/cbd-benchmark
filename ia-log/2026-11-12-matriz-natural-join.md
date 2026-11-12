# Matriz de NATURAL JOIN

## Prompt literal

> Continue a issue #31 com a matriz obrigatória de NATURAL JOIN. Rode `Curso ⋈ Disciplina`, `Curso ⋈ Aluno` e `Aluno ⋈ Inscricao`, cada um com nested-loop em blocos, sort-merge e partition-hash nos cenários a, b, c, d e e, produzindo 45 células.
>
> Gere a base uma vez e carregue o SQLite de referência uma vez. Para cada célula, monte as organizações e índices fora da medição, execute o operador por `open/next/close`, valide a cardinalidade contra o SQLite e grave os parâmetros físicos e o custo estimado na mesma infraestrutura CSV da bancada.
>
> Realize os cenários primários com B+ para que o sort-merge possa reutilizar a ordenação. No cenário e, use hash secundário UNIQUE na PK da mestre e B+ secundária NOT UNIQUE na FK da detalhe. Escolha a menor entrada como externa no nested-loop e como lado de construção do partition-hash. Preserve streaming e todos os acessos físicos pelo `BufferPool`.
