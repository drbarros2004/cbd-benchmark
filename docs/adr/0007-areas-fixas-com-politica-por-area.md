# Áreas fixas, escolhidas por tipo de página ou pelo operador, com política por área

O buffer pool é repartido em quatro áreas de tamanho fixo: dados, índice, catálogo e trabalho, e uma página só expulsa outra da mesma área. Cada arquivo tem uma área padrão, a do seu tipo de página, mas quem pede a página pode escolher outra. A ordenação externa e as junções pedem na área de trabalho o que seguram ou criam: os blocos da relação externa que ficam pinados no nested-loop, as *runs* e as partições. O que só leem de passagem, como a relação interna do nested-loop, passa pela área padrão do arquivo. Se a página pedida já está no pool em outra área, o pedido é um acerto lá mesmo.

Assim o tamanho da área de trabalho é o *M* das fórmulas de custo, que o Silberschatz define como a memória disponível para o operador (seções 15.2 e 15.4.1, p. 694 e 701). Com a área fixa, uma tabela de 1000 blocos e *M* = 10 gera sempre ⌈b_r / M⌉ = 100 runs (seção 15.4.2, p. 702), e o nested-loop em blocos segura *M* − 2 blocos da relação externa por vez (seção 15.5.2, p. 707). Uma tabela pequena é a que cabe na área de trabalho.

A relação interna passar pela área de dados faz a medida poder ficar abaixo da fórmula, que ignora as páginas que já estão no buffer (seção 15.2, p. 694). Exemplo com a externa R de 10 blocos, a interna S de 5, *M* = 4 e 3 frames na área de dados: a fórmula dá 10 + ⌈10 / 2⌉ · 5 = 35 leituras; com LRU na área de dados a medida também é 35, e com MRU é 25, porque a MRU guarda parte de S entre as passadas. É essa diferença que a comparação entre políticas mede.

As áreas fixas também são a nossa retenção preferencial de índice e catálogo, que o Silberschatz recomenda por serem acessados com mais frequência que os dados (seção 13.5.2, p. 609): um scan de uma tabela grande passa pela área de dados e não expulsa a raiz da B+ tree nem o catálogo. Não há outra prioridade dentro de uma área.

Como cada área escolhe a página a expulsar só entre as suas, cada uma tem a sua política, e a configuração diz qual. A razão é que cada área tem um padrão de acesso diferente. Exemplo com 2 frames por área, um nested-loop que relê 3 vezes os blocos A, B e C da relação interna e, a cada passada, faz uma busca no índice (R L1, R L2, R L3, com R a raiz):

| Configuração | Faltas em dados | Faltas no índice | Total |
|---|---|---|---|
| Tudo LRU | 9 | 4 | 13 |
| Tudo MRU | 6 | 5 | 11 |
| Dados em MRU, demais áreas em LRU | 6 | 4 | 10 |

A MRU é a melhor para o ciclo da relação interna (Silberschatz, seção 13.5.2, p. 608), e a LRU guarda a raiz, que é usada em toda busca. Medimos essas três configurações: as duas primeiras são a comparação entre políticas, e a terceira mostra cada área com a política adequada ao seu padrão. As métricas do pool (requisições, acertos, faltas e gravações) são contadas por área, e o total é a soma: só assim o resultado mostra em qual área cada configuração ganha ou perde faltas.

## Opções consideradas

- **Áreas compartilhadas**: um pool único em que qualquer página expulsa qualquer outra. A ordenação poderia usar todos os frames sem pin, e o *M* efetivo mudaria conforme o que foi lido antes, sem como comparar a medida com a fórmula. Também não haveria retenção preferencial de índice e catálogo.
- **Áreas autoajustáveis, com limite**: aproveitam frames ociosos de outra área, mas exigem regras de empréstimo e devolução (inclusive de páginas com pin) e fazem *M* variar no meio da operação. A pergunta que elas respondem, se dados ganham com mais memória, é respondida por um experimento que varia o tamanho das áreas fixas.
- **Repartição só por tipo de página**: as páginas das tabelas de uma junção ficariam na área de dados, e o *M* de cada algoritmo deixaria de ser a área de trabalho.
- **Repartição só por operação**: para dados, índice e catálogo, o tipo de página define o padrão de acesso, e a retenção preferencial depende dele.
- **Junção copiando os blocos da relação externa para fora do pool**: guardaria dados em estruturas da linguagem fora da área reservada, um dos erros que o enunciado manda procurar na revisão.
- **Relação interna também na área de trabalho**: a medida bateria sempre com a fórmula, mas a interna passaria por um único frame, e LRU e MRU dariam o mesmo número no caso em que o Silberschatz mostra a MRU como ótima (seção 13.5.2, p. 608).
- **Uma política para o pool inteiro**: daria só as duas primeiras linhas da tabela, e cada configuração perderia em uma das áreas. O código seria quase o mesmo, porque cada área já precisa da sua própria ordem de uso.
- **Prioridade por nível dentro da área de índice**: protegeria a raiz durante uma consulta por faixa que percorre mais folhas do que a área comporta, economizando cerca de uma falta por consulta, ao custo de a B+ tree informar o nível de cada página ao pool.
- **Pin permanente do catálogo e da raiz**: tiraria frames da área para sempre e usaria o pin, que significa "em uso agora", para marcar importância.
