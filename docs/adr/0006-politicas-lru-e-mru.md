# Políticas de substituição comparadas: LRU e MRU

Das quatro políticas que o enunciado oferece (LRU, MRU, FIFO e Clock), comparamos a LRU (*least recently used*, que expulsa a página usada há mais tempo) e a MRU (*most recently used*, que expulsa a página usada por último). Escolhemos o par porque cada uma ganha em uma carga diferente da bancada, e assim a comparação mostra diferença nas contagens.

A junção por nested-loop relê a relação interna inteira, sempre na mesma ordem, para cada bloco da externa. Nesse padrão a página usada há mais tempo é justamente a próxima a ser pedida, e a LRU a expulsa antes de reusá-la; a MRU é a política ótima para esse caso (Silberschatz, seção 13.5.2, p. 608). Exemplo com 3 blocos na relação interna, 2 frames e 3 passadas, ou 9 requisições (A B C A B C A B C): a LRU tem 9 faltas, porque cada bloco é expulso logo antes de voltar; a MRU tem 6, porque mantém um dos blocos antigos e acerta A, C e B uma vez cada.

A busca por índice faz o oposto: toda busca começa pela raiz da B+ tree, que é usada o tempo todo. A LRU a mantém no pool, enquanto a MRU tende a expulsá-la logo depois de cada uso.

## Opções consideradas

- **LRU e Clock**: o Clock é uma aproximação da LRU (Elmasri, seção 16.3.2, p. 559), então as contagens das duas sairiam próximas e a comparação mostraria pouco.
- **FIFO**: expulsa a página carregada há mais tempo, mesmo que ela seja muito usada, como a raiz de um índice; no nested-loop se comporta como a LRU. Não acrescenta um padrão novo à comparação.
