# Seleções do Mini Monitor

As seleções são iteradores `open/next/close` que devolvem uma linha por vez, sem gravar o resultado. O caminho de acesso vem do que a bancada entrega ao operador, como o enunciado pede: o índice secundário, quando é passado; a organização primária, quando a relação está organizada pelos campos da seleção; e o scan nos demais casos.

## Igualdade em campo UNIQUE

`EqualitySelection` (Silberschatz, seção 15.3.1, p. 695–696):

- **Scan:** percorre a relação e para no registro encontrado, porque no máximo um satisfaz a condição. O custo médio é *b_r* / 2 (A1).
- **B+ primária:** desce da raiz até a folha, *h* blocos.
- **Hash primário:** lê o bucket e toda a sua cadeia de overflow, porque a busca precisa olhar os buckets ligados ao bucket da chave (seção 14.5, p. 658–660). O enunciado aponta como defeito o hash que ignora a cadeia de overflow na busca.
- **Índice secundário:** devolve as referências da chave, e cada uma é lida na relação. A referência é o ponteiro físico no heap e no hash, e a chave completa na B+ primária, cuja leitura desce a árvore.

## Faixa por desigualdade

`RangeSelection` aceita limites abertos ou fechados, em campo UNIQUE ou NOT UNIQUE (seção 15.3.2, p. 698, e os custos da figura 15.3, p. 696–697):

- **B+ primária:** desce até o limite inferior e segue as folhas encadeadas até o superior (A5).
- **Índice secundário B+:** percorre as chaves da faixa pelas folhas e lê cada referência na relação (A6).
- **Hash primário e demais casos:** o hash não guarda ordem, então a faixa sobre ele é um scan que testa cada registro (A1).

Um campo `NULL` não satisfaz desigualdade, como no SQLite. A B+ guarda os `NULL` antes dos demais valores, então a faixa sem limite inferior também os descarta.

## Opções consideradas

- **Continuar o scan depois de achar o registro UNIQUE:** custaria *b_r* em vez de *b_r* / 2 em média.
- **Parar no primeiro registro do hash primário UNIQUE:** leria menos que a cadeia em parte das buscas, mas a busca no hash teria dois comportamentos, e a fórmula da bancada conta o bucket com a cadeia inteira.
- **Materializar a faixa inteira no `open()`:** guardaria em memória até metade da tabela na seletividade alta.
