# Um arquivo do SO por estrutura, com alocação contígua

O disco simulado é um arquivo do sistema operacional para cada estrutura (tabela, índice, arquivo temporário de ordenação ou junção). O bloco *n* fica na posição `n × tamanho_do_bloco`, o bloco 0 é o cabeçalho do arquivo e os blocos livres formam uma lista encadeada a partir dele. As alocações encadeada, por extents e indexada ficaram fora do escopo: elas mudam onde os blocos ficam, e portanto o número de seeks, mas não o número de blocos transferidos entre disco e buffer pool, que é a métrica central da bancada.

## Opções consideradas

- **Um único arquivo "disco" com alocação própria e diretório de arquivos**: permitiria comparar técnicas de alocação, ao custo de um gerente de arquivos bem maior, para medir um efeito que não aparece na contagem de blocos.
