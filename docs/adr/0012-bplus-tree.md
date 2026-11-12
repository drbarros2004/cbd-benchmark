# B+ tree como organização primária

A B+ tree usa um arquivo próprio na área `DATA`. O bloco 1 guarda o número da raiz e as capacidades calculadas para o tamanho do bloco e o pior caso do esquema. Os demais blocos são nós. Cada nó usa slotted page, com o slot 0 reservado ao tipo do nó e ao ponteiro estrutural: próximo bloco nas folhas ou primeiro filho nos nós internos.

As folhas guardam os registros completos em ordem do campo de organização e são encadeadas. Os nós internos guardam pares de chave separadora e filho à direita, além do primeiro filho no cabeçalho do nó. A capacidade é calculada pelo maior registro ou chave que o esquema permite, garantindo que atingir a ordem escolhida não estoure o bloco mesmo com valores máximos.

Inserções são registro a registro. Uma folha cheia é dividida aproximadamente ao meio, o primeiro valor da nova folha vira separador do pai e divisões internas propagam até uma nova raiz quando necessário. Chaves repetidas podem atravessar folhas, então a busca por igualdade começa pelo caminho à esquerda do separador igual e segue a cadeia de folhas até ultrapassar a chave.

## Opções consideradas

- Ordem fixa em número de entradas seria mais simples, mas uma ordem segura muda com o tamanho máximo do registro e da chave. Derivar a capacidade do bloco mantém a estrutura válida para os esquemas da bancada.
- Bulk loading produziria folhas mais cheias na carga inicial, porém esconderia o comportamento de divisão que o trabalho pede revisar. A carga registro a registro exercita propagação até a raiz.
- Guardar os registros em um heap separado e usar a árvore apenas como índice manteria ponteiros físicos estáveis, mas deixaria de representar a B+ tree como organização primária do arquivo de dados.
