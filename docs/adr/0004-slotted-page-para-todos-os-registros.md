# Slotted page para todos os registros

Toda página de dados usa o mesmo formato de slotted page, inclusive para registros de tamanho fixo. Dentro do registro, o layout segue o Silberschatz (seção 13.2.2): uma parte inicial de tamanho fixo que traz, na ordem dos atributos, o valor de cada campo fixo ou o par (deslocamento, tamanho) de cada campo variável; em seguida o null bitmap; e por fim os valores dos campos variáveis. Campos multivalorados são um campo variável com uma contagem seguida dos valores. A página segue a estrutura de slotted page do mesmo livro: um cabeçalho com o número de entradas, o fim do espaço livre e o array de (posição, tamanho) de cada registro, com os registros alocados a partir do fim do bloco. Um formato só reduz o código pela metade, e o slot mantém o ponteiro de registro válido quando a página é compactada.

## Opções consideradas

- **Array compacto para registros fixos e slotted page só para os variáveis**: evita o slot de cerca de 4 bytes por registro, que num registro de 32 bytes reduz o fator de blocagem em torno de 12%. Descartado pelo segundo formato de página, mas o custo do slot é discutido no relatório. O PostgreSQL faz a mesma escolha.
- **Separadores ou prefixo de tamanho em cada campo variável**: acesso sequencial aos campos, sem acesso direto ao campo *k*.
