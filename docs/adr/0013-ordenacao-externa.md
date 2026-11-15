# Ordenação externa na área de trabalho

A ordenação externa recebe uma fonte do armazenamento e usa a área `WORK` do mesmo buffer pool (Silberschatz, seção 15.4, p. 701–703). Uma run inicial contém no máximo os registros de `M` blocos da entrada, onde `M` é o número de frames da área de trabalho. Os registros desses blocos são lidos pelo cursor da fonte, ordenados em memória (posicionando `NULL` antes dos valores escalares) e gravados com `append` no último bloco de um `HeapFile` temporário da área `WORK`, preservando a ordem física mesmo com registros de tamanho variável.

As passadas de intercalação combinam no máximo `M - 1` runs por vez. Cada cursor de run mantém a cópia de no máximo um bloco fora do pool, como definido para os cursores de armazenamento, e a run de saída ocupa o frame restante. Quando há mais de `M - 1` runs, novas passadas são materializadas até restar uma run final.

Ao fim da geração das runs e de cada passada, as páginas dirty são gravadas com `force_write()` e a área `WORK` é esvaziada. Assim a passada seguinte lê as runs do disco simulado e as transferências batem com a fórmula, sem páginas herdadas da fase anterior. A run final também fica fora do pool antes do consumo pelo operador seguinte.

O operador registra snapshots separados para geração de runs (`run_generation`) e intercalação (`merge`). A leitura da run final pelo consumidor fica fora dessas duas fases, porque pertence ao operador que recebe a relação ordenada.

## Opções consideradas

- **Gravar runs com `insert()` comum do heap**: reutilizaria lacunas de blocos anteriores quando uma linha menor sucedesse uma linha maior que alocou bloco novo, quebrando a ordem física da run.
- **Manter páginas na área `WORK` entre a geração de runs e a intercalação**: economizaria leituras na última run gerada, mas afastaria a contagem medida da fórmula clássica `2·b_r` por passada.
- **Entregar o último merge direto no `next()` sem materializar a run final**: evitaria uma passagem quando há múltiplas runs, mas impediria que o sort-merge join rebobinasse grupos de valores repetidos na relação interna.
