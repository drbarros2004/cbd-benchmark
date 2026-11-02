# Cabeçalho e blocos livres lidos pelo buffer pool

O cabeçalho do arquivo (bloco 0) e a lista encadeada de blocos livres são blocos do disco simulado como os demais, e por isso são lidos e gravados pelo buffer pool. Alocar e liberar um bloco são operações do `BufferPool`: ele busca o bloco 0 como uma página e atualiza o cabeçalho. O formato do cabeçalho e dos ponteiros da lista de livres fica no módulo do gerente de arquivos (`minidb/files/`), em funções que leem e escrevem esses campos dentro do bloco; o pool só as chama.

O cabeçalho tem três inteiros: o número de blocos do arquivo (contando o cabeçalho e os livres), o primeiro bloco livre e o tamanho de bloco com que o arquivo foi criado. Cada bloco livre guarda, no início, o número do próximo livre, e 0 marca o fim da lista, já que o bloco 0 nunca fica livre. Ao abrir um arquivo, o pool confere o tamanho de bloco gravado contra o da configuração: uma base gerada com blocos de 4 KB aberta numa configuração de 2 KB seria lida como lixo, sem erro. O esquema, a organização e o número de registros ficam no catálogo, não no cabeçalho.

Assim o custo da alocação é contado como o de qualquer página. Em 100 alocações seguidas, o cabeçalho continua no pool entre uma e outra e custa 1 falta e 99 acertos, como num SGBD que mantém o cabeçalho em memória enquanto o arquivo é usado.

O pool também confere cada pedido de página contra o número de blocos alocados e levanta erro antes de qualquer expulsão; um ponteiro de overflow com lixo que aponte para o bloco 9 de um arquivo de 5 blocos aparece na hora. Para não buscar o bloco 0 a cada pedido, o pool guarda esse número por arquivo aberto e o atualiza a cada alocação, que continua lendo e gravando o cabeçalho pelo pool. Essa variável é uma cópia derivada, usada só na checagem, e não substitui o cabeçalho: nenhuma leitura ou gravação dele deixa de ser contada. O gerente de arquivos não faz essa checagem: um bloco além do fim do arquivo do sistema operacional é lido como zeros, porque uma página de *k* blocos pode conter blocos ainda não alocados no fim do arquivo.

Um bloco novo, alocado no fim do arquivo, entra no pool zerado e dirty, sem leitura física: no disco ele ainda não tem conteúdo. A alocação não conta como requisição, e o `page()` seguinte sobre o bloco é um acerto. Assim a fase de geração de runs da ordenação externa de 100 blocos custa 100 leituras e 100 gravações, as 2·*b_r* transferências do Silberschatz (seção 15.4.2, p. 702). Um bloco reaproveitado da lista de livres é pedido ao pool como qualquer página, porque guarda o ponteiro para o próximo livre: conta como requisição e, se não estiver no pool, como falta e leitura. Só então é zerado. Assim toda leitura física continua vindo de uma falta.

## Opções consideradas

- **O gerente de arquivos aloca lendo o cabeçalho direto do disco**: as 100 alocações custariam 100 leituras físicas que o pool não vê, e as leituras físicas deixariam de bater com as faltas do pool. O custo sairia inflado.
- **O gerente de arquivos guarda o cabeçalho em uma variável**: o cabeçalho ocuparia memória fora do pool e suas leituras nunca seriam contadas, escondendo um custo.
- **O gerente de arquivos recusa a leitura além do fim do arquivo do sistema operacional**: com um bloco por página, pega os mesmos erros, mas o erro só aparece depois que o pool já expulsou uma página para abrir espaço, e uma página de *k* blocos no fim do arquivo daria erro numa leitura legítima.
- **Gravar o bloco novo zerado na alocação, ou lê-lo do disco no primeiro acesso**: cada bloco novo custaria uma transferência a mais, sem dado nenhum, e a geração de runs de 100 blocos custaria 300 transferências em vez de 200.
- **Cabeçalho só com o número de blocos e o primeiro livre**: abrir a base com outro tamanho de bloco não daria erro.
- **Descritor completo, com organização, esquema e número de registros**: duplicaria o catálogo, e os dois poderiam discordar.
