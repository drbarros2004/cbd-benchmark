# Slotted page para todos os registros

Toda página de dados usa o mesmo formato de slotted page, inclusive para registros de tamanho fixo. Dentro do registro, o layout segue o Silberschatz (seção 13.2.2): uma parte inicial de tamanho fixo que traz, na ordem dos atributos, o valor de cada campo fixo ou o par (deslocamento, tamanho) de cada campo variável; em seguida o null bitmap; e por fim os valores dos campos variáveis. Campos multivalorados são um campo variável com uma contagem seguida dos valores. A página segue a estrutura de slotted page do mesmo livro: um cabeçalho com o número de entradas, o fim do espaço livre e o array de (posição, tamanho) de cada registro, com os registros alocados a partir do fim do bloco. Um formato só reduz o código pela metade, e o slot mantém o ponteiro de registro válido quando a página é compactada.

Os registros são **unspanned**: um registro inteiro fica em um único bloco. Os limites dos campos do esquema mantêm mesmo o maior registro abaixo do menor bloco considerado, de 2 KB, e a escolha evita um ponteiro adicional para continuação e duas páginas pinadas para ler uma linha. Um registro que não couber no bloco é rejeitado na inserção.

Deslocamentos e tamanhos de campos variáveis usam inteiros sem sinal de 16 bits, suficientes para blocos de até 8 KB. O null bitmap usa um bit por campo. `CHAR(n)` ocupa `n` bytes na parte fixa e recebe preenchimento com zero; `VARCHAR` guarda o par (deslocamento, tamanho). Uma lista guarda primeiro a quantidade de itens e depois, para cada item, seu tamanho e seus bytes. Quantidades, deslocamentos, tamanhos e slots usam 16 bits. Na página, o cabeçalho guarda a quantidade de slots e o início da região de registros; cada slot guarda posição e tamanho, totalizando 4 bytes.

## Opções consideradas

- **Array compacto para registros fixos e slotted page só para os variáveis**: evita o slot de cerca de 4 bytes por registro, que num registro de 32 bytes reduz o fator de blocagem em torno de 12%. Descartado pelo segundo formato de página, mas o custo do slot é discutido no relatório. O PostgreSQL faz a mesma escolha.
- **Separadores ou prefixo de tamanho em cada campo variável**: acesso sequencial aos campos, sem acesso direto ao campo *k*.
- **Registros spanned**: aproveitam melhor o último espaço livre do bloco quando há registros grandes, mas exigem representar a continuação e manter mais de uma página durante a leitura. Como os registros da base têm tamanho máximo conhecido e cabem em 2 KB, esse custo não traz benefício para a bancada.
