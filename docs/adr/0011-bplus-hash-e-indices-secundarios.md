# B+ tree, hash estático e índices secundários no disco simulado

## B+ tree

Os registros ficam nas folhas, em ordem pela tupla de campos de organização. O nó interno guarda o primeiro filho no cabeçalho e um separador com o ponteiro para cada filho seguinte. A busca começa pelo lado esquerdo quando o separador coincide com o limite inferior da faixa, pois as repetições podem ocupar folhas vizinhas. As folhas encadeadas permitem continuar a leitura sem voltar à raiz.

Cada nó ocupa um bloco. A capacidade em entradas é calculada pelo maior tamanho de registro ou separador admitido pelo esquema, incluindo o diretório de slots. Em nós fora da raiz a ocupação mínima é metade da capacidade de folhas arredondada para cima e metade do fan-out interno em filhos arredondada para cima. A capacidade conservadora pode deixar bytes livres com registros variáveis curtos, mas permite dividir e redistribuir por contagem com garantia de que as entradas cabem. O bloco precisa comportar pelo menos duas entradas de cada tipo. A carga usa inserções individuais.

Uma alteração na folha pode mudar o ponteiro físico de um registro primário da B+ tree. No índice secundário dessa organização, a referência lógica guarda o campo de organização e, se ele permite duplicatas, também a chave primária para identificar o registro entre os encontrados. Heap e hash podem usar o ponteiro físico, pois os slots dos demais registros sobrevivem a inserções e remoções.

## Hash estático

O arquivo grava o número de buckets e reserva um bloco inicial contíguo por bucket. CRC32 da chave binária determina o bucket por módulo, com distribuição reproduzível entre processos. Cada bloco tem uma slotted page e um ponteiro de overflow. A inserção reaproveita espaço na cadeia e aloca outro bloco sob demanda. Um bloco de overflow vazio volta à lista de blocos livres. Valores muito frequentes podem produzir cadeias longas mesmo com mais buckets, pois todos os registros da mesma chave encaminham para o mesmo bucket.

O número de buckets é um parâmetro da montagem. A bancada pode escolhê-lo em função do volume e do fator de carga desejado, mantendo-o fixo durante a medição. O hash secundário UNIQUE usa o mesmo formato e guarda a chave com o ponteiro físico do heap.

## Listas do índice secundário

Cada valor da B+ tree secundária ocupa uma única entrada na folha. A entrada aponta para blocos de referências encadeados, com o endereço da cauda no primeiro bloco. As referências saem em ordem de inserção e são entregues em fluxo. Essa ordem depende da carga do índice e pode afetar o reaproveitamento dos blocos de dados. A lista usa pelo menos um bloco por valor distinto, e suas leituras são contabilizadas na área de índice do buffer pool.
