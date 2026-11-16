# Nested-loop em blocos e sort-merge

O nested-loop em blocos (`BlockNestedLoopJoin`) recebe explicitamente a relação externa e a interna (Silberschatz, seção 15.5.2, p. 707). Ele copia no máximo `M - 2` blocos da externa por grupo, indexa as chaves do grupo atual em memória para evitar comparações redundantes em CPU, reinicia o cursor da interna para cada grupo e produz o resultado uma linha por vez. As cópias de bloco dos cursores contam como frames conceituais da área de trabalho, conforme a decisão dos cursores de armazenamento. Um frame fica para o bloco corrente da interna e outro para a linha de saída, sem materializar o resultado.

Para a junção mestre-detalhe, a menor relação deve ser escolhida como externa quando isso reduz o número de passadas sobre a interna. A bancada continua escolhendo explicitamente os lados para cada configuração, porque tamanhos e organizações variam entre experimentos.

O sort-merge obrigatório (`SortMergeJoin`) recebe a tabela mestre, cuja chave de junção é UNIQUE, no lado esquerdo (Silberschatz, seção 15.5.4, p. 710–713). As duas entradas passam pela ordenação externa e a fase de intercalação mantém apenas a linha corrente de cada lado. Quando encontra uma chave da mestre, ela é combinada em streaming com todas as linhas consecutivas da detalhe que têm a mesma chave. Chaves com `NULL` são ignoradas em ambas as junções, preservando a semântica de igualdade do SQLite. O equijoin opcional muitos-para-muitos fica fora deste recorte porque exige preservar um grupo repetido de um dos lados, possivelmente em disco.

Os contadores do sort-merge são separados em `sort`, que cobre as duas ordenações, e `join`, que cobre a leitura das runs finais e a intercalação. O resultado não é gravado.

## Opções consideradas

- **Comparar linearmente cada linha interna com todas as linhas dos `M - 2` blocos externos**: preserva o mesmo padrão de E/S, mas multiplica o tempo de CPU no caso `Aluno ⋈ Inscrição` (20 mil × 200 mil). O mapa em memória por grupo externo mantém a mesma contagem de blocos e elimina comparações que não podem casar.
- **Rebobinar a relação direita em disco para junções muitos-para-muitos**: aumentaria a complexidade do operador para um caso opcional fora da matriz principal (mestre-detalhe e equijoin UNIQUE têm chave única no lado esquerdo).

## Partition-hash join

O hash join (`PartitionHashJoin`) usa `M - 1` partições por nível (Silberschatz, seção 15.5.5, p. 714–717). As duas relações são particionadas em `HeapFile` temporários da área `WORK`, usando BLAKE2b determinístico sobre a codificação binária da chave (`encode_record`) combinada com o nível de reparticionamento. A relação de construção (`build_left`) é escolhida explicitamente pela bancada, e linhas com `NULL` na chave de junção são descartadas já no particionamento.

Na fase de junção, uma partição da relação de construção com até `M - 1` blocos é carregada em uma tabela hash em memória e a partição correspondente da outra relação é sondada bloco a bloco. Se a partição de construção não couber em `M - 1` blocos, o par de partições correspondente é reparticionado recursivamente com outro nível do hash. Se o maior bucket não diminuir após o reparticionamento, caracterizando skew sem progresso, aquele par cai para `BlockNestedLoopJoin`, mantendo o limite de memória `M` e garantindo término.

Os contadores ficam separados em `partition` para o primeiro particionamento e `join` para reparticionamentos recursivos, construção, sondagem e eventual fallback por skew.

## Reuso da organização primária

Quando a bancada informa explicitamente que uma entrada do sort-merge já está organizada em B+ pelo campo da junção (`left_ordered` ou `right_ordered`), o operador percorre as folhas encadeadas com `scan()` e não cria runs para esse lado. A fase `sort` mede apenas os lados que realmente precisaram de ordenação.

Quando os dois lados do partition-hash já são hashes primários sobre os campos da junção e usam o mesmo número de buckets (`reuse_primary_hash=True`), a bancada pode pedir o reuso dessas partições. O operador junta buckets correspondentes diretamente via `iter_bucket()`. Se um bucket da relação de construção exceder `M - 1` blocos, somente esse par é materializado em `WORK` e segue para o reparticionamento recursivo já usado no caminho geral.


