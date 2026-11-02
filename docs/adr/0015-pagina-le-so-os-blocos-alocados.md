# Página de k blocos lê e grava só os blocos alocados

Uma página de dados tem *k* blocos consecutivos do mesmo arquivo. O cabeçalho (bloco 0) é sempre uma página própria, de 1 bloco, e as páginas de dados contam a partir do bloco 1: a página de dados *p* contém os blocos *1 + p·k* a *p·k + k*. Assim o formato do arquivo no disco não depende de *k*, e a mesma base serve para todos os níveis do experimento de blocos por página. Uma falta lê de uma vez os blocos da página que já foram alocados, e a expulsão de uma página dirty grava esses mesmos blocos. Numa página no fim do arquivo, os blocos ainda não alocados ficam zerados no frame, sem leitura; se um deles for alocado depois, ele entra nesse frame.

É o modelo do Silberschatz para a intercalação da ordenação externa, que lê *b_b* blocos de cada run por vez: cada passada continua lendo cada bloco uma vez só, e no fim de uma run se obtém menos que *b_b* blocos (seção 15.4.2, p. 702–703). Exemplo com *k* = 2 e um arquivo com o cabeçalho e 5 blocos de dados: um scan custa 3 faltas e 5 leituras físicas, como na fórmula *b_r* = 5. Toda leitura física vem de uma falta: com *k* = 1, as leituras são iguais às faltas; com *k* > 1, são iguais aos blocos carregados nas faltas.

Como as páginas de dados começam no bloco 1, uma run gravada em arquivo próprio começa no início de uma página, como o livro supõe.

## Opções consideradas

- **Ler e gravar sempre os *k* blocos**: cobraria blocos que não existem, e o scan de 5 blocos custaria 6 leituras.
- **Reservar a primeira página inteira para o cabeçalho**: o formato no disco dependeria de *k*, porque com *k* = 2 os dados começariam no bloco 2, e a base teria de ser gerada de novo para cada nível do experimento; os *k* − 1 blocos reservados entrariam na ocupação de disco.
- **Alocar de *k* em *k* blocos**: o bloco deixaria de ser a unidade de alocação (Silberschatz, seção 13.2, p. 588), e os blocos vazios entrariam na ocupação de disco medida.
