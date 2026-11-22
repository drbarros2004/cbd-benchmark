---
theme: academic
title: Bancada de teste de processamento de consultas
info: |
  Construção de Bancos de Dados — UFRJ. Avaliação 2: indexação e processamento de consultas.
mdc: true
colorSchema: light
layout: cover
coverDate: ''
fonts:
  sans: 'Lato'
  serif: 'EB Garamond'
  mono: 'Fira Code'
  weights: '300,400,700'
  provider: 'none'
---

<style>
.slidev-layout.cover h1 { font-size: 2.65rem; line-height: 1.12; }
.slidev-layout.cover h1 + p { margin-top: 0.5rem !important; }
</style>

# Indexação e processamento de consultas

Uma bancada que conta os blocos transferidos em cada configuração de armazenamento

<div class="pt-6 text-sm leading-snug">
Daniel Rebouças de Sousa Barros - DRE 123273542<br />
Hugo Leandro Antunes - DRE 123143543<br />
Jeson Wen Chen - DRE 123051893<br />
João Batista Brasil Junior - DRE 121091172<br />
Pedro Cintra Silveira - DRE 123419342
</div>

<div class="pt-3 text-xs opacity-60 leading-snug">
Universidade Federal do Rio de Janeiro - Construção de Bancos de Dados<br />
Prof. Milton Ramirez - Novembro de 2026
</div>

---

# A pergunta do trabalho

<div class="lead">Qual configuração de armazenamento lê menos blocos em cada carga?</div>

<div class="flow">
<div><b>Configuração</b><span>organização primária em heap, árvore B+ ou hash, por campo UNIQUE ou NOT UNIQUE; índices secundários; buffer pool</span></div>
<i>→</i>
<div><b>Operação</b><span>junção natural mestre-detalhe, por nested-loop, sort-merge ou hash join; seleção por igualdade e por faixa</span></div>
<i>→</i>
<div><b>Blocos transferidos</b><span>entre o disco simulado e o buffer pool, ao lado do custo estimado pelas fórmulas do livro</span></div>
</div>

---

# A bancada

<div class="lead">Toda leitura de bloco passa pelo buffer pool.</div>

<div class="layers">
<div class="layer"><b>Bancada</b> <span>monta cada configuração, roda as operações e grava os CSVs</span></div>
<div class="layer"><b>Mini Monitor</b> <span>nested-loop, sort-merge, hash join e seleções</span></div>
<div class="layer"><b>Armazenamento</b> <span>heap, árvore B+, hash estático, índices secundários e catálogo</span></div>
<div class="layer pool"><b>Buffer pool</b> <span>requisições, acertos e faltas</span></div>
<div class="layer pool"><b>Gerente de arquivos</b> <span>leituras e gravações de blocos de 4 KB</span></div>
<div class="layer disk"><b>Disco simulado</b> <span>um arquivo por tabela, índice, ordenação ou partição</span></div>
<div class="side above">pedem páginas ao buffer pool</div>
<div class="side counted">contam requisições e transferências</div>
</div>


---

# Implementação

<div class="lead">Python, disco simulado em arquivos e uma execução por medição.</div>

| Decisão | Por quê |
|---|---|
| Python 3.12 | a medida é o número de blocos, que não depende da velocidade da linguagem, e todo o grupo lê e revisa Python |
| Disco simulado: um arquivo do sistema operacional por tabela, índice ou partição, em blocos de 4 KB | o bloco *n* fica na posição *n* × 4 KB, e cada leitura ou gravação de bloco passa por um único gerente de arquivos |
| Operações como iteradores open/next/close | o resultado sai uma linha por vez, sem ficar guardado em memória fora do buffer pool |
| Uma execução por medição | com a base gerada por seed fixa, a contagem de blocos é a mesma em toda repetição |

---
class: top
---

# Esquema da base

<div class="lead">Uma universidade com sete tabelas; as junções medidas seguem chaves estrangeiras.</div>

<div class="two-cols schema">
<div>

<Esquema />

</div>
<div>

- Em laranja, as três junções medidas.
- Seleções em Aluno: igualdade em DRE e faixa em CR.
- Campos de alta cardinalidade, como DRE e CPF, e de baixa, como sexo e curso.
- Listas, como e-mails e telefones, ficam dentro do registro.

</div>
</div>

---
class: top
---

# Base gerada

<div class="lead">O CR é gerado para que as faixas devolvam cerca de 1% e 50% dos alunos.</div>

<div class="two-cols side-chart">
<div>

<Histograma />

</div>
<div class="legend">

O CR é gerado em torno de uma distribuição normal com média 5 e desvio padrão 1,7. Pela simetria, CR < 5 devolve cerca de metade dos alunos; o 9 fica 2,35 desvios padrão acima da média, e CR > 9 devolve cerca de 1%.

As linhas de cada tabela são embaralhadas, e o heap não fica em ordem de nenhum campo.

</div>
</div>

---

# Configuração-base

<div class="lead">42 páginas em áreas fixas; 16 delas são a área de trabalho do operador.</div>

<div class="two-cols config">
<div>

**Dados**, 16 páginas
<div class="frames"><i v-for="i in 16" :key="i" /></div>

**Índices**, 8 páginas
<div class="frames"><i v-for="i in 8" :key="i" /></div>

**Catálogo**, 2 páginas
<div class="frames"><i v-for="i in 2" :key="i" /></div>

**Trabalho**, 16 páginas: o $M$ das fórmulas
<div class="frames work"><i v-for="i in 16" :key="i" /></div>

</div>
<div>

- Bloco de 4 KB; cada página do pool guarda um bloco.
- Uma página só expulsa outra da mesma área.
- A área de trabalho guarda o que o operador segura ou cria: a relação externa do nested-loop, as partições do hash join e as ordenações.
- LRU em todas as áreas.
- Antes de cada medição, o pool é esvaziado, menos o catálogo.

</div>
</div>

---

# Áreas fixas

<div class="lead">Com áreas fixas, M é o mesmo em toda medição, e o medido se compara com a fórmula.</div>

| Opção | O que acontece |
|---|---|
| **Áreas fixas**, a escolhida | o operador tem sempre 16 páginas de trabalho; um scan de tabela grande não expulsa a raiz dos índices nem o catálogo |
| Um pool único, compartilhado | o $M$ de cada operação dependeria do que foi lido antes, e a mesma junção daria contagens diferentes |
| Áreas que se ajustam | páginas emprestadas entre áreas, inclusive as pinadas, e $M$ mudando no meio da operação |

<div class="legend">

$M$: páginas da área de trabalho, a memória que as fórmulas de ordenação e junção dão ao operador.

</div>

<Footnotes separator>
<Footnote :number="1">Silberschatz, 7ª ed., seções 15.2 e 15.4.1, p. 694 e 701.</Footnote>
</Footnotes>

---

# Tamanho das tabelas

<div class="lead">Pequena cabe nas M = 16 páginas de trabalho; grande passa de M² = 256 blocos.</div>

| Tabela | Registros | Blocos | Categoria |
|---|---|---|---|
| Curso | 10 | 1 | pequena |
| Disciplina | 250 | 9 | pequena |
| Aluno | 20.000 | 907 | grande |
| Inscrição | 199.440 | 1.415 | grande |

<div class="legend">

Acima de $M^2$ blocos, ordenar ou particionar uma tabela exige mais de uma passada sobre ela. $M = 16$ deixa as contas na escala dos exemplos do livro, conferíveis à mão; com $M = 64$, uma tabela grande teria de passar de 4.096 blocos, cerca de 500 mil alunos, sem mudar as conclusões.

</div>

---

# Carga da árvore B+

<div class="lead">Registro a registro, em ordem aleatória: folhas 69% cheias.</div>

<Barras nome="bplus-folhas" unidade="blocos" />

<div class="legend">

Cada aluno entra pela inserção comum, que divide a folha cheia em duas. Com inserções em ordem aleatória, o livro prevê nós cerca de dois terços cheios. A carga em massa montaria as folhas cheias, perto dos 907 blocos do heap.

</div>

<div class="takeaway small">Mantivemos a inserção comum, que é a árvore que inserções e remoções produzem. O custo é um scan da árvore B+ ler 45% mais blocos que o do heap.</div>

<Footnotes separator>
<Footnote :number="1">Silberschatz, 7ª ed., seção 14.3.4, p. 649, e seção 14.4.4, p. 653–655.</Footnote>
</Footnotes>

---

# Tamanho e função do hash

<div class="lead">Buckets com 20% de folga e CRC32 como função de hash.</div>

$$\text{buckets} = \left\lceil \frac{n_r}{f_r} \cdot 1{,}2 \right\rceil = \lceil 907 \cdot 1{,}2 \rceil = 1.089$$

<Barras nome="hash-overflow" unidade="blocos de overflow" :series="{ a: 'CRC32', b: 'função uniforme' }" />

<div class="legend">

$n_r = 20.000$ alunos e $f_r \approx 22$ alunos por bloco: buckets 83% cheios em média. O CRC32 deixa quase o mesmo overflow que uma função uniforme. Por CR, alunos com o mesmo CR caem no mesmo bucket, e mais buckets não resolvem.

</div>

<Footnotes separator>
<Footnote :number="1">Silberschatz, 7ª ed., seção 14.5, p. 660.</Footnote>
</Footnotes>

---
class: top
---

# Índice secundário

<div class="lead">Uma entrada por valor de CR; cada aluno da faixa custa um bloco de dados.</div>

<div class="two-cols side-chart">
<div>

<Indice />

</div>
<div class="legend">

Cada valor de CR aparece uma vez na folha e aponta para a lista dos alunos com ele: 961 blocos de lista, um por valor.

Com o heap embaralhado, cada referência cai num bloco diferente.

Sobre a árvore B+ por DRE, a referência é o DRE, porque o registro muda de folha nas divisões; cada leitura desce a árvore.

</div>
</div>

<Footnotes separator>
<Footnote :number="1">Silberschatz, 7ª ed., seção 14.4.2, p. 652–653.</Footnote>
</Footnotes>

---

# Matriz de experimentos

<style scoped>
td, th { padding-top: 0.32rem; padding-bottom: 0.32rem; }
</style>

<div class="lead">8 configurações × 3 algoritmos × 3 tamanhos de junção, mais as seleções em Aluno.</div>

| Configuração | Mestre (chave primária) | Detalhe (chave estrangeira) |
|---|---|---|
| sem índice | heap | heap |
| B+ na mestre | árvore B+ pela chave | heap |
| hash na mestre | hash pela chave | heap |
| B+ nas duas | árvore B+ pela chave | árvore B+ pela chave estrangeira |
| hash nas duas | hash pela chave | hash pela chave estrangeira |
| B+ na mestre + índice secundário | árvore B+ pela chave | heap com índice secundário B+ |
| hash na mestre + índice secundário | hash pela chave | heap com índice secundário B+ |
| índice secundário nas duas | heap com índice secundário hash | heap com índice secundário B+ |

<div class="legend">

Junções: Curso ⋈ Disciplina, Curso ⋈ Aluno e Aluno ⋈ Inscrição. Comparamos o resultado de cada medição com o da mesma consulta em SQL, executada no SQLite.

</div>

---

# O que cada algoritmo aproveita

<style scoped>
th { white-space: nowrap; }
</style>

<div class="lead">Só o sort-merge usa índice secundário; nested-loop e hash join leem as tabelas inteiras.</div>

| Configuração | Nested-loop | Sort-merge | Hash join |
|---|---|---|---|
| Sem índice | lê as duas | ordena as duas | particiona as duas |
| Organização primária na mestre | lê as duas | não ordena a árvore B+ | particiona as duas |
| Organização primária nas duas | lê as duas | não ordena as árvores B+ | usa os buckets dos dois hashes como partições |
| Organização primária e índice secundário | lê as duas | lê a detalhe pelo índice | particiona as duas |
| Índice secundário nas duas | lê as duas | lê a detalhe pelo índice | particiona as duas |

<div class="legend">

Por isso, nas linhas com índice secundário, o nested-loop e o hash join repetem os números das linhas sem ele.

</div>

---

# Lados das junções

<div class="lead">A menor tabela é a externa do nested-loop e a construção do hash join.</div>

<Numeros nome="construcao" unidade="blocos transferidos no hash join, Curso ⋈ Aluno em heaps" />

<div class="legend">

Curso cabe na área de trabalho: o hash join monta a tabela hash em memória e lê Aluno uma vez, sem partições. Com Aluno na construção, as duas tabelas seriam particionadas, Aluno em dois níveis. No nested-loop o lado pesa pouco: a menor como externa poupa cerca de 1% em Aluno ⋈ Inscrição.

</div>

<Footnotes separator>
<Footnote :number="1">Silberschatz, 7ª ed., seção 15.5.5, p. 714–717.</Footnote>
</Footnotes>

---

# Visão geral das junções

<div class="lead">Blocos transferidos nas 72 medições; quanto mais escura a célula, mais blocos.</div>

<Mapa nome="mapa-juncoes" />

<div class="legend">

Cada coluna de três é um tamanho de junção, e cada linha, uma configuração.

</div>

---

# Junção de tabelas grandes

<div class="lead">Aluno ⋈ Inscrição em heaps: o hash join transfere 7 vezes menos que o nested-loop.</div>

<Numeros nome="grande-heaps" unidade="blocos transferidos" />

<div class="formula-box">

$$\text{nested-loop} = b_r + \left\lceil \frac{b_r}{M-2} \right\rceil b_s = 907 + 65 \cdot 1.415 = 92.882$$

<div class="legend">

Aluno, a externa, tem $b_r = 907$ blocos, e Inscrição, $b_s = 1.415$; cada passada leva $M - 2 = 14$ blocos da externa.

</div>
</div>

<Footnotes separator>
<Footnote :number="1">Silberschatz, 7ª ed., seção 15.5.2, p. 707.</Footnote>
</Footnotes>

---

# Tabelas organizadas pelo campo da junção

<div class="lead">Com Aluno e Inscrição organizadas por DRE, a junção cai para cerca de 3.300 blocos.</div>

<Pares nome="pares-organizadas" unidade="blocos transferidos, Aluno ⋈ Inscrição" />

<div class="legend">

As duas tabelas já estão em ordem de DRE, nas árvores B+, ou nos mesmos buckets, nos hashes: a junção lê cada uma uma vez, $b_r + b_s$ blocos.

</div>

---

# Configurações que pioram

<div class="lead">Nested-loop sobre árvores B+ e sort-merge pelo índice secundário.</div>

<Pares nome="pares-piora" unidade="blocos transferidos, Aluno ⋈ Inscrição" />

<div class="legend">

O nested-loop não usa a ordem da árvore B+ e lê as folhas, 45% maiores que os heaps. O sort-merge pelo índice não ordena Inscrição, mas lê um bloco de dados por inscrição.

</div>

<Footnotes separator>
<Footnote :number="1">Silberschatz, 7ª ed., seção 15.5.4.3, p. 712.</Footnote>
</Footnotes>

---

# Junção com tabela pequena

<div class="lead">Curso cabe na área de trabalho: nested-loop e hash join leem cada bloco uma vez.</div>

<Barras nome="pequena-grande" unidade="blocos transferidos" />

<div class="formula-box">

$$b_r + b_s = 1 + 907 = 908$$

<div class="legend">

Curso tem $b_r = 1$ bloco, e Aluno, $b_s = 907$. O nested-loop faz uma passada, e o hash join não particiona; o sort-merge ordena Aluno.

</div>
</div>

<Footnotes separator>
<Footnote :number="1">Silberschatz, 7ª ed., p. 707 e 717.</Footnote>
</Footnotes>

---

# Seleção por igualdade

<div class="lead">Em DRE: de 453 leituras no heap a 1,3 no hash.</div>

<Numeros nome="igualdade" unidade="leituras de blocos, média de 10 chaves" />

<div class="legend">

Heap: metade do arquivo, em média. Árvore B+: um bloco por nível. Hash: o bucket e, às vezes, o overflow. Índice hash: o bucket do índice e o bloco do registro.

</div>

<Footnotes separator>
<Footnote :number="1">Silberschatz, 7ª ed., seção 15.3.1, p. 695–698.</Footnote>
</Footnotes>

---

# Faixa seletiva

<div class="lead">CR > 9, 1% dos alunos: a árvore B+ por CR lê 15 blocos; o scan, 907.</div>

<Barras nome="faixa-1" unidade="leituras" />

<div class="legend">

Árvore B+ por CR: a descida e as 13 folhas da faixa. Índice secundário: um bloco de dados por aluno, 192, mais as folhas e as listas. Hash por CR: sem ordem, lê o arquivo inteiro, maior que o heap por causa do overflow.

</div>

<Footnotes separator>
<Footnote :number="1">Silberschatz, 7ª ed., seção 15.3.2, p. 698.</Footnote>
</Footnotes>

---

# Faixa larga

<div class="lead">CR < 5, 50% dos alunos: o índice secundário lê 11 vezes o scan.</div>

<Numeros nome="faixa-50" unidade="leituras de blocos" />

<div class="legend">

Índice secundário: um bloco de dados por aluno, cerca de 10 mil. Scan: 907, qualquer que seja a seletividade.

</div>

<div class="takeaway small">Com o heap embaralhado, o índice secundário deixa de compensar quando o resultado passa de cerca de 907 linhas, 4,5% de Aluno.</div>


---
class: top
---

# Política de substituição

<div class="lead">A matriz usa LRU. A MRU poupa 1% no nested-loop e lê 2,3 vezes mais na faixa pelo índice.</div>

<div class="two-cols side-chart">
<div>

<Pares nome="pares-politica" unidade="leituras de blocos" estreito />

</div>
<div class="legend">

No nested-loop, Inscrição é relida inteira a cada passada, e a MRU guarda 15 blocos dela de uma passada para a seguinte.

Na faixa pelo índice em CR, com Aluno organizado por DRE, cada aluno é lido descendo a árvore B+ desde a raiz. A LRU mantém a raiz e os nós internos no pool; a MRU os expulsa logo depois do uso.

</div>
</div>

<Footnotes separator>
<Footnote :number="1">Silberschatz, 7ª ed., seção 13.5.2, p. 608–609.</Footnote>
</Footnotes>

---

# Ocupação após a manutenção

<div class="lead">Remoção e inserção de 20% dos alunos: o heap não cresce; a árvore B+ cresce 10%.</div>

<Pares nome="pares-ocupacao" unidade="blocos usados" />

<div class="legend">

O heap reaproveita o espaço deixado pelas remoções. A árvore B+ divide folhas nas inserções e só funde folhas que ficam abaixo da metade. O hash por DRE ganha blocos de overflow.

</div>

---

# Medido × estimado

<div class="lead">58 de 84 medições de junção e faixa ficam a até 5% do custo estimado.</div>

| Caso | Medido | Estimado | Causa |
|---|---|---|---|
| Nested-loop, Curso em hash ⋈ Aluno | 927 | 1.834 | o estimado conta os 20 buckets; o operador agrupa só os 10 com cursos e faz 1 passada |
| Faixa de 50% pelo índice em CR, Aluno organizado por DRE | 12.896 | 30.660 | a raiz e os nós internos da árvore B+ ficam no pool entre as descidas |

<div class="legend">

As 84 medições são as junções e as faixas. As outras diferenças estão no apêndice.

</div>

<Footnotes separator>
<Footnote :number="1">Silberschatz, 7ª ed., cap. 15.</Footnote>
</Footnotes>

---

# Revisão do código da IA

<div class="lead">Cada correção é um commit ligado ao código bruto que ela corrige.</div>

<div class="scale">
<div><b>21</b><span>commits com o código bruto da IA, como veio</span></div>
<div><b>96</b><span>commits de correção, cada um ligado ao commit que corrige</span></div>
<div><b>16</b><span>casos de estresse, rodados na versão de antes e na de depois</span></div>
</div>

<div class="legend">

Cada correção registra o defeito, como foi encontrado e qual regra violava. Testes de propriedade (Hypothesis) cobrem a árvore B+, o buffer pool e a ordenação, e comparamos o resultado de cada medição com o da mesma consulta no SQLite.

</div>


---

# Um defeito corrigido

<div class="lead">O hash join gerado guardava as partições em listas fora do pool.</div>

<Pares nome="pares-defeito" unidade="blocos, Turma ⋈ Inscrição" />

<div class="legend">

A versão gerada gravava cada partição em lotes que não respeitavam o fim dos blocos. A LRU expulsava o último bloco, ainda incompleto, de outra partição, que era lido e gravado de novo. A correção mantém o último bloco pinado até encher. O resultado da junção era o mesmo nas duas versões.

</div>


---

# Recomendações para junções

<div class="lead">Organização primária, índices e algoritmo conforme o tamanho das tabelas.</div>

| Carga | Recomendação | Blocos transferidos |
|---|---|---|
| Junção frequente de duas tabelas grandes pela chave | organizar as duas pelo campo da junção: sort-merge sobre árvores B+, ou hash join sobre hashes com o mesmo número de buckets | 3.374 e 3.268, contra 12.584 em heaps |
| Duas tabelas grandes em heap | hash join | 12.584, contra 16.456 no sort-merge e 92.882 no nested-loop |
| Uma das tabelas cabe na área de trabalho | nested-loop ou hash join, com a menor como externa ou construção | 908, contra 6.461 no sort-merge |
| Detalhe com índice secundário na chave estrangeira | ordenar a detalhe em vez de lê-la pelo índice | cerca de 220 mil pelo índice, contra 16.456 ordenando |

---

# Recomendações para seleções e buffer pool

<div class="lead">Caminho de acesso conforme a seletividade, e a política de substituição.</div>

| Carga | Recomendação | Leituras de blocos |
|---|---|---|
| Igualdade na chave | hash ou árvore B+ pela chave; em heap, índice secundário hash | 1,3, 3 e 2, contra 453 no scan |
| Faixa seletiva, cerca de 1% | árvore B+ pelo campo; índice secundário B+ como alternativa | 15 e 272, contra 907 no scan |
| Faixa larga, cerca de 50% | árvore B+ pelo campo, ou scan; índice secundário não | 664 e 907, contra 10.348 pelo índice |
| Buffer pool | LRU, com áreas fixas por tipo de página | com MRU: 91.907 em vez de 92.882 no nested-loop, mas 30.283 em vez de 12.896 na faixa pelo índice |

---
layout: end
---

# Perguntas

---

# Apêndice: outras diferenças entre medido e estimado

| Caso | Medido | Estimado | Causa |
|---|---|---|---|
| Sort-merge, Curso ⋈ Aluno lendo Aluno pelo índice | 8.205 | 20.066 | o índice foi montado varrendo o heap, então as referências de cada curso estão em ordem física e leituras seguidas caem no mesmo bloco |
| Hash join, Aluno ⋈ Inscrição, gravações | 5.371 | 4.674 | cada partição é um arquivo com cabeçalho próprio, e o segundo nível de partições tem blocos parcialmente cheios que o estimado não conta |

---

# Apêndice: Aluno ⋈ Inscrição

<style scoped>
table { font-size: 0.9em; }
</style>

<Tabela nome="juncoes-grande-grande" />

<div class="legend">

Blocos transferidos medidos e, entre parênteses, o custo estimado.

</div>

---

# Apêndice: Curso ⋈ Aluno

<style scoped>
table { font-size: 0.9em; }
</style>

<Tabela nome="juncoes-pequena-grande" />

<div class="legend">

Blocos transferidos medidos e, entre parênteses, o custo estimado.

</div>

---

# Apêndice: Curso ⋈ Disciplina

<style scoped>
table { font-size: 0.9em; }
</style>

<Tabela nome="juncoes-pequena-pequena" />

<div class="legend">

Blocos transferidos medidos e, entre parênteses, o custo estimado.

</div>

---

# Apêndice: seleções

<Tabela nome="selecoes" />

<div class="legend">

Leituras de blocos. Na igualdade, média das 10 chaves. No heap com índice, o índice é hash na igualdade e B+ na faixa.

</div>

---

# Apêndice: ocupação

<style scoped>
table { font-size: 0.85em; }
</style>

<Tabela nome="ocupacao" />

---

# Apêndice: estresse (1 de 2)

<style scoped>
table { font-size: 0.85em; }
</style>

<Tabela nome="estresse" :de="0" :ate="8" />

<div class="legend">

Leituras de blocos em cada versão.

</div>

---

# Apêndice: estresse (2 de 2)

<style scoped>
table { font-size: 0.85em; }
</style>

<Tabela nome="estresse" :de="8" />

<div class="legend">

Leituras de blocos em cada versão. "Falhou": a versão de antes levantou erro; "incorreto": o resultado diferiu do da mesma consulta no SQLite.

</div>
