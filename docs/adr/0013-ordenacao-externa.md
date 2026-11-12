# Ordenação externa na área de trabalho

A ordenação externa recebe uma fonte do armazenamento e usa a área `WORK` do mesmo buffer pool. Uma run inicial contém no máximo os registros de `M` blocos da entrada, onde `M` é o número de frames da área de trabalho. Os registros desses blocos são copiados pelo cursor da fonte, ordenados em memória e gravados em um heap temporário da área `WORK`.

As passadas de intercalação combinam no máximo `M - 1` runs por vez. Cada cursor de run mantém a cópia de no máximo um bloco fora do pool, como definido para os cursores de armazenamento, e a run de saída ocupa o frame restante. Quando há mais de `M - 1` runs, novas passadas são materializadas até restar uma run final.

Ao fim da geração das runs e de cada passada, páginas dirty são gravadas e a área `WORK` é esvaziada. Assim a passada seguinte lê as runs do disco simulado e as transferências não desaparecem por páginas que sobraram da fase anterior. A run final também fica fora do pool antes do consumo pelo operador seguinte.

O operador registra snapshots separados para geração de runs e intercalação. A leitura da run final pelo consumidor fica fora dessas duas fases, porque pertence ao operador que recebe a relação ordenada.
