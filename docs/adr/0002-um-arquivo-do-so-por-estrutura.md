# Um arquivo do SO por estrutura, com alocação contígua

O disco simulado é um arquivo do sistema operacional para cada estrutura (tabela, índice, arquivo temporário de ordenação ou junção). O bloco *n* fica na posição `n × tamanho_do_bloco`, o bloco 0 é o cabeçalho do arquivo e os blocos livres formam uma lista encadeada a partir dele. Entre as técnicas que o enunciado oferece (contígua, encadeada ou por extents), escolhemos a contígua: a técnica de alocação não está entre os fatores que o enunciado manda variar, e a contígua é a mais simples.

O contador de seeks, que o enunciado exige, continua mostrando o que interessa. A B+ tree e o hash alocam blocos novos no fim do arquivo, então as divisões de folha e os blocos de overflow quebram a ordem física e aparecem como seeks; e o nested-loop em blocos, que alterna entre dois arquivos, também.

## Opções consideradas

- **Um único arquivo "disco" com alocação encadeada ou por extents e diretório de arquivos**: permitiria comparar técnicas de alocação, ao custo de um gerente de arquivos bem maior, para medir um fator que o enunciado não pede e que não muda a contagem de blocos.
