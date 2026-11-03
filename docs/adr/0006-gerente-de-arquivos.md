# Gerente de arquivos

Decisões do gerente de arquivos (`minidb/files/`), na ordem dos parâmetros que o enunciado pede para ele: tamanho e alocação dos blocos, cabeçalho, blocos livres e contadores.

## 1. Tamanho do bloco e técnica de alocação

O bloco tem 4 KB por padrão. O Silberschatz observa que a maioria dos SGBDs usa por padrão blocos de 4 a 8 KB (seção 13.2, p. 588). O tamanho não está entre os fatores que o enunciado manda variar, e o código o recebe como parâmetro, então outro tamanho entra numa configuração sem mudar código.

As categorias de tamanho das tabelas (pequena, média e grande) se medem em blocos em relação à área de trabalho do buffer pool, e se atingem com qualquer tamanho de bloco ajustando o número de registros. O que o tamanho muda é quantos registros a base precisa. Com registros de cerca de 30 bytes mais o slot de 4 bytes da página com slots, cabem cerca de 60 por bloco com 2 KB, 120 com 4 KB e 240 com 8 KB; uma tabela grande da configuração-base, com mais de 256 blocos, precisa de cerca de 30 mil registros com 4 KB e do dobro com 8 KB. Com 4 KB, os registros maiores do esquema, como o de aluno com listas de e-mails, cabem cerca de 20 por bloco.

O disco simulado é um arquivo do sistema operacional para cada estrutura (tabela, índice, arquivo temporário de ordenação ou junção), com alocação contígua: o bloco *n* fica na posição `n × tamanho_do_bloco`. Entre as técnicas que o enunciado oferece (contígua, encadeada ou por extents), a contígua é a mais simples, e a técnica de alocação não está entre os fatores a variar. O contador de seeks continua mostrando o que interessa: a B+ tree e o hash alocam blocos novos no fim do arquivo, então as divisões de folha e os blocos de overflow quebram a ordem física e aparecem como seeks, e o nested-loop em blocos, que alterna entre dois arquivos, também.

`create` de um nome que já existe esvazia o arquivo, e `close` fecha um arquivo, pelo `file_id`, ou todos. Assim os temporários de ordenação e junção reusam os mesmos nomes de uma medição para a outra: a ordenação fecha `run_0` ao terminar, e a seguinte o cria de novo vazio. Um `file_id` nunca é reusado, e os contadores de um arquivo fechado continuam guardados. Uma tabela apagada por um `create` no lugar de um `open` apareceria na conferência dos resultados com o SQLite.

**Opções consideradas**

- **Blocos de 2 KB**: árvores mais altas, mas os registros com listas ficam mais perto de não caber em um bloco.
- **Blocos de 8 KB**: também é um padrão comum, mas cada categoria de tamanho pediria o dobro de registros, o que alonga a geração da base e as medições em Python sem mudar as razões entre tabela e área de trabalho.
- **Um único arquivo "disco" com alocação encadeada ou por extents e diretório de arquivos**: permitiria comparar técnicas de alocação, ao custo de um gerente de arquivos bem maior, para medir um fator que o enunciado não pede e que não muda a contagem de blocos.
- **`create` recusando nome existente**: exigiria apagar os temporários ou dar a eles nomes únicos, uma regra a mais para as primitivas de ordenação e junção.
- **Nomes únicos para os temporários, sem fechar arquivos**: os arquivos abertos se acumulariam a cada ordenação.

## 2. Cabeçalho do arquivo

O bloco 0 de cada arquivo é o cabeçalho, com quatro inteiros sem sinal de 32 bits, little-endian, no início do bloco: o número de blocos do arquivo (contando o cabeçalho e os livres), o primeiro bloco livre, o número de blocos livres e o tamanho de bloco com que o arquivo foi criado. Ao abrir um arquivo, o pool confere o tamanho de bloco gravado contra o da configuração: uma base gerada com blocos de 4 KB aberta numa configuração de 2 KB seria lida como lixo, sem erro. O esquema, a organização e o número de registros ficam no catálogo, não no cabeçalho.

O cabeçalho e a lista de blocos livres são blocos do disco simulado como os demais, e por isso são lidos e gravados pelo buffer pool, que conta cada acesso. O formato desses campos fica aqui, em funções que os leem e escrevem dentro do bloco; alocar e liberar são operações do pool, que busca o bloco 0 como uma página e chama essas funções. Em 100 alocações seguidas, o cabeçalho continua no pool entre uma e outra e custa 1 falta e 99 acertos, como num SGBD que mantém o cabeçalho em memória enquanto o arquivo é usado.

O pool confere cada pedido de página contra o número de blocos alocados e levanta erro antes de qualquer expulsão: um ponteiro de overflow com lixo que aponte para o bloco 9 de um arquivo de 5 blocos aparece na hora. Para não buscar o bloco 0 a cada pedido, o pool guarda esse número por arquivo aberto e o atualiza a cada alocação; é uma cópia derivada, usada na checagem e para informar o número de blocos do arquivo, e nenhuma leitura ou gravação do cabeçalho deixa de ser contada: o pool lê o cabeçalho ao abrir o arquivo, e cada alocação o lê e o grava. Assim um scan descobre onde parar sem pedir o bloco 0, e, com a tabela fora do pool, custa *b_r* leituras, como a fórmula. O gerente de arquivos não faz essa checagem: um bloco além do fim do arquivo do sistema operacional é lido como zeros, porque uma página de vários blocos pode conter blocos ainda não alocados no fim do arquivo.

**Opções consideradas**

- **Cabeçalho só com o número de blocos e o primeiro livre**: abrir a base com outro tamanho de bloco não daria erro.
- **Descritor completo, com organização, esquema e número de registros**: duplicaria o catálogo, e os dois poderiam discordar.
- **O gerente de arquivos lê o cabeçalho direto do disco**: as 100 alocações custariam 100 leituras físicas que o pool não vê, e as leituras deixariam de bater com as faltas.
- **Ler o número de blocos do cabeçalho a cada consulta**: todo scan pediria o bloco 0 e, com a tabela fora do pool, custaria *b_r* + 1 leituras, uma a mais que a fórmula, e o cabeçalho ocuparia um frame da área durante o scan.
- **O gerente de arquivos guarda o cabeçalho em uma variável**: o cabeçalho ocuparia memória fora do pool e suas leituras nunca seriam contadas, escondendo um custo.
- **O gerente de arquivos recusa a leitura além do fim do arquivo**: com um bloco por página, pega os mesmos erros, mas só depois que o pool já expulsou uma página para abrir espaço, e uma página de vários blocos no fim do arquivo daria erro numa leitura legítima.

## 3. Gerência de blocos livres

Os blocos livres formam uma lista encadeada a partir do cabeçalho: cada bloco livre guarda, no início, o número do próximo, e 0 marca o fim da lista, já que o bloco 0 nunca fica livre. Liberar um bloco o põe no início da lista, gravando nele o ponteiro para o antigo primeiro; para isso o bloco é pedido ao pool como qualquer página, e liberar um bloco que não está no pool custa uma falta; alocar tira o primeiro da lista ou, com a lista vazia, acrescenta um bloco no fim do arquivo.

Um bloco novo no fim do arquivo entra no pool zerado e dirty, sem leitura física, porque no disco ele ainda não tem conteúdo. A alocação não conta como requisição, e o `page()` seguinte sobre o bloco é um acerto; a exceção é uma página de vários blocos que já tem blocos alocados e está fora do pool, que precisa ser lida. Assim a geração de runs da ordenação externa de 100 blocos custa 100 leituras e 100 gravações de dados, as 2·*b_r* transferências do Silberschatz (seção 15.4.2, p. 702). A fórmula não conta o cabeçalho de cada arquivo de run, que é um bloco novo e também é gravado: com *M* = 16 e uma run por arquivo, são 7 runs e 107 gravações. Um bloco reaproveitado da lista é pedido ao pool como qualquer página, porque guarda o ponteiro para o próximo livre: conta como requisição e, se não estiver no pool, como falta e leitura. Só então é zerado. Assim toda leitura física vem de uma falta.

O número de blocos livres no cabeçalho dá a ocupação que o enunciado pede antes e depois das cargas de manutenção: um heap de 100 blocos de dados com 20 liberados ocupa 101 blocos no disco, dos quais 80 têm dados. Ele é atualizado na alocação e na liberação, que já leem e gravam o cabeçalho, então não custa transferência a mais.

**Opções consideradas**

- **Gravar o bloco novo zerado na alocação, ou lê-lo do disco no primeiro acesso**: cada bloco novo custaria uma transferência a mais, sem dado nenhum, e a geração de runs de 100 blocos custaria 300 transferências de dados em vez de 200.
- **Contar os blocos livres percorrendo a lista**: cada bloco visitado seria uma leitura, contada pelo pool ou fora dele.

## 4. Contadores de leituras e gravações

O gerente de arquivos conta, por arquivo e no total, as leituras, as gravações, os seeks de leitura e os seeks de gravação. Um acesso é sequencial quando vai ao bloco seguinte ao do acesso físico anterior, no mesmo arquivo, e o anterior é o último acesso ao disco inteiro, não só àquele arquivo; qualquer outro acesso é um seek. As leituras sequenciais são as leituras menos os seeks de leitura, e o mesmo vale para as gravações.

O total de seeks é o *S* da medida de custo do Silberschatz, *b*·*t_T* + *S*·*t_S*, em que *b* são os blocos transferidos (seção 15.2, p. 692). Separar os seeks por tipo de acesso mostra onde eles acontecem: na ordenação externa, a geração de runs grava em sequência, e os seeks aparecem nas leituras da intercalação, que alterna entre as runs.

**Opções consideradas**

- **Um único contador de seeks**: alimentaria a fórmula, mas não diria se o acesso aleatório foi leitura ou gravação, distinção que o enunciado pede.
- **Contadores também para os acessos sequenciais**: são diferenças entre contadores que já existem, e guardar os dois lados poderia ficar inconsistente.
