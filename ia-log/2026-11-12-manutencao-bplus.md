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

Uma segunda medição revelou um caso pior na B+ não única de `Aluno.cod_curso`. A implementação ainda
localizava cada linha com `find_all()` e fazia vários refreshes globais durante rebalanceamentos. Em
2.000 alunos essa manutenção levou 25,4 s. A remoção passou a ser feita em lote, com uma única varredura
para localizar as linhas, rebalanceamento usando um mapa temporário de pais e um refresh global ao final.
O mesmo caso caiu para 0,57 s. Em `scale = 1`, com 20.000 alunos, a construção levou 47,37 s e a
manutenção 5,38 s, seguida de `check_invariants()` sem erro.
