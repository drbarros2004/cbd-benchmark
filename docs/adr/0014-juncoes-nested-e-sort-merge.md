# Junções do Mini Monitor

As três junções do enunciado são iteradores `open/next/close` que devolvem uma linha por vez, sem gravar o resultado. Os campos de mesmo nome nos dois lados aparecem uma vez só, como no NATURAL JOIN, e uma chave com `NULL` não casa com nada, como no SQLite. *M* é o número de frames da área `WORK`.

## Nested-loop em blocos

`BlockNestedLoopJoin` lê a relação externa pela área de trabalho em grupos de *M* − 2 blocos e, para cada grupo, percorre a interna inteira, lida de passagem pela área dela (Silberschatz, seção 15.5.2, p. 707). Os dois frames restantes são o da interna e o da saída. O custo é *b_r* + ⌈*b_r* / (*M* − 2)⌉ · *b_s*.

Os registros do grupo são copiados num dicionário pela chave de junção, para não comparar cada linha da interna com o grupo inteiro. O dicionário nunca passa de *M* − 2 blocos de registros, e esses blocos ocupam os frames da área de trabalho, onde foram lidos. O enunciado só aponta como defeito a junção com listas ou dicionários maiores que a área reservada.

A externa deve ser a relação menor, porque cada grupo dela custa uma leitura inteira da interna. O enunciado pede atenção a essa escolha, e a bancada a faz ao montar cada configuração.

## Sort-merge

`SortMergeJoin` ordena as duas entradas com a ordenação externa no `open()` e as intercala no `next()`, como o iterador de merge-join do livro (seção 15.7.2, p. 727). A primeira linha de cada entrada só é lida no primeiro `next()`, e assim o `open()` custa exatamente as duas ordenações. A relação esquerda é a mestre, com a chave de junção UNIQUE. A intercalação guarda só a linha corrente de cada lado e combina a linha da mestre com todas as da detalhe que têm a mesma chave. Uma chave repetida na esquerda levanta erro. O equijoin opcional em campo NOT UNIQUE exigiria guardar um grupo repetido de um lado (seção 15.5.4.1, p. 709) e fica fora.

O custo é a ordenação de cada entrada com a run final gravada mais a leitura das duas runs finais, *b_r* + *b_s* (seção 15.5.4.2, p. 710–711).

## Partition-hash

`PartitionHashJoin` recebe a relação de construção e a de sondagem (seção 15.5.5, p. 712–717). A construção deve ser a menor (p. 714), e a bancada escolhe os lados. Se ela cabe nos *M* − 1 frames, como Curso ou Disciplina, o `open()` a lê pela área de trabalho para a tabela hash em memória, e o `next()` lê a sondagem uma vez: *n_h* = 0, sem partições, e o custo cai para *b_r* + *b_s* (p. 717). Nos demais casos, o `open()` particiona as duas em *M* − 1 partições: um frame lê a entrada, e cada partição tem um buffer de saída. O fim de cada partição fica pinado na área de trabalho enquanto recebe registros e é gravado uma vez, quando enche, como no Elmasri (seção 18.4.4, p. 674). O `next()` carrega cada partição da construção numa tabela hash em memória e sonda a partição correspondente, bloco a bloco.

A função de partição é o BLAKE2b da chave, com o nível do particionamento como sal: cada nível usa outra função, como o livro pede (p. 714). Se uma partição da construção passa de *M* − 1 blocos, o par é particionado de novo no nível seguinte. Se tudo cai numa só partição, as chaves repetidas impedem o hash de separar o par, e ele é juntado por nested-loop em blocos, como o livro sugere para o overflow que o reparticionamento não resolve (seção 15.5.5.3, p. 715).

Sem reparticionamento, o custo é 3(*b_r* + *b_s*) + 4*n_h*, em que o termo 4*n_h* vem dos blocos parcialmente cheios das partições (p. 716).

## O que cada algoritmo aproveita em cada configuração

| Configuração | Nested-loop | Sort-merge | Partition-hash |
|---|---|---|---|
| a. sem acesso nos dois lados | nada | ordena os dois | particiona os dois |
| b. organização primária em um lado | nada | não ordena o lado em B+ | particiona os dois |
| c. organização primária nos dois | nada | não ordena os lados em B+ | com hash nos dois, usa os buckets como partições |
| d. primária em um lado, índice secundário no outro | como b | lê a detalhe pelo índice | como b |
| e. índice secundário nos dois | como a | lê a detalhe pelo índice | como a |

A entrada ordenada do sort-merge é a B+ primária nos campos da junção, lida pelas folhas encadeadas (`left_ordered` e `right_ordered`), ou a detalhe lida em ordem de chave pelo índice B+ secundário (`right_index`). Os dois livros descrevem essa variação do sort-merge (Silberschatz, seção 15.5.4.3, p. 712; Elmasri, seção 18.4, p. 669): a detalhe não é ordenada, mas cada referência do índice lê o bloco do seu registro, e com o heap embaralhado esse é quase sempre um bloco por registro. Em e, só a detalhe usa o índice: o índice da mestre é hash, porque o campo é `UNIQUE`, e um hash não se lê em ordem. O nested-loop em blocos e o partition-hash não usam índice em nenhum dos livros, e nesses dois d mede o mesmo que b, e e mede o mesmo que a.

O merge-join híbrido do Silberschatz (mesma página) evita o acesso por registro: junta a relação ordenada com as folhas do índice, ordena o resultado pelos endereços e só então lê os registros, em ordem física. Ele não entra porque é uma técnica à parte, fora dos três algoritmos do enunciado.

O reuso dos hashes primários (`reuse_primary_hash`) exige a mesma função nos dois lados: os mesmos campos de junção, os mesmos tipos de chave e o mesmo número de buckets. Na configuração c do hash, a bancada cria os dois arquivos com o mesmo número de buckets. Cada bucket é uma partição pronta, e o custo cai para *b_r* + *b_s*. Um bucket da construção maior que *M* − 1 blocos é detectado ao montar a tabela e reparticionado.

## Medido e fórmula

Um exemplo fora da matriz, medido com *M* = 16 e a base da seed 1 em `scale` = 1 carregada nos heaps por `insert`, enquanto a bancada carrega pelo `appender`: `Turma` (64 blocos) ⋈ `Inscrição` (1415 blocos).

| Algoritmo | Fórmula (leituras / gravações) | Medido |
|---|---|---|
| Nested-loop, MRU na área de dados | 7139 / 0 | 7075 / 0 |
| Sort-merge | 5852 / 4373 | 5854 / 4476 |
| Partition-hash | 2988 / 1509 | 2976 / 1527 |

- **Nested-loop:** a externa vai em grupos de *M* − 2 = 14 blocos, ⌈64 / 14⌉ = 5 grupos, e cada grupo lê a interna inteira. A área de dados também tem 16 frames, e com MRU os 16 blocos da interna que ficam nela são acertos em cada uma das 4 passadas depois da primeira: 16 × 4 = 64 leituras abaixo da fórmula. Com LRU, as duas coincidem.
- **Sort-merge:** o `next()` lê exatamente as duas runs finais, 64 + 1415 blocos. As ordenações gravam 101 runs: `Turma` tem 4 runs iniciais e 1 final, e `Inscrição` tem 89 iniciais, 6 da primeira passada e 1 final. Os cabeçalhos delas são 101 das 103 gravações a mais. As outras 2, e as 2 leituras a mais, vêm das runs de `Turma`, que tem registros de tamanho variável. O `insert` do heap encaixa um registro pequeno na sobra de um bloco anterior, e a run, gravada em ordem, nunca volta a um bloco anterior; por isso uma run pode ter um bloco a mais que a parte da entrada que ela ordena.
- **Partition-hash:** o `open()` lê exatamente as duas relações. Cada uma das 30 partições, *M* − 1 = 15 por relação, termina num bloco parcialmente cheio, e as partições somam 18 blocos a mais que as relações. Esses 18 blocos são as 18 leituras a mais do `next()`, e com os cabeçalhos das 30 partições dão as 48 gravações a mais. O termo 4*n_h* do livro (p. 716), que a fórmula da bancada inclui, é o limite desse excesso: até um bloco parcial por partição em cada relação, gravado e lido, 60 transferências aqui; a medida tem 36.

## Opções consideradas

- **Comparar cada linha da interna com todas as linhas do grupo externo:** a mesma contagem de blocos, mas com 20 mil × 200 mil comparações em `Aluno` ⋈ `Inscrição`.
- **Partições com um buffer em memória fora do pool, gravado em rajadas no fim do arquivo:** as rajadas não coincidem com os blocos. Cada rajada completa o fim parcial da partição e aloca outro bloco, e a LRU expulsa o fim incompleto de outra partição, que é relido e regravado. Medido numa base anterior, com `Turma` de 23 blocos e `Inscrição` de 494: 1537 leituras e 1050 gravações contra 1034 e 517 da fórmula.
- **Partições sem buffer e sem pin:** na mesma base anterior, 1190 leituras e 703 gravações, pelo mesmo motivo.
- **Erro em vez de nested-loop quando o hash não separa as chaves:** a matriz não gera esse caso, mas o livro o resolve, e o nested-loop garante o término.
