# Nested-loop em blocos e sort-merge

Ferramenta: Codex

## Prompt

> Continue a issue #30 implementando as junções nested-loop em blocos e sort-merge para o caso obrigatório mestre-detalhe.
>
> O nested-loop deve receber explicitamente relação externa e interna, copiar no máximo M-2 blocos da externa por grupo, reler a interna por grupo e devolver uma linha por next sem materializar o resultado.
>
> O sort-merge deve reutilizar a ordenação externa já implementada. Para o caso obrigatório, considere a relação mestre no lado esquerdo com chave UNIQUE e faça streaming sobre todas as linhas repetidas da relação detalhe. Separe contadores das fases sort e join.
>
> Quando os nomes dos campos de junção forem iguais, omita a segunda cópia da coluna no resultado, como em JOIN ... USING/NATURAL JOIN. Compare os resultados como multiconjunto com SQLite e teste o limite M-2 do nested-loop.

## Review de desempenho

Durante a execução oficial em `scale = 1`, o caso `Aluno ⋈ Inscricao` revelou que o nested-loop em blocos preservava o padrão de E/S esperado, mas ainda comparava cada linha interna com todas as linhas do grupo externo. Com 20 mil alunos e cerca de 200 mil inscrições, isso tornava o custo de CPU dominante.

O grupo externo passou a manter, apenas enquanto seus até `M - 2` blocos estão carregados, um mapa em memória da chave de junção para as linhas correspondentes. A relação interna continua sendo percorrida uma vez por grupo e as leituras físicas permanecem as do block nested-loop. O mapa elimina comparações que não podem casar e preserva a ordem das linhas externas com a mesma chave.

No caso `large_large/a` com `scale = 0.1`, a execução produziu 19.953 linhas, exatamente a cardinalidade esperada, em 1,559 s para uma repetição do operador. Os testes também cobrem múltiplas linhas externas com a mesma chave para garantir a multiplicidade do resultado.
