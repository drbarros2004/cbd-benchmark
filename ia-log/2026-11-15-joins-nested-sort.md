# Nested-loop em blocos e sort-merge

Ferramenta: Antigravity

## Prompt

> Continue a issue #30 implementando as junções nested-loop em blocos e sort-merge para o caso obrigatório mestre-detalhe.
>
> O nested-loop deve receber explicitamente relação externa e interna, copiar no máximo M-2 blocos da externa por grupo, reler a interna por grupo e devolver uma linha por next sem materializar o resultado.
>
> O sort-merge deve reutilizar a ordenação externa já implementada. Para o caso obrigatório, considere a relação mestre no lado esquerdo com chave UNIQUE e faça streaming sobre todas as linhas repetidas da relação detalhe. Separe contadores das fases sort e join.
>
> Quando os nomes dos campos de junção forem iguais, omita a segunda cópia da coluna no resultado, como em JOIN ... USING/NATURAL JOIN. Compare os resultados como multiconjunto com SQLite e teste o limite M-2 do nested-loop.
