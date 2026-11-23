# Roteiro da apresentação

O que cada apresentador fala em cada slide, na ordem atual do `slides.md`. Uma seção por slide, com o título do slide e a fala. A fala é um apoio: diz o que o slide não escreve e o que o público precisa ouvir para ler o gráfico.

## Indexação e processamento de consultas

Apresentamos o grupo e o tema. O trabalho é uma bancada de teste: ela monta várias configurações de armazenamento de um SGBD, roda as mesmas consultas em cada uma e conta quantos blocos passam entre o disco simulado e o buffer pool.

## A pergunta do trabalho

A pergunta é qual configuração de armazenamento lê menos blocos em cada carga. Para responder, a bancada faz três coisas, da esquerda para a direita: define a configuração (a organização primária de cada tabela, os índices secundários e o buffer pool), realiza as operações (junções mestre-detalhe pelos três algoritmos e seleções por igualdade e por faixa) e contabiliza os blocos transferidos. Ao lado de cada contagem medida, calculamos o custo estimado pela fórmula do livro, que serve para conferir a medida.

## A bancada

São quatro camadas, e cada uma só fala com a de baixo. A bancada monta a configuração e roda as operações; o Mini Monitor tem um algoritmo por operação; o armazenamento implementa heap, árvore B+ e hash; embaixo ficam o buffer pool e o gerente de arquivos, que simula o disco com arquivos comuns em blocos de 4 KB. O ponto central é que nenhuma camada lê ou grava um bloco sem passar pelo buffer pool. É isso que torna as contagens comparáveis: se um algoritmo lesse o arquivo por fora, ele pareceria mais barato do que é. Escrevemos em Python, a linguagem com que o grupo tem mais familiaridade; a linguagem não muda a contagem de blocos.

## Esquema da base

Usamos o esquema de universidade sugerido. As setas em laranja são as três junções medidas, sempre de chave primária com chave estrangeira: Curso com Disciplina, Curso com Aluno e Aluno com Inscrição. As seleções são em Aluno: igualdade em DRE, que é único, e faixa em CR, que repete. Turma aparece mais adiante, num teste do hash join.

## Base gerada

O CR segue uma distribuição normal centrada em 5. Pela simetria, CR < 5 devolve cerca de metade dos alunos, e CR > 9, na cauda, cerca de 1%: são as duas seletividades que medimos. O detalhe que importa mais tarde: as linhas são gravadas em ordem aleatória, então o heap não está ordenado por nenhum campo, e alunos com CR parecido estão em blocos diferentes.

## Configuração-base

O buffer pool tem 42 páginas, cada uma com um bloco de 4 KB, divididas em áreas: dados, índices, catálogo e trabalho. Uma página só expulsa outra da mesma área, e nunca uma página pinada, isto é, em uso por um algoritmo. A área de trabalho, com 16 páginas, é o M das fórmulas do livro: é onde o algoritmo guarda a relação externa do nested-loop, as partições do hash join e as ordenações. Antes de cada medição esvaziamos o pool, menos o catálogo, para que toda medição comece fria.

## Áreas fixas

Consideramos três formas de dividir o pool. Com um pool único, o M de cada operação dependeria do que foi lido antes, e a mesma junção daria contagens diferentes. Com áreas que se ajustam, M mudaria no meio da operação. Com áreas fixas, o operador tem sempre as mesmas 16 páginas, e um scan grande não expulsa a raiz dos índices. Escolhemos áreas fixas porque assim o medido pode ser comparado com a fórmula.

## Tamanho das tabelas

Uma tabela é pequena quando cabe nas 16 páginas de trabalho, e grande quando passa de M² = 256 blocos. Acima de M², ordenar ou particionar exige mais de uma passada. Curso e Disciplina são pequenas; Aluno e Inscrição são grandes. A coluna de registros por bloco é o fator de blocagem: cabem cerca de 22 alunos num bloco de 4 KB, e 141 inscrições, que têm registros menores. Mantivemos M = 16 para que as contas fiquem na escala dos exemplos do livro e possam ser conferidas à mão.

## Carga da árvore B+

Carregamos a árvore B+ registro a registro, em ordem aleatória, como numa tabela que recebe inserções ao longo do tempo. Cada folha cheia se divide em duas, e as folhas ficam com 69% de ocupação, perto dos dois terços que o livro prevê. A carga em massa faria folhas cheias, mas não seria a árvore que um sistema em uso tem. O preço dessa escolha aparece sempre que a árvore inteira é lida: custa 45% mais que ler o heap.

## Tamanho e função do hash

O número de buckets é o número de blocos que os alunos ocupam, com 20% de folga: 907 blocos viram 1.089 buckets, cheios em 83% em média. No gráfico, as duas primeiras barras comparam o overflow do hash por DRE com o CRC32 e com uma função uniforme ideal: quase iguais, então a função não é o problema, como diz o subtítulo. No hash por CR é diferente: todos os alunos com o mesmo CR caem no mesmo bucket, e nenhum aumento do número de buckets separa valores repetidos.

## Índice secundário

O índice secundário em CR é uma árvore B+ com uma entrada por valor de CR. Cada entrada aponta para uma lista com os alunos daquele CR. Como o heap está embaralhado, cada aluno da lista está num bloco diferente, e cada aluno da faixa custa uma leitura. Quando Aluno é organizado por árvore B+ por DRE, o índice guarda o DRE, e não a posição, porque o registro muda de folha nas divisões; então cada leitura desce a árvore desde a raiz.

## Matriz de experimentos

Estas são as oito configurações de junção. O nome à esquerda já diz a configuração, e as colunas mostram o que cada tabela tem. Cada configuração roda com os três algoritmos e nos três tamanhos de junção, o que dá 72 medições. Em cada uma, comparamos o resultado com o da mesma consulta no SQLite.

## Visão geral das junções

Cada célula é uma medição; quanto mais escura, mais blocos, numa escala logarítmica. Os três grupos de colunas são os três tamanhos de junção, e dentro de cada grupo estão os três algoritmos; cada linha é uma configuração da matriz. O custo cresce de dezenas de blocos, à esquerda, para centenas de milhares, à direita. Vale notar que várias linhas se repetem dentro de uma coluna; voltamos a isso depois das junções sem índice.

> **Para perguntas sobre duas células.**
> - **2.791, hash join em "hash na mestre", pequena ⋈ grande.** Em hash, Curso ocupa 20 buckets, um bloco cada, e não cabe mais na área de trabalho; o hash join precisa particionar as duas tabelas, e a fórmula prevê o mesmo (2.841). O nested-loop escapa disso porque só 10 buckets têm cursos.
> - **13.628, hash join em "B+ nas duas", grande ⋈ grande.** O hash join não usa a ordem da árvore B+ e particiona as folhas, que são cerca de 45% maiores que os heaps; por isso custa mais que os 12.584 em heaps.

> **Em aberto.** A explicação do 13.628 diz por que ele custa mais que em heaps, mas não por que fica 19% abaixo do estimado (16.910).

## Junção de tabelas grandes

Começamos pelas tabelas sem índice, variando só o algoritmo. Com Aluno e Inscrição sem índice, em heaps, o nested-loop reserva uma página para ler Inscrição e outra para a saída, guarda 14 blocos de Aluno nas outras e lê Inscrição inteira uma vez para cada grupo, 65 vezes ao todo, e chega a quase 93 mil blocos. O sort-merge e o hash join leem cada tabela poucas vezes, e o hash join fica 7 vezes abaixo do nested-loop. A marca laranja é o custo estimado; no nested-loop, o medido bate exatamente com a fórmula.

## Junção com tabela pequena

Ainda sem índice, agora com uma tabela pequena. Curso tem um bloco e cabe na área de trabalho. O nested-loop põe Curso como externa e lê Aluno uma vez só; o hash join usa Curso como tabela de construção, montada em memória, sem particionar. Os dois leem cada bloco uma vez: 908 blocos. O sort-merge ainda precisa ordenar Aluno e custa sete vezes mais.

## O que cada algoritmo aproveita

A seguir, mantemos o algoritmo e variamos a configuração. Antes, o que cada algoritmo consegue aproveitar dela. O nested-loop em blocos lê as duas tabelas inteiras em qualquer configuração. O sort-merge não precisa ordenar o lado que está numa árvore B+, que já está em ordem, e lê a detalhe pelo índice secundário quando ele existe, em vez de ordená-la; um hash não guarda ordem e precisa ser ordenado. O hash join só aproveita quando as duas tabelas estão em hash com os mesmos buckets, que viram as partições. Por isso, no mapa, as configurações com índice secundário dão, no nested-loop e no hash join, os mesmos números das configurações sem ele.

## Tabelas organizadas pelo campo da junção

Quando as duas tabelas já estão organizadas por DRE, o sort-merge não precisa ordenar, porque as árvores B+ já estão em ordem, e o hash join não precisa particionar, porque os buckets dos dois hashes já são as partições. A junção lê cada tabela uma vez e cai de 12 a 16 mil blocos para cerca de 3.300.

## O preço da árvore B+ e do índice

Duas configurações pioram em vez de ajudar. Com B+ nas duas, o nested-loop não usa a ordem da árvore e lê as folhas, que são 45% maiores que o heap; como ele relê Inscrição a cada passada sobre Aluno, os dois aumentos se multiplicam, 1,45 vezes 1,45, e o custo dobra. Com índice secundário nas duas, o sort-merge evita ordenar Inscrição, mas lê um bloco de dados por inscrição, cerca de 200 mil leituras, 14 vezes o custo em heaps.

## Seleção por igualdade

Para achar um aluno pelo DRE, o scan para quando encontra o aluno e, em média, lê metade do heap. Qualquer estrutura pelo DRE resolve com poucos blocos: a árvore B+ lê um bloco por nível, o hash lê o bucket e às vezes um de overflow, e o índice hash lê o seu bucket e o bloco do aluno. O hash mede 1,3 contra 2 estimados porque a fórmula conta um bloco de overflow em toda busca, mas 7 das 10 chaves estão no bloco principal do bucket.

## Faixa seletiva

Para CR > 9, a árvore B+ por CR desce até a primeira folha da faixa e lê só as 13 folhas que a faixa ocupa. O índice secundário paga um bloco por aluno, cerca de 190, e ainda assim lê menos que o scan. O hash por CR não guarda ordem: precisa ler o arquivo inteiro, que é maior que o heap por causa do overflow.

## Faixa larga

Mesmo gráfico do slide anterior, agora com metade dos alunos. O índice secundário continua pagando um bloco por aluno, cerca de 10 mil leituras, e passa a ler 11 vezes o que o scan lê. O scan e o hash por CR custam o mesmo nas duas faixas, porque leem o arquivo inteiro. A árvore B+ por CR continua a melhor. Com o heap embaralhado, o índice só compensa enquanto a faixa devolve menos linhas que os 907 blocos do heap, cerca de 4,5% de Aluno.

## Medido × estimado

Das 84 medições de junção e de faixa, 58 ficam a até 5% do custo estimado, e quase todas as diferenças grandes ficam abaixo dele: as fórmulas supõem que todo acesso vai ao disco, e a implementação aproveita o que já está no pool ou nos blocos. As 26 de fora se agrupam em poucas causas. No sort-merge pelo índice secundário, o índice foi montado varrendo o heap, então as referências de cada curso estão em ordem física, e leituras seguidas caem no mesmo bloco. Nas configurações com hash, o estimado conta todos os blocos do arquivo, inclusive buckets vazios e a folga de 20%, mas a ordenação grava só blocos cheios, e o nested-loop e o hash join pulam os buckets vazios. Na faixa larga pelo índice em CR, com Aluno em árvore B+ por DRE, a fórmula supõe que cada descida da árvore lê do disco, mas a raiz e os nós internos ficam no pool: medimos 12.896 contra 30.660 estimados. Guardem esse número para o próximo slide. As outras nove diferenças são pequenas.

> **Em aberto.** Não procuramos a causa das 9 diferenças restantes, entre 5% e 19% do estimado.

## Medido × estimado (versão em gráfico, para comparar)

Cada ponto é uma das 84 medições de junção e de faixa: na horizontal, o custo estimado; na vertical, o medido, os dois em escala logarítmica. Na linha tracejada, o medido é igual ao estimado, e 58 pontos, em cinza, ficam a até 5% dela. Os pontos coloridos são as 26 diferenças maiores, quase todas abaixo da linha, porque as fórmulas supõem que todo acesso vai ao disco. As setas mostram um exemplo de cada causa: o sort-merge pelo índice, em que leituras seguidas caem no mesmo bloco; as tabelas em hash, em que o estimado conta buckets vazios e a folga; e a faixa pelo índice com Aluno em árvore B+ por DRE, em que a raiz e os nós internos ficam no pool. Esse último, 12.896 contra 30.660, volta no próximo slide.

## Política de substituição

Toda a matriz roda com LRU; aqui comparamos com a MRU em dois casos. No nested-loop, Inscrição é relida inteira a cada passada, e a MRU guarda 15 blocos dela de uma passada para outra: poupa 1%. Na faixa larga pelo índice, com Aluno em árvore B+ por DRE, cada aluno desce a árvore desde a raiz; a LRU mantém a raiz e os nós internos no pool, e 58% das requisições acertam no pool. A MRU expulsa esses nós logo depois do uso, a taxa de acerto cai para 1%, e a medida sobe para 30.283, perto dos 30.660 estimados no slide anterior: é exatamente o caso em que toda descida vai ao disco. Por isso mantivemos a LRU.

## Ocupação após a manutenção

Removemos 20% dos alunos e inserimos o mesmo número de novos. O heap reaproveita o espaço das remoções e não cresce. A árvore B+ divide folhas nas inserções, mas só funde as que ficam abaixo da metade, e cresce 10%. O hash por DRE cresce 4%, ganhando blocos de overflow.

## Revisão do código da IA

O código foi gerado pela IA e revisado pelo grupo. Cada saída da IA entrou num commit próprio, como veio, e cada correção é outro commit que aponta para o que corrige, dizendo qual era o defeito, como foi encontrado e qual regra violava. Além dos testes de propriedade, montamos casos de estresse, que rodam na versão de antes e na de depois de cada correção.

## Revisão do código da IA (versão com um par de commits, para comparar)

À esquerda, um commit com o código bruto da IA, como veio; à direita, a correção, que aponta para ele no rodapé. A seleção por igualdade em DRE continuava o scan depois de encontrar o único aluno, e a correção acrescenta uma linha. No caso de estresse com o DRE no meio do heap, as leituras caem de 450 para 226. São 21 commits de código bruto e 96 correções, todas ligadas assim ao que corrigem.

## Testes de estresse

Cada caso de estresse força uma condição-limite, como NULL no campo da junção, overflow longo no hash ou área de trabalho mínima, e roda na versão gerada e na corrigida. No gráfico estão os casos em que a leitura caiu mais vezes. A igualdade na árvore B+ caía num scan e passou a descer a árvore: de 659 para 3 leituras. O hash join gravava nas partições as linhas com chave nula, que não casam com nenhuma, e agora as descarta antes. A busca no hash com overflow longo caía num scan e passou a percorrer só a cadeia do bucket. Outros cinco casos falhavam ou davam um resultado diferente do da mesma consulta no SQLite, quatro deles por causa de NULL. Um caso, o hash join com chave frequente, lê um pouco mais na versão corrigida; a tabela completa está no apêndice.

> **Em aberto.** O hash join com chave frequente lê mais na versão corrigida (1.580 → 1.669), e ainda não sabemos por quê.

## Um defeito corrigido

Um exemplo em detalhe, numa junção de Turma, com 5 mil turmas, e Inscrição. O hash join gerado juntava as linhas de cada partição numa lista Python, fora do buffer pool, e gravava a lista quando ela completava um bloco. Como o último bloco da partição já estava pela metade, cada lote caía em dois blocos, e o primeiro já tinha sido expulso pela LRU: era lido e gravado de novo. As duas versões devolviam o mesmo resultado, então o defeito só apareceu ao comparar a contagem com o custo estimado. Ele violava a regra de que as junções usam no máximo as M páginas da área de trabalho, sem listas fora dela. O desenho mostra as duas versões: antes, o lote da lista encontrava o último bloco já expulso; depois, cada partição grava direto no seu último bloco, que fica pinado na área de trabalho até encher. As leituras caem um terço, e as gravações, metade.

## Recomendações para junções

Para junções frequentes entre duas tabelas grandes, a melhor escolha é organizar as duas pelo campo da junção: a junção cai para cerca de 3.300 blocos. Se as tabelas ficam sem índice, o hash join é o melhor algoritmo. Quando uma tabela cabe na área de trabalho, nested-loop ou hash join leem cada bloco uma vez, desde que a pequena não esteja em hash: em hash, Curso ocupa 20 buckets e o hash join volta a particionar. E um índice secundário na chave estrangeira não deve ser usado para ler a detalhe numa junção: ordenar sai mais barato, de 11 mil a 17 mil blocos contra cerca de 220 mil.

## Recomendações para seleções e manutenção

Para igualdade na chave, qualquer estrutura pela chave resolve em poucos blocos. Para faixas, a árvore B+ pelo campo é a melhor em qualquer seletividade; o índice secundário só serve para faixas pequenas. Uma ressalva: Aluno só tem uma organização primária. Se ela for a árvore B+ por DRE, como recomendamos para a junção com Inscrição, a faixa em CR passa pelo índice secundário, que lê 343 blocos na faixa de 1% e 12.896 na de 50%, mais que o scan. Numa tabela com muitas inserções e remoções, o heap reaproveita o espaço e não cresce; a árvore B+ é a que mais cresce, 10% depois de trocar 20% dos alunos. No buffer pool, recomendamos LRU com áreas fixas.

## Perguntas

Abrimos para perguntas. O apêndice tem as tabelas completas.
