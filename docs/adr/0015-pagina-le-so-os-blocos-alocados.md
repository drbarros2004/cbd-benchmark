# Página de k blocos lê e grava só os blocos alocados

Uma página tem *k* blocos consecutivos do mesmo arquivo: a página *p* contém os blocos *p·k* a *p·k + k − 1*. Uma falta lê de uma vez os blocos da página que já foram alocados, e a expulsão de uma página dirty grava esses mesmos blocos. Numa página no fim do arquivo, os blocos ainda não alocados ficam zerados no frame, sem leitura; se um deles for alocado depois, ele entra nesse frame.

É o modelo do Silberschatz para a intercalação da ordenação externa, que lê *b_b* blocos de cada run por vez: cada passada continua lendo cada bloco uma vez só, e no fim de uma run se obtém menos que *b_b* blocos (seção 15.4.2, p. 702–703). Exemplo com *k* = 2 e um arquivo de 5 blocos: um scan custa 3 faltas e 5 leituras físicas, como na fórmula *b_r* = 5. Com *k* = 1, as leituras físicas são iguais às faltas; com *k* > 1, são iguais aos blocos carregados.

O alinhamento das páginas começa no bloco 0 de cada arquivo, então uma run gravada em arquivo próprio começa no início de uma página, como o livro supõe.

## Opções consideradas

- **Ler e gravar sempre os *k* blocos**: cobraria blocos que não existem, e o scan de 5 blocos custaria 6 leituras.
- **Alocar de *k* em *k* blocos**: o bloco deixaria de ser a unidade de alocação (Silberschatz, seção 13.1, p. 588), e os blocos vazios entrariam na ocupação de disco medida.
