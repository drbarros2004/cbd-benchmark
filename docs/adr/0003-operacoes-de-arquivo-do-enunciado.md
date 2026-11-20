# Operações de arquivo do enunciado, como métodos explícitos

Cada organização primária e cada índice secundário é uma classe com as operações que o enunciado lista, com os mesmos nomes em snake_case. Registro a registro: `open`, `reset`, `find`, `find_next`, `read`, `insert`, `delete`, `close` e `scan`. De conjunto a conjunto: `find_all` e `find_ordered`. O `reorganize`, que o enunciado pede quando pertinente, não existe: o heap compacta a página a cada remoção, a B+ tree se reequilibra a cada inserção e remoção, e reorganizar o hash estático seria escolher outro número de buckets, o que a bancada faz ao montar cada configuração. A classe guarda a posição corrente entre as chamadas, como um cursor. Com os nomes do enunciado, quem revisa compara o código com a proposta sem tradução.

Para cumprir a regra de que todo pin é desfeito por um `with`, o cursor não mantém a página pinada entre as chamadas: ele abre o bloco corrente com `with`, copia os registros e solta a página, e as chamadas seguintes entregam essas cópias até o bloco acabar. Assim cada bloco gera uma requisição ao buffer pool, e não uma por registro.

## Opções consideradas

- **Geradores** (`for rec in heap.scan()`): mais idiomáticos e mais curtos, com o unpin no `finally`. Descartados porque trocam a interface pedida no enunciado por outra.

## Consequências

- A cópia do bloco corrente ocupa memória fora do pool. Numa junção, cada cursor aberto conta como um frame da área de trabalho.
