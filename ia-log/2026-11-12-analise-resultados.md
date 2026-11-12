# Análise dos resultados da bancada

## Prompt

> continue realizando as issues

## Contexto da implementação

A etapa continua a bancada já concluída e prepara os artefatos necessários para tabelas e gráficos do relatório.
Os CSVs de seleção e junção são agregados por célula experimental, mantendo a média das repetições e a comparação
entre transferências físicas medidas e estimadas. A implementação usa apenas a biblioteca padrão para não adicionar
dependências ao projeto exclusivamente para a geração dos resultados.

## Execução oficial

Em 12/11/2026, a execução oficial com `seed = 1` e `scale = 1` produziu 45 linhas em `selection.csv` e 135 em `join.csv`, sempre com três repetições por célula. As 45 células de junção coincidiram com a cardinalidade do SQLite de referência. A análise agregou os resultados em 60 células e gerou `summary.csv`, `summary.md` e oito gráficos SVG em `results/figures/`.
