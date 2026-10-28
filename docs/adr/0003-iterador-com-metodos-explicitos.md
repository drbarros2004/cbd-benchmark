# Iterador com métodos explícitos open/next/close

As primitivas do Mini Monitor e as operações das organizações de arquivo são classes com métodos `open()`, `next()` e `close()` explícitos, e não geradores do Python. É a forma que o enunciado e os livros usam, o que deixa o código igual ao que aparece no relatório e nos slides. Ela também separa as fases da medição: o trabalho bloqueante de algoritmos como sort-merge e hash join acontece no `open()`, e a bancada consegue contar os blocos de cada fase separadamente.

## Opções consideradas

- **Geradores**: mais idiomáticos e mais curtos, com `close()` executando os `finally` onde fica o unpin. Descartados porque adiam o trabalho do `open()` para o primeiro `next()` e escondem o momento do pin e do unpin, o que dificulta o code review e a explicação do código.
