# Gerente de buffer pool

Decisões do buffer pool (`minidb/buffer/`), na ordem das nove perguntas que o enunciado faz sobre ele, seguidas das métricas e do estado do pool entre as medições.

## 1. Número de páginas e blocos por página

A configuração-base tem 42 frames de 1 bloco: 16 na área de dados, 8 na de índice, 2 na de catálogo e 16 na de trabalho, então *M* = 16 e *M*² = 256 blocos. As categorias de tamanho das tabelas se medem por *M*: a pequena cabe em 16 blocos, a média tem até cerca de 256 e a grande passa disso. O que importa para as fórmulas e para as categorias é a razão entre o tamanho da tabela e *M*, não o tamanho absoluto, e com *M* pequeno as contagens ficam na escala dos exemplos dos livros, conferíveis à mão. A área de dados menor que uma tabela média faz a relação interna do nested-loop não caber nela, e é nesse caso que LRU e MRU dão contagens diferentes. A área de índice guarda a raiz e os nós internos, que com 4 KB são poucos; a de catálogo, o catálogo inteiro, que ocupa um bloco, com folga para um segundo.

Uma página de dados tem *k* blocos consecutivos do mesmo arquivo. O cabeçalho (bloco 0) não é página: fica com o arquivo aberto, fora dos frames, e as páginas de dados contam a partir do bloco 1: a página de dados *p* contém os blocos *1 + p·k* a *p·k + k*. Assim o formato do arquivo no disco não depende de *k*, e a mesma base serve para todos os níveis do experimento. Uma falta lê de uma vez os blocos da página que já foram alocados, e a expulsão de uma página dirty grava esses mesmos blocos; numa página no fim do arquivo, os blocos ainda não alocados ficam zerados no frame, sem leitura. Com *k* > 1, um bloco novo pode cair numa página que já tem blocos alocados e está fora do pool; montar a página exige ler esses blocos, e a leitura conta como requisição e falta, porque toda leitura física vem de uma falta. Com *k* = 2, alocar o bloco 4 com a página dos blocos 3 e 4 fora do pool custa 1 requisição, 1 falta e 1 leitura, a do bloco 3.

É o modelo do Silberschatz para a intercalação da ordenação externa, que lê *b_b* blocos de cada run por vez: cada passada continua lendo cada bloco uma vez só, e no fim de uma run se obtém menos que *b_b* blocos (seção 15.4.2, p. 702–703). Exemplo com *k* = 2 e um arquivo com o cabeçalho e 5 blocos de dados: um scan custa 3 faltas e 5 leituras físicas, como na fórmula *b_r* = 5. Como as páginas de dados começam no bloco 1, uma run gravada em arquivo próprio começa no início de uma página, como o livro supõe.

O experimento de blocos por página usa *k* = 1, 2 e 4 com a memória constante em blocos: com *k* = 2, a área de trabalho tem 8 frames de 2 blocos, e a intercalação junta ⌊*M* / *b_b*⌋ − 1 runs por passada (seção 15.4.2, p. 702). Assim só o agrupamento varia, como o enunciado sugere ao pedir que cada experimento varie um fator por vez em torno da configuração-base.

**Opções consideradas**

- ***M* = 64, com as áreas proporcionais**: as tabelas grandes passariam de 4096 blocos, cerca de 500 mil registros, sem mudar nenhuma conclusão.
- **Pool do tamanho dos SGBDs reais, com milhares de frames**: exigiria bases de gigabytes, inviáveis em Python no prazo.
- **Memória constante em frames ao variar *k***: com *k* = 2 a memória dobraria, e o efeito do agrupamento se misturaria com o de ter mais memória.
- **Ler e gravar sempre os *k* blocos da página**: cobraria blocos que não existem, e o scan de 5 blocos de dados custaria 6 leituras.
- **Reservar a primeira página inteira para o cabeçalho**: com *k* = 2 os dados começariam no bloco 2, a base teria de ser gerada de novo para cada nível do experimento, e os blocos reservados entrariam na ocupação de disco.
- **Alocar de *k* em *k* blocos**: o bloco deixaria de ser a unidade de alocação (Silberschatz, seção 13.2, p. 588), e os blocos vazios entrariam na ocupação de disco.

## 2. Repartição por tipo de página ou por operação

As duas. Cada arquivo tem uma área padrão, a do seu tipo de página (dados, índice ou catálogo), mas quem pede a página pode escolher outra. A ordenação externa e as junções pedem na área de trabalho o que seguram ou criam: os blocos da relação externa que ficam pinados no nested-loop, as *runs* e as partições. O que só leem de passagem, como a relação interna do nested-loop, passa pela área padrão do arquivo. O cabeçalho de um arquivo não ocupa frame em área nenhuma: as runs e as partições criadas na área de trabalho ocupam ali só os seus blocos de dados. Se a página pedida já está no pool em outra área, o pedido é um acerto lá mesmo. Por isso, numa junção de uma tabela com ela mesma, os blocos da relação externa que a interna já trouxe ficam pinados na área de dados, e a contagem sai da fórmula; as junções da bancada são entre tabelas diferentes.

Assim o tamanho da área de trabalho é o *M* das fórmulas de custo, que o Silberschatz define como a memória disponível para o operador (seções 15.2 e 15.4.1, p. 694 e 701): uma tabela de 1000 blocos com *M* = 10 gera sempre ⌈*b_r* / *M*⌉ = 100 runs (seção 15.4.2, p. 702), o nested-loop em blocos segura *M* − 2 blocos da relação externa por vez (seção 15.5.2, p. 707), e uma tabela pequena é a que cabe na área de trabalho. *M* conta frames; as cópias dos cabeçalhos dos arquivos abertos, de 16 bytes cada, ficam fora dele.

A relação interna passar pela área de dados faz a medida poder ficar abaixo da fórmula, que ignora as páginas que já estão no buffer (seção 15.2, p. 694). Exemplo com a externa R de 10 blocos, a interna S de 5, *M* = 4 e 3 frames na área de dados: a fórmula dá 10 + ⌈10 / 2⌉ · 5 = 35 leituras; com LRU na área de dados a medida também é 35, e com MRU é 25, porque a MRU guarda parte de S entre as passadas. É essa diferença que leva à MRU na área de dados no nested-loop.

**Opções consideradas**

- **Repartição só por tipo de página**: as páginas das tabelas de uma junção ficariam na área de dados, e o *M* de cada algoritmo deixaria de ser a área de trabalho.
- **Repartição só por operação**: para dados, índice e catálogo, o tipo de página define o padrão de acesso, e a retenção preferencial depende dele.
- **Junção copiando os blocos da relação externa para fora do pool**: guardaria dados em estruturas da linguagem fora da área reservada, um dos erros que o enunciado manda procurar na revisão.
- **Relação interna também na área de trabalho**: a medida bateria sempre com a fórmula, mas a interna passaria por um único frame, e LRU e MRU dariam o mesmo número no caso em que o Silberschatz mostra a MRU como ótima (seção 13.5.2, p. 608).

## 3. Áreas fixas, autoajustáveis ou compartilhadas

Fixas: cada área tem seu número de frames, e uma página só expulsa outra da mesma área. É o que mantém *M* constante durante a operação e igual entre as medições, e permite comparar a medida com a fórmula. A pergunta que as áreas autoajustáveis respondem, se os dados ganham com mais memória, é respondida por um experimento que varia o tamanho das áreas fixas.

**Opções consideradas**

- **Áreas compartilhadas**: um pool único em que qualquer página expulsa qualquer outra. A ordenação poderia usar todos os frames sem pin, e o *M* efetivo mudaria conforme o que foi lido antes, sem como comparar a medida com a fórmula. Também não haveria retenção preferencial de índice e catálogo.
- **Áreas autoajustáveis, com limite**: aproveitam frames ociosos de outra área, mas exigem regras de empréstimo e devolução, inclusive de páginas com pin, e fazem *M* variar no meio da operação.

## 4. Políticas de substituição

A política é escolhida para cada operação, a mais adequada ao padrão de acesso dela. Usamos duas: a LRU (*least recently used*, que expulsa a página usada há mais tempo) e a MRU (*most recently used*, que expulsa a página usada por último), porque cada uma ganha em uma carga diferente da bancada. A junção por nested-loop relê a relação interna inteira, sempre na mesma ordem: a página usada há mais tempo é justamente a próxima a ser pedida, e a MRU é a política ótima para esse caso (Silberschatz, seção 13.5.2, p. 608). Com 3 blocos na relação interna, 2 frames e 3 passadas (A B C A B C A B C), a LRU tem 9 faltas e a MRU, 6. A busca por índice faz o oposto: toda busca começa pela raiz da B+ tree, que a LRU mantém no pool e a MRU tende a expulsar logo depois de cada uso.

Daí a escolha:

| Área | Nested-loop em blocos | Demais primitivas |
|---|---|---|
| Dados | MRU | LRU |
| Índice, catálogo e trabalho | LRU | LRU |

Nas demais primitivas, a política da área de dados quase não muda as contagens: scans leem cada bloco uma vez, e a ordenação e o hash join leem as entradas uma vez. A exceção é a seleção via índice secundário, em que ponteiros de registro diferentes levam ao mesmo bloco de dados: num heap de 1000 blocos, uma faixa de 50% com 10.000 registros pede cada bloco cerca de 10 vezes, e quantos desses pedidos acertam depende da política e da ordem dos ponteiros no índice. O índice secundário entrega as referências em ordem de chave e, dentro de uma chave repetida, na ordem de inserção. Como a carga embaralha o heap, os pedidos de um mesmo bloco de dados ficam espalhados pela faixa, e quantos acertam depende de quanto tempo o bloco fica no pool entre um pedido e o seguinte. A área de dados fica com a LRU, como nas demais primitivas.

Cada área tem a sua política porque cada área tem um padrão de acesso diferente. Exemplo com 2 frames por área, o nested-loop acima e, a cada passada, uma busca no índice (R L1, R L2, R L3, com R a raiz):

| Configuração | Faltas em dados | Faltas no índice | Total |
|---|---|---|---|
| Tudo LRU | 9 | 4 | 13 |
| Tudo MRU | 6 | 5 | 11 |
| Dados em MRU, demais áreas em LRU | 6 | 4 | 10 |

Só a terceira linha acerta as duas áreas, e é ela a escolha para o nested-loop. Na bancada, o nested-loop não usa índice, então ela empata com "tudo MRU"; a tabela é a justificativa da política por área, não um experimento. A coluna do índice supõe que a busca solta cada nó antes de pedir o seguinte, com um nó pinado por vez na descida; se a raiz ficasse pinada até a folha ser lida, ela viraria a usada por último ao ser solta, e a MRU também teria 4 faltas no índice.

A matriz é medida só com a política escolhida. Para justificar a escolha contra a preterida, um experimento pequeno mede o nested-loop com LRU e com MRU na área de dados, nas três combinações de tamanho.

Uma página conta como usada no unpin, quando é solta: uma página pinada durante várias outras requisições estava em uso até ser solta. Um bloco novo entra no pool sem pin e conta como usado na alocação. É como o Silberschatz descreve a MRU (seção 13.5.2, p. 609), e como a página que fica muito tempo pinada vai para a área de trabalho, na área de dados a escolha quase não muda as contagens. A política recebe só dois avisos: o uso de um frame e o pedido de escolher, entre os frames sem pin da área, qual expulsar. Quem sabe o que está pinado é só o pool.

**Opções consideradas**

- **Comparar as políticas na matriz inteira**, com as três configurações da tabela: triplicaria as medições para mostrar diferenças que só aparecem no nested-loop.
- **LRU em tudo**: mais simples, mas perderia o único caso em que a escolha muda a contagem, o que o Silberschatz destaca.
- **Clock no lugar da LRU**: o Clock é uma aproximação da LRU (Elmasri, seção 16.3.2, p. 559), então as contagens das duas sairiam próximas.
- **FIFO**: expulsa a página carregada há mais tempo, mesmo que muito usada, como a raiz de um índice; no nested-loop se comporta como a LRU.
- **Uma política para o pool inteiro**: obrigaria a escolher entre as duas primeiras linhas da tabela. O código seria quase o mesmo, porque cada área já precisa da sua própria ordem de uso.
- **Uso marcado no pin**: uma página usada durante muito tempo contaria como usada no primeiro instante.
- **A política acompanhando os pins**: a informação de pin ficaria em dois lugares, e um esquecimento faria a política expulsar uma página pinada.

## 5. Toss-immediate

Não há toss-immediate. Essa estratégia libera o frame de uma página assim que o operador termina de usá-la, como o bloco da relação externa no nested-loop depois do seu último registro (Silberschatz, seção 13.5.2, p. 608), para que blocos que não voltam não ocupem o lugar de páginas que seriam reusadas. Na bancada, a repartição já faz esse papel: o operador pede na área de trabalho o que segura, e só o que lê de passagem passa pela área padrão do arquivo.

Exemplo com um nested-loop em blocos, a relação externa R de 100 blocos, a interna S de 2 e 3 frames na área de dados. Os blocos de R ficam na área de trabalho e são substituídos grupo a grupo; a área de dados só vê S1 e S2, que cabem nela. São 102 faltas com LRU ou MRU, com ou sem toss. Se R passasse pela área de dados, pinado enquanto S é lida, cada bloco de R viraria o usado por último ao ser solto: a MRU o expulsaria logo, mas a LRU expulsaria S1 a cada passada, e a contagem subiria para 300. Esse é o caso que o toss resolve, e ele não ocorre aqui. Nas outras primitivas o caso também não aparece, com uma exceção: scans leem cada bloco uma vez, a ordenação grava uma run por vez, e na seleção via índice secundário os blocos de dados voltam a ser pedidos, então liberá-los na hora só aumentaria as faltas. A exceção é o particionamento do hash join, que grava em *M* − 1 partições ao mesmo tempo. Sem pin nos fins de partição, a LRU da área de trabalho às vezes expulsa um fim ainda incompleto, que volta a ser lido e gravado: com *M* = 16 e 549 blocos de partição, eram 109 leituras e 109 gravações a mais. Por isso o fim de cada partição fica pinado enquanto recebe registros, como o buffer de saída do livro, que é gravado uma vez quando enche (Silberschatz, seção 15.5.5, p. 714 e 716; Elmasri, seção 18.4.4, p. 674). O bloco cheio é solto antes de alocar o seguinte, então é ele o expulso, e o toss-immediate continua desnecessário.

**Opções consideradas**

- **Toss-immediate como aviso do operador, com chave na configuração**: um parâmetro a mais em `page()` e um experimento cujo resultado seria igual com e sem o aviso. Voltaria a fazer sentido numa primitiva que lesse a relação externa de passagem, como um nested-loop indexado, que a bancada não tem.

## 6. Fixação de blocos

O pin acontece ao entrar no `with` de `page()` e o unpin ao sair, e cada frame tem um contador de pins: a página só pode ser expulsa com o contador em zero, como descrevem o Silberschatz (seção 13.5.1.2, p. 605) e o Elmasri (seção 16.3.1, p. 558). O contador é necessário quando a mesma página é aberta duas vezes ao mesmo tempo, como na junção de uma tabela com ela mesma: com um pin de sim ou não, sair do laço interno despinaria a página enquanto o externo ainda a usa. Não há `pin()` e `unpin()` públicos.

`page()` entrega o bloco como um `memoryview` dos bytes do frame, sem cópia, e o solta no unpin. Usar o `memoryview` depois do `with` levanta erro, em vez de alterar um frame que talvez já guarde outra página, sem ligar o dirty. A proteção vale só para o próprio `memoryview`: uma fatia dele, como `view[0:4]`, guardada numa variável continua apontando para o frame depois do `with`. Por isso nenhuma fatia do bloco sai do `with`. O cursor das operações de arquivo não precisa delas, porque copia os registros do bloco antes de soltar a página. A janela tem só os bytes do bloco: numa página de 2 blocos, gravar além do bloco pedido dá erro, em vez de corromper o bloco vizinho. Quem altera a página abre com `write=True`, o que a marca como dirty ao sair do `with`: uma gravação forçada no meio do `with` grava o que já foi alterado, e o que vier depois volta a deixar a página dirty. Sem `write=True`, o bloco é só leitura, e gravar nele levanta erro.

Se todos os frames de uma área estão pinados quando chega uma falta, o pool levanta erro: com uma operação por vez, esperar travaria para sempre, e o erro aponta um operador que usa mais frames do que a área tem.

**Opções consideradas**

- **Pin de sim ou não**: quebra o caso da tabela juntada com ela mesma.
- **`pin()` e `unpin()` públicos, além do `with`**: o cursor que atravessa várias chamadas já copia o bloco e solta a página, e métodos públicos permitiriam um pin sem unpin.
- **Entregar um `bytearray`**: a fatia de um bloco numa página de vários blocos seria uma cópia, e a alteração se perderia; também não protegeria o uso depois do unpin.
- **Entregar um objeto próprio que conta as fatias abertas**: pegaria a fatia guardada depois do `with`, mas cada camada teria de convertê-lo antes de usar `struct`, por um caso que a revisão encontra.

## 7. Gravação forçada

Ao fim de cada medição, a bancada chama `force_write()`, e o pool grava todas as páginas dirty sem expulsá-las; fechar um arquivo também grava as suas antes de tirá-las do pool. Essas gravações entram na métrica de gravações forçadas, separada das gravações na expulsão. A gravação forçada existe nos SGBDs para manter o disco consistente junto com o log de transações (Silberschatz, seção 13.5.1.5, p. 607); a bancada não tem transações, e o motivo aqui é fechar a conta de cada medição.

Exemplo: uma inserção de 10 registros altera 2 blocos de um heap, e nada é expulso. Sem a gravação forçada, a medição registraria 0 gravações, e os 2 blocos seriam gravados quando expulsos durante a medição seguinte, somando-se ao custo de outra operação. Com ela, a inserção registra 2 gravações forçadas.

**Opções consideradas**

- **Também gravar na hora cada alteração do catálogo**: imitaria o propósito de consistência do livro, mas o catálogo só muda ao criar tabelas e índices, que a bancada não mede.
- **Sem gravação forçada**: as gravações vazariam de uma medição para a seguinte, e a métrica de gravações forçadas seria sempre zero.

## 8. Retenção preferencial de índice e catálogo

As áreas fixas são a retenção preferencial: o Silberschatz recomenda não expulsar páginas de índice e do dicionário de dados, acessados com mais frequência que os dados (seção 13.5.2, p. 609), e um scan de uma tabela grande passa pela área de dados sem expulsar a raiz da B+ tree nem o catálogo. A área de catálogo também é mantida entre as medições. Não há outra prioridade dentro de uma área.

**Opções consideradas**

- **Prioridade por nível dentro da área de índice**: protegeria a raiz durante uma consulta por faixa que percorre mais folhas do que a área comporta, economizando cerca de uma falta por consulta, ao custo de a B+ tree informar o nível de cada página ao pool.
- **Pin permanente do catálogo e da raiz**: tiraria frames da área para sempre e usaria o pin, que significa "em uso agora", para marcar importância.

## 9. Leitura antecipada

Não há leitura antecipada (*prefetching*): cada falta lê só a página pedida. Numa bancada que conta blocos, o ganho principal da leitura antecipada, que é sobrepor a leitura do disco ao processamento, não aparece. O efeito que aparece nas contagens é a queda de seeks quando a leitura alterna entre arquivos, e o experimento de blocos por página já o mede. Exemplo: a intercalação de duas runs A e B de 4 blocos cada lê a1 b1 a2 b2 e assim por diante.

| | Leituras físicas | Seeks | Faltas | Acertos |
|---|---|---|---|---|
| Sem leitura antecipada | 8 | 8 | 8 | 0 |
| Leitura antecipada de 1 bloco | 8 | 4 | 4 | 4 |
| Página com 2 blocos | 8 | 4 | 4 | 4 |

O número de blocos lidos não muda; os seeks caem pela metade nos dois últimos casos, e a taxa de acerto sobe igualmente, a mesma ideia de ler vários blocos de cada run por vez que o Silberschatz usa na intercalação (seção 15.4.2, p. 702). Sem leitura antecipada, toda leitura física vem de uma falta do pool, o que confere que nenhuma leitura escapa dele.

**Opções consideradas**

- **Leitura antecipada sequencial, com chave na configuração**: exigiria um aviso de scan na interface, um contador de blocos antecipados não usados e a regra mais fraca leituras = faltas + antecipados, para medir o mesmo que o experimento de blocos por página.

## Métricas e começo de cada medição

As métricas do pool (requisições, acertos, faltas, taxa de acerto, gravações na expulsão e gravações forçadas) são contadas por área, e o total é a soma: só assim o resultado mostra em qual área cada configuração ganha ou perde faltas. No experimento de política do nested-loop, por exemplo, a diferença entre LRU e MRU está toda na área de dados.

Depois da gravação forçada do fim de cada medição, a bancada esvazia as áreas de dados, índice e trabalho, e a de catálogo continua com suas páginas. O pool só esvazia uma área sem pins pendentes, e um pin esquecido levanta erro nesse ponto. As fórmulas de custo supõem que os dados são lidos do disco no início (Silberschatz, seção 15.2, p. 694): uma seleção por igualdade numa B+ tree de altura 3 custa *h* + 1 = 4 leituras (seção 15.3.1, p. 696), e é isso que a medição dá com as áreas vazias e o catálogo mantido. Com o catálogo também vazio, daria 5, com uma leitura de catálogo que a fórmula não conta; se as páginas de outra busca no mesmo índice continuassem no pool, daria de 0 a 3 conforme a chave buscada antes. A mesma página do livro observa que muitos SGBDs supõem os nós internos da B+ tree já no buffer; a fórmula sem buffer é uma escolha nossa, que deixa a medida comparável com a conta. Um experimento que mantém as páginas entre as medições continua possível: basta a bancada não esvaziar as áreas entre as medições.

**Opções consideradas**

- **Métricas só globais**: não mostrariam em que área a escolha da política muda as faltas.
- **Manter as páginas entre as medições**: a contagem de uma medição dependeria das medições anteriores, e trocar a ordem dos experimentos mudaria os resultados.
- **Esvaziar também a área de catálogo**: toda medição pagaria a leitura do catálogo, um custo fixo fora das fórmulas que teria de ser descontado.
