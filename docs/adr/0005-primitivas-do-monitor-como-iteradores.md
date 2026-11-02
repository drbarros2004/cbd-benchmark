# Primitivas do Mini Monitor como iteradores open/next/close

Cada primitiva do Mini Monitor (`join_block_nested_loop`, `join_sort_merge`, `join_partition_hash` e as seleções) é uma classe com métodos `open()`, `next()` e `close()` explícitos, como no pseudocódigo do Silberschatz (seção 15.7.2, p. 727). O trabalho bloqueante acontece no `open()`: a ordenação externa das entradas no sort-merge e o particionamento no hash join. O `next()` devolve um registro do resultado por vez, e o resultado final não é gravado, porque as fórmulas de custo dos livros não contam essa gravação.

A bancada conta cada fase separadamente com um snapshot dos contadores entre as fases, porque as fórmulas também separam ordenação e intercalação, ou particionamento e junção.

## Opções consideradas

- **Geradores**: mais curtos, mas adiam o trabalho do `open()` para o primeiro `next()` e destoam das operações de arquivo, que também são métodos explícitos.
- **Função que devolve o resultado inteiro**: a mais simples, mas guarda em uma lista resultados de até metade de uma tabela grande, fora do buffer pool.
