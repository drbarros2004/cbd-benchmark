# Seleções do Mini Monitor

A seleção por igualdade (`EqualitySelection`) deste recorte recebe apenas campos UNIQUE (Silberschatz, seção 15.3.1, p. 695–696). Sem um acesso especializado, percorre a organização primária com `scan()` e encerra imediatamente após encontrar o único registro correspondente. Quando a organização primária está no mesmo campo e oferece `find()`, usa essa busca. Com índice secundário, resolve o posting para a linha da organização primária: postings físicos usam `RecordId` com `read()`, e postings lógicos usam a busca da organização primária pelo valor armazenado no índice.

A seleção por faixa (`RangeSelection`) aceita limites abertos ou fechados e campos UNIQUE ou NOT UNIQUE (Silberschatz, seção 15.3.2, p. 697–698). Uma B+ primária no mesmo campo e um índice secundário B+ fornecem o intervalo ordenado diretamente via `iter_range()`. Heap, hash e organizações em outro campo usam `scan()` e aplicam o predicado registro a registro, descartando chaves com `NULL`. Assim o hash continua apropriado para igualdade e cai para varredura quando a operação pede ordem.

Cada operador segue o contrato `open/next/close`. O resultado não é gravado e o contador `select` cobre desde a escolha e posicionamento do acesso até a última linha consumida.

## Opções consideradas

- **Continuar a varredura até o fim do arquivo na igualdade UNIQUE**: simplificaria o gerador, mas cobraria `b_r` blocos em vez de parar no bloco encontrado (`b_r / 2` em média).
- **Materializar a lista completa do intervalo no `open()`**: violaria o limite de memória em seleções de alta seletividade (50% da relação).
