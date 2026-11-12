# Reuso da configuração física entre repetições

## Prompt

> continue realizando as issues

## Evidência observada

Na primeira execução oficial em `scale = 1`, a construção da B+ tree da seleção `unique_eq_dre`
foi repetida para cada repetição da mesma célula. A primeira construção do cenário B levou cerca de
16 minutos antes de a repetição seguinte iniciar outra construção equivalente.

## Correção

As repetições agora reutilizam a mesma configuração física, pois as operações medidas são somente
leitura e `measure()` esvazia dados, índices e área de trabalho antes de cada execução. A carga de
manutenção continua fora da medição e é executada uma vez depois das repetições que compartilham a
mesma configuração. Na seleção, configurações fisicamente idênticas também são reutilizadas entre
predicados. Na junção, os três algoritmos compartilham a configuração do mesmo par e cenário.
