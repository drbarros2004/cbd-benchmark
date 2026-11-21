# B+ tree, hash estático e índices secundários no disco simulado

## B+ tree

Os registros ficam nas folhas, em ordem pela tupla de campos de organização. Na organização NOT UNIQUE, acrescentamos os campos da chave primária que ainda não aparecem nessa tupla. A organização continua definida pelo campo NOT UNIQUE; a chave primária só desempata seus valores repetidos. Os separadores internos usam a chave completa. Uma busca somente pelo campo de organização compara o prefixo e começa no lado esquerdo quando o separador coincide com o limite inferior da faixa. As folhas encadeadas permitem continuar a leitura sem voltar à raiz.

Cada nó ocupa um bloco. A folha usa o tamanho real dos registros codificados, incluindo quatro bytes de slot por registro. Ela divide quando esses bytes excedem o espaço útil, após descontar os cabeçalhos do nó e da slotted page. A divisão escolhe o corte que mais aproxima as duas metades em bytes, mantendo a ordem e fazendo cada registro caber inteiro. Um registro maior que meia folha é rejeitado antes de alterar o arquivo: com esse limite, toda folha cheia se divide em duas, como no Silberschatz (seção 14.3.3.1, p. 641, e seção 14.4.1, p. 651). O maior registro que o esquema permite, o de Aluno, tem 474 bytes, bem abaixo da meia folha de um bloco de 2 KB, que tem 1019 bytes.

A remoção tenta restaurar metade do espaço útil com uma folha irmã. Se os registros juntos cabem em um bloco, ocorre fusão; caso contrário, são redistribuídos pelo corte mais equilibrado em bytes. Metade é a meta de ocupação: com registros indivisíveis de tamanhos diferentes, pode ser impossível preencher ambas as folhas até esse limite. A divisão escolhe a distribuição mais próxima que cabe, e o desvio de uma metade fica limitado ao tamanho de uma entrada. O nó interno continua contando entradas, com capacidade calculada pelo tamanho máximo do separador e do ponteiro. Fora da raiz, seu mínimo de filhos é metade do fan-out arredondada para cima.

**Ordem e fan-out.** Com blocos de 4 KB, o nó tem 4087 bytes úteis, depois dos 5 bytes do cabeçalho do nó e dos 4 da slotted page. O nó interno guarda até ⌊4087 / (*s* + 8)⌋ separadores, em que *s* é o maior separador codificado e os 8 bytes são o ponteiro para o filho e o slot. Na B+ de Aluno por DRE, *s* = 5, e o nó guarda 314 separadores, com fan-out 315. Por CR, o separador leva CR e DRE, e são 194 separadores, com fan-out 195. Por `cod_curso`, são 177, com fan-out 178, e na B+ de Inscrição por DRE e no índice secundário por CR, 240, com fan-out 241. A folha não tem ordem fixa: guarda registros enquanto os bytes couberem, cerca de 22 alunos quando cheia. As árvores de Aluno têm 3 níveis; por DRE, são 1, 8 e 1311 blocos da raiz às folhas.

**Carga registro a registro.** A árvore é carregada por inserções individuais, na ordem embaralhada da base. Com inserções em ordem aleatória, o Silberschatz espera nós mais de dois terços cheios (seção 14.3.4, p. 649), e a medida confirma: a B+ de Aluno por DRE tem 1311 folhas, contra os 907 blocos do heap de Aluno, que a carga em sequência enche, uma ocupação de cerca de 69%. A carga em massa (seção 14.4.4, p. 653–655) ordena as entradas e monta a árvore de baixo para cima com as folhas cheias: daria cerca de 907 folhas, e um scan ou uma faixa larga leria cerca de 30% menos blocos. A inserção individual deixa a árvore no estado em que ela fica depois de inserções e remoções, como as da carga de manutenção, e a carga em massa seria um segundo algoritmo de construção, fora das operações medidas. A diferença de ocupação explica por que um scan da B+ lê mais blocos que o do heap da mesma tabela.

**Opções consideradas**

- **Carga em massa**: folhas cheias e cerca de 30% menos blocos lidos num scan ou numa faixa larga, mas a árvore medida não seria a que inserções e remoções produzem, e a construção teria um caminho de código a mais.
- **Ordem fixa nas folhas, pelo maior registro**: a folha reservaria 474 bytes para cada aluno, o maior registro possível, e guardaria 8 em vez de cerca de 22.

Silberschatz, Korth e Sudarshan, *Database System Concepts*, 7ª edição, §14.4.1, p. 650–652, descreve registros nas folhas e redistribuição entre blocos; §14.4.3, p. 653, usa espaço ocupado para entradas de comprimento variável. A divisão por bytes evita reservar o tamanho máximo de cada VARCHAR quando seu valor real é menor.

Uma alteração na folha pode mudar o ponteiro físico de um registro primário da B+ tree. O índice secundário recebe a organização primária em seu parâmetro primary e deriva dela o esquema da referência lógica. BPlusFile.reference devolve a chave completa; read e delete aceitam essa tupla e chegam ao registro por uma descida desde a raiz, mesmo com muitas repetições do campo de organização. Uma leitura com área de dados vazia pede h blocos, onde h é a altura da árvore. As buscas find e find_all mantêm a consulta por campo de organização, e as faixas usam esse mesmo prefixo. Heap e hash usam o ponteiro físico, pois os slots dos demais registros sobrevivem a inserções e remoções.

Silberschatz, Korth e Sudarshan, *Database System Concepts*, 7ª edição, §14.3.5, p. 649–650, descreve o uso da chave primária para distinguir valores repetidos; §14.4.2, p. 652–653, descreve referências lógicas em índices secundários quando os registros podem mudar de bloco. Esses dois mecanismos juntos permitem resolver cada referência com uma busca pela chave completa, com custo proporcional à altura.

## Hash estático

O arquivo grava o número de buckets no bloco 1 e reserva um bloco inicial contíguo por bucket. O bucket de uma chave é o CRC32 dos bytes da chave codificada, módulo o número de buckets. As chaves da base são inteiros, códigos `CHAR`, reais ou tuplas desses valores, e o CRC32 mistura os bytes de qualquer um deles, inclusive os prefixos comuns dos códigos e os inteiros consecutivos, com o mesmo resultado em qualquer processo.

A medida confere a dispersão. Com 20 mil alunos em 1089 buckets, uma função uniforme põe em média 18,4 alunos em cada bucket, e a quantidade por bucket segue uma distribuição de Poisson. Como um bloco guarda cerca de 22 alunos, essa distribuição prevê cerca de 181 blocos de overflow, e o hash de Aluno por DRE tem 188 (`results/ocupacao.csv`). O overflow que resta vem da variação de uma função uniforme, não de colisões concentradas pela função.

**Opções consideradas**

- **`chave mod N` direto no inteiro**: dispersa bem o DRE, cujos 6 últimos dígitos são sorteados, mas não serve para `cod_curso` nem para CR sem uma conversão para inteiro, que seria outra função.
- **`hash()` do Python**: para texto, muda de um processo para outro, e um arquivo reaberto seria lido com outra função.
- **BLAKE2b**, o hash das partições do hash join: dispersa como o CRC32, mas é mais lento. O hash join o usa porque precisa de uma função diferente a cada nível de particionamento, o que o sal do BLAKE2b dá direto.

Cada bloco tem uma slotted page e um ponteiro de overflow. A inserção reaproveita espaço na cadeia e aloca outro bloco sob demanda. Um bloco de overflow vazio volta à lista de blocos livres. No hash estático, registros com valor repetido ficam no mesmo bucket e sua cadeia de overflow. Esse desbalanceamento faz parte do custo medido, inclusive quando mais buckets deixam outros blocos vazios.

O número de buckets é obrigatório na construção do arquivo e do índice e fica fixo durante as medições. A montagem usa ⌈(*n_r* / *f_r*) · (1 + *d*)⌉, com a folga *d* = 0,2 que o Silberschatz sugere (seção 14.5, p. 660): *n_r* é o número de registros e *f_r*, os registros por bloco. No hash primário, *f_r* é a média de registros por bloco do heap da mesma tabela, que já reflete o tamanho real dos registros variáveis. No hash secundário UNIQUE, que guarda a chave com o ponteiro físico do heap, *f_r* usa o tamanho máximo da entrada, que é fixo. Com a folga de 20%, a ocupação média dos buckets fica em 1 / 1,2 ≈ 83%, dentro da faixa de 70% a 90% que o Elmasri recomenda (seção 16.8.1, p. 575).

A matriz tem três exceções a essa regra:

- **`cod_curso`**, com 10 valores, usa 20 buckets: com 10 ou 12, o CRC32 põe dois ou três cursos no mesmo bucket; com 20, separa todos.
- **A detalhe no cenário c das junções** usa o número de buckets da mestre, para que os buckets dos dois arquivos sirvam de partições do hash join. Inscrição em hash por DRE fica com os 1089 buckets de Aluno, para 1415 blocos de dados, e por isso tem 902 blocos de overflow.
- **O hash de Aluno por CR**, NOT UNIQUE, usa os buckets do hash por DRE. Os alunos de mesmo CR ficam no mesmo bucket, e os 961 valores distintos de CR deixam 612 blocos de overflow. É o desbalanceamento (*skew*) que o enunciado pede para tratar no hash NOT UNIQUE: com mais buckets ele não diminui, porque os registros de um mesmo valor nunca se separam.

**Opções consideradas**

- **Fator de carga escolhido por tabela, entre 0,7 e 0,9**: o mesmo resultado na faixa do Elmasri, com um parâmetro a mais por tabela.
- **Contar *f_r* pelo maior registro possível**: com os registros variáveis de Aluno, caberiam 8 alunos por bloco em vez de cerca de 22, e sairiam quase 3 vezes mais buckets, a maior parte com pouco uso.

## Listas do índice secundário

Cada valor da B+ tree secundária ocupa uma única entrada na folha. A entrada aponta para blocos de referências encadeados, com o endereço da cauda no primeiro bloco. As referências saem em ordem de inserção e são entregues em fluxo. Essa ordem depende da carga do índice e pode afetar o reaproveitamento dos blocos de dados. A lista usa pelo menos um bloco por valor distinto, e suas leituras são contabilizadas na área de índice do buffer pool.
