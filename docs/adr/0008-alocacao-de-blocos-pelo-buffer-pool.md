# Cabeçalho e blocos livres lidos pelo buffer pool

O cabeçalho do arquivo (bloco 0) e a lista encadeada de blocos livres são blocos do disco simulado como os demais, e por isso são lidos e gravados pelo buffer pool. Alocar e liberar um bloco são operações do `BufferPool`: ele busca o bloco 0 como uma página e atualiza o cabeçalho. O formato do cabeçalho e dos ponteiros da lista de livres fica no módulo do gerente de arquivos (`minidb/files/`), em funções que leem e escrevem esses campos dentro do bloco; o pool só as chama.

Assim o custo da alocação é contado como o de qualquer página. Em 100 alocações seguidas, o cabeçalho continua no pool entre uma e outra e custa 1 falta e 99 acertos, como num SGBD que mantém o cabeçalho em memória enquanto o arquivo é usado.

O pool também confere cada pedido de página contra o número de blocos alocados e levanta erro antes de qualquer expulsão; um ponteiro de overflow com lixo que aponte para o bloco 9 de um arquivo de 5 blocos aparece na hora. Para não buscar o bloco 0 a cada pedido, o pool guarda esse número por arquivo aberto e o atualiza a cada alocação, que continua lendo e gravando o cabeçalho pelo pool. O gerente de arquivos não faz essa checagem: um bloco além do fim do arquivo do sistema operacional é lido como zeros, porque uma página de *k* blocos pode conter blocos ainda não alocados no fim do arquivo.

## Opções consideradas

- **O gerente de arquivos aloca lendo o cabeçalho direto do disco**: as 100 alocações custariam 100 leituras físicas que o pool não vê, e as leituras físicas deixariam de bater com as faltas do pool. O custo sairia inflado.
- **O gerente de arquivos guarda o cabeçalho em uma variável**: o cabeçalho ocuparia memória fora do pool e suas leituras nunca seriam contadas, escondendo um custo.
- **O gerente de arquivos recusa a leitura além do fim do arquivo do sistema operacional**: com um bloco por página, pega os mesmos erros, mas o erro só aparece depois que o pool já expulsou uma página para abrir espaço, e uma página de *k* blocos no fim do arquivo daria erro numa leitura legítima.
