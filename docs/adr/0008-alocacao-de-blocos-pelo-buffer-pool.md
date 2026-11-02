# Cabeçalho e blocos livres lidos pelo buffer pool

O cabeçalho do arquivo (bloco 0) e a lista encadeada de blocos livres são blocos do disco simulado como os demais, e por isso são lidos e gravados pelo buffer pool. Alocar e liberar um bloco são operações do `BufferPool`: ele busca o bloco 0 como uma página e atualiza o cabeçalho. O formato do cabeçalho e dos ponteiros da lista de livres fica no módulo do gerente de arquivos (`minidb/files/`), em funções que leem e escrevem esses campos dentro do bloco; o pool só as chama.

Assim o custo da alocação é contado como o de qualquer página. Em 100 alocações seguidas, o cabeçalho continua no pool entre uma e outra e custa 1 falta e 99 acertos, como num SGBD que mantém o cabeçalho em memória enquanto o arquivo é usado.

## Opções consideradas

- **O gerente de arquivos aloca lendo o cabeçalho direto do disco**: as 100 alocações custariam 100 leituras físicas que o pool não vê, e as leituras físicas deixariam de bater com as faltas do pool. O custo sairia inflado.
- **O gerente de arquivos guarda o cabeçalho em uma variável**: o cabeçalho ocuparia memória fora do pool e suas leituras nunca seriam contadas, escondendo um custo.
