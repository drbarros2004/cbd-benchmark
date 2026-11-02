# Pin com contador, só pelo `with`

Cada frame tem um contador de pins: entrar no `with` de `page()` soma um, sair subtrai um, e a página só pode ser expulsa com o contador em zero, como descrevem o Silberschatz (seção 13.5.1.2, p. 605) e o Elmasri (seção 16.3.1, p. 558). Não há `pin()` e `unpin()` públicos. Se todos os frames de uma área estão pinados quando chega uma falta, o pool levanta erro: com uma operação por vez, esperar travaria para sempre, e o erro aponta um operador que usa mais frames do que a área tem.

O contador é necessário quando a mesma página é aberta duas vezes ao mesmo tempo, como na junção de uma tabela com ela mesma: o laço externo está com R1 aberto e o interno também abre R1. Com um pin de sim ou não, sair do laço interno despinaria R1 enquanto o externo ainda a usa, e a falta seguinte poderia pôr outra página no mesmo frame.

## Opções consideradas

- **Pin de sim ou não**: quebra o caso da tabela juntada com ela mesma.
- **`pin()` e `unpin()` públicos, além do `with`**: o cursor que atravessa várias chamadas já copia o bloco e solta a página, e métodos públicos permitiriam um pin sem unpin.
