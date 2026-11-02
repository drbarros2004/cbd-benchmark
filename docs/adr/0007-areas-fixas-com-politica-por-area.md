# Áreas fixas por tipo de página, com política de substituição por área

O buffer pool é repartido por tipo de página em quatro áreas de tamanho fixo: dados, índice, catálogo e trabalho. Cada arquivo pertence a uma área, e uma página só expulsa outra da mesma área. A área de trabalho é a usada pela ordenação externa e pelas junções, e seu tamanho é o *M* das fórmulas de custo: o Silberschatz define *M* como os blocos de memória disponíveis para a ordenação e conta ⌈b_r / M⌉ *runs* iniciais (seções 15.4.1 e 15.4.2, p. 701–702). Com a área fixa, uma tabela de 1000 blocos e *M* = 10 gera sempre 100 runs, e a contagem medida pode ser comparada com a fórmula.

As áreas fixas também são a nossa retenção preferencial de índice e catálogo, que o Silberschatz recomenda por serem acessados com mais frequência que os dados (seção 13.5.2, p. 609): um scan de uma tabela grande passa pela área de dados e não expulsa a raiz da B+ tree nem o catálogo. Não há outra prioridade dentro de uma área.

Como cada área escolhe a página a expulsar só entre as suas, cada uma tem a sua política, e a configuração diz qual. A razão é que cada área tem um padrão de acesso diferente. Exemplo com 2 frames por área, um nested-loop que relê 3 vezes os blocos A, B e C da relação interna e, a cada passo, faz uma busca no índice (R L1, R L2, R L3, com R a raiz):

| Configuração | Faltas em dados | Faltas no índice | Total |
|---|---|---|---|
| Tudo LRU | 9 | 4 | 13 |
| Tudo MRU | 6 | 5 | 11 |
| Dados em MRU, demais áreas em LRU | 6 | 4 | 10 |

A MRU é a melhor para o ciclo da relação interna (Silberschatz, seção 13.5.2, p. 608), e a LRU guarda a raiz, que é usada em toda busca. Medimos essas três configurações: as duas primeiras são a comparação entre políticas, e a terceira mostra cada área com a política adequada ao seu padrão.

## Opções consideradas

- **Áreas compartilhadas**: um pool único em que qualquer página expulsa qualquer outra. A ordenação poderia usar todos os frames sem pin, e o *M* efetivo mudaria conforme o que foi lido antes, sem como comparar a medida com a fórmula. Também não haveria retenção preferencial de índice e catálogo.
- **Áreas autoajustáveis, com limite**: aproveitam frames ociosos de outra área, mas exigem regras de empréstimo e devolução (inclusive de páginas com pin) e fazem *M* variar no meio da operação. A pergunta que elas respondem, se dados ganham com mais memória, é respondida por um experimento que varia o tamanho das áreas fixas.
- **Repartição por operação**: só a área de trabalho é por operação; para dados, índice e catálogo, o tipo de página define o padrão de acesso.
- **Uma política para o pool inteiro**: daria só as duas primeiras linhas da tabela, e cada configuração perderia em uma das áreas. O código seria quase o mesmo, porque cada área já precisa da sua própria ordem de uso.
- **Prioridade por nível dentro da área de índice**: protegeria a raiz durante uma consulta por faixa que percorre mais folhas do que a área comporta, economizando cerca de uma falta por consulta, ao custo de a B+ tree informar o nível de cada página ao pool.
- **Pin permanente do catálogo e da raiz**: tiraria frames da área para sempre e usaria o pin, que significa "em uso agora", para marcar importância.
