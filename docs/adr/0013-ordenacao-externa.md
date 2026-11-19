# Ordenação externa na área de trabalho

A ordenação externa (`ExternalSort`) segue o sort-merge externo do Silberschatz (seção 15.4, p. 701–703), com *M* igual aos frames da área `WORK`. A geração de runs lê a entrada pela área de trabalho em grupos de *M* páginas, ordena cada grupo em memória e o grava como uma run, um `HeapFile` temporário da área `WORK`. A intercalação junta até *M* − 1 runs por vez: o livro reserva um bloco para cada run de entrada e um para a saída. As passadas se repetem até restar uma run.

A chave de ordenação põe `NULL` antes dos demais valores, como a B+ tree e o `ORDER BY` do SQLite, e assim não compara `None` com valores.

Cada run é gravada com o `appender` do heap, que acrescenta registros sempre no fim e mantém o último bloco pinado até ele encher. A ordem física da run é a ordem da gravação, e cada bloco é gravado uma vez. O `insert` do heap não serve aqui: ele preenche o primeiro bloco com espaço, e um registro menor iria parar num bloco anterior, fora de ordem.

Ao fim da geração e de cada passada, as páginas dirty são gravadas e a área de trabalho é esvaziada. Assim a passada seguinte lê as runs do disco, como a fórmula supõe.

A run final também é gravada, e o `next()` a lê de volta. A fórmula principal do livro omite essa gravação, mas o exemplo do sort-merge join na p. 711 a inclui: ordenar *takes* custa 400 transferências a mais para gravar o resultado, e a junção relê os 500 blocos das duas relações ordenadas. É a variante `external_sort(materialize_output=True)` das fórmulas da bancada.

## Diferenças entre medido e fórmula

- **Cabeçalhos das runs.** Cada run é um arquivo, e o cabeçalho dele é gravado uma vez. A medida tem uma gravação a mais por run. Exemplo com *M* = 16 e uma tabela de 494 blocos: 31 runs iniciais, 3 na primeira passada e 1 na segunda, ou seja, 35 gravações além das da fórmula.
- **Registros de tamanho variável.** As runs são gravadas em sequência, e o fim de um bloco onde o próximo registro não cabe fica vazio. O heap de entrada, montado pelo `insert`, reaproveita esses espaços. Por isso uma run pode ter alguns blocos a mais que a parte da entrada que ela ordena. Com uma tabela de 144 blocos e *M* = 6, a run final teve 145 blocos e a ordenação leu 453 blocos em vez de 432. Com registros de tamanho fixo, a medida bate com a fórmula.

## Opções consideradas

- **Não gravar a run final e entregar a última intercalação direto no `next()`:** economiza *b_r* gravações e *b_r* leituras, mas afasta o sort-merge join do exemplo do livro usado como referência.
- **Manter as páginas na área de trabalho entre as passadas:** economizaria as leituras das últimas páginas gravadas, e a medida ficaria abaixo da fórmula por um valor que depende da política de substituição.
