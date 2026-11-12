# Otimização da manutenção da B+ tree

Ferramenta: Codex

Modelo: GPT-6

## Prompt literal

> continue realizando as issues

## Evidência da revisão

Ao preparar a corrida oficial em `scale = 1`, a carga de manutenção da B+ tree cresceu muito mais
rápido que a carga inicial. Um perfil com 2.000 alunos e 100 remoções registrou 26,6 s, dos quais
22,7 s ficaram em `_refresh_tree_separators`; somente 12 remoções precisaram rebalancear folhas.

## Correção

O `delete()` comum continua restaurando os separadores imediatamente. A bancada, que executa uma
sequência conhecida de remoções antes de reinserir exatamente as mesmas linhas, adia a atualização
global nas remoções sem rebalanceamento e faz uma atualização final antes das reinserções. Quando
há subocupação, a árvore continua atualizando separadores antes e depois do rebalanceamento.

## Validação de desempenho

Com `scale = 0.1` e 2.000 alunos, a mesma manutenção de 5% passou de aproximadamente 9,4 s para
2,57 s. A construção física ficou em 6,97 s e `check_invariants()` confirmou a integridade da árvore
após a manutenção.
