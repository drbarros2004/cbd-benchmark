# B+ tree, hash estático e índices secundários no disco simulado

## B+ tree

Os registros ficam nas folhas, em ordem pela tupla de campos de organização. Na organização NOT UNIQUE, acrescentamos os campos da chave primária que ainda não aparecem nessa tupla. A organização continua definida pelo campo NOT UNIQUE; a chave primária só desempata seus valores repetidos. Os separadores internos usam a chave completa. Uma busca somente pelo campo de organização compara o prefixo e começa no lado esquerdo quando o separador coincide com o limite inferior da faixa. As folhas encadeadas permitem continuar a leitura sem voltar à raiz.

Cada nó ocupa um bloco. A folha usa o tamanho real dos registros codificados, incluindo quatro bytes de slot por registro. Ela divide quando esses bytes excedem o espaço útil, após descontar os cabeçalhos do nó e da slotted page. A divisão escolhe o corte que mais aproxima as duas metades em bytes, mantendo a ordem e fazendo cada registro caber inteiro. Um registro maior que meia folha é rejeitado antes de alterar o arquivo: com esse limite, toda folha cheia se divide em duas, como no Silberschatz (seção 14.3.3.1, p. 641, e seção 14.4.1, p. 651). O maior registro que o esquema permite, o de Aluno, tem 474 bytes, bem abaixo da meia folha de um bloco de 2 KB, que tem 1019 bytes.

A remoção tenta restaurar metade do espaço útil com uma folha irmã. Se os registros juntos cabem em um bloco, ocorre fusão; caso contrário, são redistribuídos pelo corte mais equilibrado em bytes. Metade é a meta de ocupação: com registros indivisíveis de tamanhos diferentes, pode ser impossível preencher ambas as folhas até esse limite. A divisão escolhe a distribuição mais próxima que cabe, e o desvio de uma metade fica limitado ao tamanho de uma entrada. O nó interno continua contando entradas, com capacidade calculada pelo tamanho máximo do separador e do ponteiro. Fora da raiz, seu mínimo de filhos é metade do fan-out arredondada para cima. A carga usa inserções individuais.

Silberschatz, Korth e Sudarshan, *Database System Concepts*, 7ª edição, §14.4.1, p. 650–652, descreve registros nas folhas e redistribuição entre blocos; §14.4.3, p. 653, usa espaço ocupado para entradas de comprimento variável. A divisão por bytes evita reservar o tamanho máximo de cada VARCHAR quando seu valor real é menor.

Uma alteração na folha pode mudar o ponteiro físico de um registro primário da B+ tree. O índice secundário recebe a organização primária em seu parâmetro primary e deriva dela o esquema da referência lógica. BPlusFile.reference devolve a chave completa; read e delete aceitam essa tupla e chegam ao registro por uma descida desde a raiz, mesmo com muitas repetições do campo de organização. Uma leitura com área de dados vazia pede h blocos, onde h é a altura da árvore. As buscas find e find_all mantêm a consulta por campo de organização, e as faixas usam esse mesmo prefixo. Heap e hash usam o ponteiro físico, pois os slots dos demais registros sobrevivem a inserções e remoções.

Silberschatz, Korth e Sudarshan, *Database System Concepts*, 7ª edição, §14.3.5, p. 649–650, descreve o uso da chave primária para distinguir valores repetidos; §14.4.2, p. 652–653, descreve referências lógicas em índices secundários quando os registros podem mudar de bloco. Esses dois mecanismos juntos permitem resolver cada referência com uma busca pela chave completa, com custo proporcional à altura.

## Hash estático

O arquivo grava o número de buckets e reserva um bloco inicial contíguo por bucket. CRC32 da chave binária determina o bucket por módulo, com distribuição reproduzível entre processos. As chaves do domínio universitário são inteiros, códigos, textos, datas ou tuplas desses valores. A codificação do registro delimita os campos variáveis, e o CRC32 mistura os bytes dessas representações, inclusive os prefixos comuns dos códigos e os valores inteiros consecutivos. O objetivo é dispersar esses valores no domínio da bancada. O fator de carga e as cadeias medidas permitem conferir essa escolha com os dados reais.

Cada bloco tem uma slotted page e um ponteiro de overflow. A inserção reaproveita espaço na cadeia e aloca outro bloco sob demanda. Um bloco de overflow vazio volta à lista de blocos livres. No hash estático, registros com valor repetido ficam no mesmo bucket e sua cadeia de overflow. Esse desbalanceamento faz parte do custo medido, inclusive quando mais buckets deixam outros blocos vazios.

O número de buckets é obrigatório na construção do arquivo e do índice. A montagem usa M = ⌈r / (bfr · f)⌉, onde r é o número esperado de registros, bfr é a quantidade estimada por bloco de bucket, já descontados o ponteiro e os cabeçalhos, e f é o fator de carga escolhido entre 0,7 e 0,9. Para registros variáveis, bfr usa o tamanho médio codificado da base e o custo dos slots. A montagem mantém M fixo durante a medição. O hash secundário UNIQUE aplica a mesma regra às suas entradas e guarda a chave com o ponteiro físico do heap.

Elmasri e Navathe, *Fundamentals of Database Systems*, 7ª edição, §16.8.1, p. 575, recomenda ocupação entre 70% e 90%; §16.8.2, p. 575–577, estende o endereçamento para buckets em disco e trata overflow. A fórmula acima adapta a ocupação por endereço à capacidade de vários registros em cada bucket.

## Listas do índice secundário

Cada valor da B+ tree secundária ocupa uma única entrada na folha. A entrada aponta para blocos de referências encadeados, com o endereço da cauda no primeiro bloco. As referências saem em ordem de inserção e são entregues em fluxo. Essa ordem depende da carga do índice e pode afetar o reaproveitamento dos blocos de dados. A lista usa pelo menos um bloco por valor distinto, e suas leituras são contabilizadas na área de índice do buffer pool.
