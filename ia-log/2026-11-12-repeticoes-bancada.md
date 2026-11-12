# Repetições da bancada

## Prompt literal

> Continue a issue #31 implementando o requisito de repetir cada medição no mínimo três vezes até a variação ficar abaixo de 5%. Use como critério a métrica principal do trabalho, transferências físicas de blocos, e mantenha o tempo de relógio apenas como indicador registrado.
>
> Gere a base e carregue o SQLite uma única vez por experimento. Cada repetição deve reconstruir a configuração física fora do trecho medido, receber número de repetição no CSV e parar quando `(max-min)/média <= 5%`, respeitando um limite máximo configurável para evitar laço infinito.
>
> Integre o mecanismo tanto à matriz de seleção quanto à de NATURAL JOIN e teste separadamente o critério de parada.
