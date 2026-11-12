# Nested-loop em blocos e sort-merge

O nested-loop recebe explicitamente a relação externa e a interna. Ele copia no máximo `M - 2` blocos da externa por grupo, reinicia o cursor da interna para cada grupo e produz o resultado uma linha por vez. As cópias de bloco dos cursores contam como frames conceituais da área de trabalho, conforme a decisão dos cursores de armazenamento. Um frame fica para o bloco corrente da interna e outro para a linha de saída, sem materializar o resultado.

Para a junção mestre-detalhe, a menor relação deve ser escolhida como externa quando isso reduz o número de passadas sobre a interna. A bancada continua escolhendo explicitamente os lados para cada configuração, porque tamanhos e organizações variam entre experimentos.

O sort-merge obrigatório recebe a tabela mestre, cuja chave de junção é UNIQUE, no lado esquerdo. As duas entradas passam pela ordenação externa e a fase de intercalação mantém apenas a linha corrente de cada lado. Quando encontra uma chave da mestre, ela é combinada em streaming com todas as linhas consecutivas da detalhe que têm a mesma chave. O equijoin opcional muitos-para-muitos fica fora deste recorte porque exige preservar um grupo repetido de um dos lados, possivelmente em disco.

Os contadores do sort-merge são separados em `sort`, que cobre as duas ordenações, e `join`, que cobre a leitura das runs finais e a intercalação. O resultado não é gravado.

## Partition-hash join

O hash join usa `M - 1` partições por nível. As duas relações são particionadas em heaps temporários da área `WORK`, usando BLAKE2b determinístico sobre a codificação da chave e o nível de reparticionamento. A relação de construção é escolhida explicitamente pela bancada.

Na fase de junção, uma partição da relação de construção com até `M - 1` blocos é carregada em uma tabela hash em memória e a partição correspondente da outra relação é sondada bloco a bloco. Se a partição não couber, as duas partições correspondentes são reparticionadas com outro nível do hash. Se o maior bucket não diminuir, caracterizando skew sem progresso, aquele par cai para nested-loop em blocos, mantendo o limite de memória e garantindo término.

Os contadores ficam separados em `partition` para o primeiro particionamento e `join` para reparticionamentos recursivos, construção, sondagem e eventual fallback por skew.

## Reuso da organização primária

Quando a bancada informa explicitamente que uma entrada do sort-merge já está organizada em B+ pelo campo da junção, o operador percorre as folhas encadeadas e não cria runs para esse lado. A fase `sort` mede apenas os lados que realmente precisaram de ordenação.

Quando os dois lados do partition-hash já são hashes primários sobre os campos da junção e usam o mesmo número de buckets, a bancada pode pedir o reuso dessas partições. O operador junta buckets correspondentes diretamente. Se um bucket da relação de construção exceder `M - 1` blocos, somente esse par é materializado em `WORK` e segue para o reparticionamento recursivo já usado no caminho geral.
