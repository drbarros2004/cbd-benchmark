# Matriz de seleção da bancada

## Prompt literal

> Continue a issue #31 implementando a matriz de 15 células de seleção descrita no ROADMAP. Gere a base uma vez e carregue o SQLite de referência uma vez. Rode igualdade UNIQUE em `Aluno.dre`, faixas NOT UNIQUE `cr > 9` e `cr < 5`, e as faixas UNIQUE opcionais `dre < 125020000` e `dre < 126000000`, sempre nos cenários a, b e c.
>
> No cenário a use heap sem índice. No b use B+ primária no campo do predicado. No c use hash secundário UNIQUE para DRE e B+ secundária NOT UNIQUE para CR. A faixa em DRE deve manter o hash configurado e cair para scan. Monte e carregue as estruturas fora da medição, valide a cardinalidade de cada célula contra o SQLite e grave um CSV com identificação, custos estimados e medidos e parâmetros físicos.
>
> Complete as fórmulas de custo para B+ primária, hash secundário UNIQUE e faixa via B+ secundária, e exponha somente os metadados físicos necessários para calculá-las. Preserve `open/next/close`, streaming do resultado e todos os acessos de blocos pelo `BufferPool`.
