# Seleções do Mini Monitor

A seleção por igualdade deste recorte recebe apenas campos UNIQUE. Sem um acesso especializado, percorre a organização primária com `scan`. Quando a organização primária está no mesmo campo e oferece `find`, usa essa busca. Com índice secundário, resolve o posting para a linha da organização primária. Postings físicos usam `RecordId`; postings lógicos usam a busca da organização primária pelo valor armazenado no índice.

A seleção por faixa aceita limites abertos ou fechados e campos UNIQUE ou NOT UNIQUE. Uma B+ primária no mesmo campo e um índice secundário B+ fornecem o intervalo ordenado diretamente. Heap, hash e organizações em outro campo usam scan e aplicam o predicado registro a registro. Assim o hash continua apropriado para igualdade e cai para varredura quando a operação pede ordem.

As travessias de faixa da B+ expõem iteradores bloco a bloco. `find_range` continua existindo e materializa a lista por compatibilidade com os chamadores anteriores, enquanto o Mini Monitor usa `iter_range` para não guardar o resultado completo. O índice secundário também percorre cada lista de postings em streaming.

Cada operador segue `open/next/close`. O resultado não é gravado e o contador `select` cobre desde a escolha e posicionamento do acesso até a última linha consumida.
