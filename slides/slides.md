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

Uma bancada que conta os blocos transferidos em cada configuração física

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

<div class="lead">Qual configuração física lê menos blocos em cada carga?</div>

O enunciado pede comparar configurações do gerente de armazenamento: organização primária, índices e gerência do buffer pool.

<div class="scale">
<div><b>Blocos</b><span>transferidos entre o disco simulado e o buffer pool: a medida de custo</span></div>
<div><b>5</b><span>organizações primárias: heap, B+ e hash, estas duas por campo UNIQUE ou NOT UNIQUE</span></div>
<div><b>2</b><span>operações: junção natural mestre-detalhe e seleção</span></div>
</div>

<div class="takeaway small">O tempo de relógio é gravado, mas a comparação usa só a contagem de blocos.</div>


---

# A bancada

<div class="lead">Toda leitura de bloco passa pelo buffer pool.</div>

<div class="stack">
<div><b>Bancada</b> <span>monta cada configuração, roda as operações e grava os CSVs de results/</span></div>
<div><b>Mini Monitor</b> <span>uma primitiva por algoritmo: nested-loop, sort-merge, hash join e seleções</span></div>
<div><b>Armazenamento</b> <span>heap, B+, hash estático, índices secundários e catálogo</span></div>
<div class="pool"><b>Buffer pool</b> <span>conta requisições, acertos, faltas e gravações, por área</span></div>
<div><b>Gerente de arquivos</b> <span>lê e grava blocos de 4 KB e conta leituras, gravações e seeks</span></div>
</div>

<div class="takeaway small">Nenhuma camada acima do pool lê o disco. Por isso as contagens se comparam entre configurações.</div>


---

# A base de teste

<div class="lead">Uma universidade com tabelas pequenas e grandes, medidas em blocos.</div>

| Tabela | Registros | Blocos | Categoria |
|---|---|---|---|
| Curso | 10 | 1 | pequena |
| Disciplina | 250 | 9 | pequena |
| Aluno | 20.000 | 907 | grande |
| Inscrição | 199.440 | 1.415 | grande |

<div class="legend">

Pequena: cabe na área de trabalho, $M = 16$ blocos. Grande: passa de $M^2 = 256$ blocos e não cabe numa ordenação ou num particionamento de uma passada só. Cada registro fica inteiro num bloco, numa página com slots; Aluno, com listas de e-mails e campos opcionais, tem cerca de 22 registros por bloco.

</div>


---

# Configuração-base

<div class="lead">42 frames em áreas fixas; 16 deles são a área de trabalho do operador.</div>

<div class="two-cols">
<div>

**Dados**, 16 frames: páginas lidas de passagem
<div class="frames"><i v-for="i in 16" :key="i" /></div>

**Índice**, 8 frames
<div class="frames"><i v-for="i in 8" :key="i" /></div>

**Catálogo**, 2 frames
<div class="frames"><i v-for="i in 2" :key="i" /></div>

**Trabalho**, 16 frames: *M* das fórmulas
<div class="frames work"><i v-for="i in 16" :key="i" /></div>

</div>
<div>

- Bloco de 4 KB; uma página é um bloco.
- Áreas fixas: uma página só expulsa outra da mesma área.
- A área de trabalho guarda o que o operador cria ou segura: runs, partições e os blocos da relação externa do nested-loop.
- LRU em todas as áreas.
- Antes de cada medição, as áreas de dados, índice e trabalho são esvaziadas; o catálogo fica.

</div>
</div>


---

# Matriz de experimentos

<div class="lead">8 configurações × 3 algoritmos × 3 tamanhos de junção, mais as seleções em Aluno.</div>

| Cenário | Mestre (chave primária) | Detalhe (chave estrangeira) |
|---|---|---|
| a | heap | heap |
| b | B+ ou hash pela chave | heap |
| c | B+ ou hash pela chave | B+ ou hash pela chave estrangeira |
| d | B+ ou hash pela chave | heap, com índice B+ na chave estrangeira |
| e | heap, com índice hash na chave | heap, com índice B+ na chave estrangeira |

<div class="legend">

Junções: Curso ⋈ Disciplina, Curso ⋈ Aluno e Aluno ⋈ Inscrição. Cada medição confere linhas e checksum com o SQLite.

</div>


---

# Notação

<div class="lead">Os símbolos das fórmulas e o valor de cada um nesta base.</div>

| Símbolo | Significado | Nesta base |
|---|---|---|
| $b_r$, $b_s$ | blocos das relações $r$ e $s$ | Aluno 907, Inscrição 1.415 |
| $M$ | frames da área de trabalho | 16 |
| $h$ | níveis da B+, da raiz até a folha | 3 na B+ de Aluno por DRE |
| $n$ | linhas do resultado | 192 na faixa de 1% |
| $p$ | passadas de particionamento do hash join | 2 em Aluno ⋈ Inscrição |
| $n_h$ | partições por passada do hash join | $M - 1 = 15$ |

<div class="legend">

Custo é o número de blocos transferidos: leituras mais gravações. Cada slide com fórmula repete o significado dos símbolos que usa.

</div>

<Footnotes separator>
<Footnote :number="1">Silberschatz, Korth e Sudarshan, Database System Concepts, 7ª ed., cap. 15.</Footnote>
</Footnotes>

---

# Carga da B+

<div class="lead">Registro a registro, em ordem aleatória: folhas 69% cheias.</div>

<Barras nome="bplus-folhas" unidade="blocos" />

<div class="legend">

A base está embaralhada, e cada aluno entra pela inserção comum, que divide a folha cheia em duas. Com inserções em ordem aleatória, o livro prevê nós mais de dois terços cheios. A carga em massa ordenaria os registros e montaria as folhas cheias, com cerca de 907 blocos.

</div>

<div class="takeaway small">Mantivemos a inserção comum, que é a árvore que inserções e remoções produzem. O custo é um scan da B+ ler 45% mais blocos que o do heap (1.311 ÷ 907).</div>

<Footnotes separator>
<Footnote :number="1">Silberschatz, 7ª ed., seção 14.3.4, p. 649, e seção 14.4.4, p. 653–655.</Footnote>
</Footnotes>

---

# Tamanho e função do hash

<div class="lead">Buckets com 20% de folga e CRC32 como função de hash.</div>

$$\text{buckets} = \left\lceil \frac{n_r}{f_r} \cdot 1{,}2 \right\rceil = \lceil 907 \cdot 1{,}2 \rceil = 1.089$$

<Barras nome="hash-overflow" unidade="blocos de overflow" :series="{ b: 'previsto', a: 'medido' }" />

<div class="legend">

$n_r = 20.000$ alunos e $f_r \approx 22$ alunos por bloco: buckets 83% cheios em média. Com uma função uniforme, os alunos por bucket seguem uma Poisson de média 18,4, que prevê 181 blocos de overflow. Por CR, alunos com o mesmo CR caem no mesmo bucket.

</div>

<Footnotes separator>
<Footnote :number="1">Silberschatz, 7ª ed., seção 14.5, p. 660. Previsão calculada em bench/plots.py.</Footnote>
</Footnotes>

---

# Junção de tabelas grandes

<div class="lead">Aluno ⋈ Inscrição em heaps: o hash join transfere 7 vezes menos que o nested-loop.</div>

<Barras nome="grande-heaps" unidade="blocos transferidos" />

<div class="formula-box">

$$\text{nested-loop} = b_r + \left\lceil \frac{b_r}{M-2} \right\rceil b_s = 907 + 65 \cdot 1.415 = 92.882$$

<div class="legend">

$b_r = 907$: Aluno, a externa · $b_s = 1.415$: Inscrição · $M - 2 = 14$ blocos da externa por passada

</div>
</div>

<div class="legend">

O hash join lê e grava cada tabela três vezes: particiona em dois níveis e depois junta as partições.

</div>

<Footnotes separator>
<Footnote :number="1">Silberschatz, 7ª ed., p. 703 (ordenação), 707 (nested-loop) e 716–717 (hash join).</Footnote>
</Footnotes>

---

# Tabelas organizadas pelo campo da junção

<div class="lead">Com Aluno e Inscrição organizadas por DRE, a junção custa cerca de 3.300 transferências.</div>

<Barras nome="grande-organizadas" unidade="blocos transferidos" />

<div class="legend">

Nos dois casos o custo é $b_r + b_s$: o sort-merge lê as folhas das duas B+, já em ordem (1.311 + 2.059); o hash join usa os buckets dos dois hashes, criados com o mesmo número de buckets, como partições prontas (1.277 + 1.991).

</div>

<div class="takeaway small">Organizar as duas tabelas pelo campo da junção reduz o hash join de 12.584 para 3.268 transferências.</div>


---

# Configurações que pioram

<div class="lead">Nested-loop sobre B+ e sort-merge pelo índice secundário.</div>

<Barras nome="grande-piora" unidade="blocos transferidos" />

<div class="legend">

O nested-loop não usa a ordem da B+ e lê arquivos maiores: $b_r = 1.311$ e $b_s = 2.059$ folhas, contra 907 e 1.415 blocos dos heaps. O sort-merge pelo índice secundário não ordena Inscrição, mas lê um bloco de dados por inscrição: cerca de $n = 199.440$ acessos.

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

$b_r = 1$: Curso · $b_s = 907$: Aluno. Curso cabe na área de trabalho: o nested-loop faz uma passada, e o hash join não particiona. O sort-merge ordena Aluno.

</div>
</div>

<Footnotes separator>
<Footnote :number="1">Silberschatz, 7ª ed., p. 707 e 717.</Footnote>
</Footnotes>

---

# Seleção por igualdade

<div class="lead">Em DRE: de 453 leituras no heap a 1,3 no hash.</div>

<Barras nome="igualdade" unidade="leituras, média de 10 chaves" />

<div class="legend">

Heap: $b_r / 2 = 907 / 2$ em média, porque o scan para no registro encontrado. B+: $h = 3$ níveis. Hash: o bucket e a cadeia de overflow. Heap com índice hash: o bucket do índice e o bloco do registro.

</div>

<Footnotes separator>
<Footnote :number="1">Silberschatz, 7ª ed., seção 15.3.1, p. 695–698.</Footnote>
</Footnotes>

---

# Faixa seletiva

<div class="lead">CR > 9, 1% dos alunos: a B+ por CR lê 15 blocos; o scan, 907.</div>

<Barras nome="faixa-1" unidade="leituras" />

<div class="legend">

B+ por CR: $h - 1$ níveis até a primeira folha mais as folhas da faixa, $2 + 13$. Índice secundário: as folhas e as listas do índice, mais $n = 192$ blocos de dados, um por aluno. Hash por CR: não guarda ordem, então a faixa é um scan do arquivo hash, maior que o heap por causa do overflow.

</div>

<Footnotes separator>
<Footnote :number="1">Silberschatz, 7ª ed., seção 15.3.2, p. 698.</Footnote>
</Footnotes>

---

# Faixa larga

<div class="lead">CR < 5, 50% dos alunos: o índice secundário lê 11 vezes o scan.</div>

<Barras nome="faixa-50" unidade="leituras" />

<div class="legend">

Índice secundário: um bloco de dados por aluno, $n = 10.059$, mais as folhas e as listas do índice. B+ por CR: $2 + 662$ folhas. Scan: $b_r = 907$, qualquer que seja a seletividade.

</div>

<div class="takeaway small">Com o heap em ordem aleatória, o índice secundário deixa de compensar quando o resultado passa de cerca de 907 linhas, o número de blocos do heap: 4,5% de Aluno.</div>


---

# Política de substituição

<div class="lead">A matriz usa LRU. A MRU poupa 1% no nested-loop e lê 2,3 vezes mais na faixa pelo índice.</div>

<Barras nome="politica" unidade="leituras" :series="{ a: 'LRU', b: 'MRU' }" />

<div class="two-cols legend">
<div>

**Nested-loop.** Inscrição é relida inteira em cada uma das 65 passadas. A MRU mantém 15 blocos dela entre as passadas: $15 \cdot 65 = 975$ leituras a menos.

</div>
<div>

**Faixa pelo índice sobre a B+ por DRE.** Cada aluno é lido descendo a B+ desde a raiz. A LRU mantém a raiz e os nós internos no pool; a MRU os expulsa logo depois do uso.

</div>
</div>

<Footnotes separator>
<Footnote :number="1">Silberschatz, 7ª ed., seção 13.5.2, p. 608–609.</Footnote>
</Footnotes>

---

# Ocupação após a manutenção

<div class="lead">Remoção e inserção de 20% dos alunos: o heap não cresce; a B+ cresce 10%.</div>

<Barras nome="ocupacao" unidade="blocos usados" :series="{ a: 'após a carga', b: 'após a manutenção' }" />

<div class="legend">

O heap reaproveita o espaço deixado pelas remoções. A B+ divide folhas nas inserções e só funde folhas que ficam abaixo da metade. O hash por DRE passa de 188 para 238 blocos de overflow.

</div>


---

# Medido × estimado

<div class="lead">58 de 84 medições de junção e faixa ficam a até 5% da fórmula.</div>

| Caso | Medido | Fórmula | Causa |
|---|---|---|---|
| Nested-loop, Curso em hash ⋈ Aluno | 927 | 1.834 | o hash de Curso tem 20 buckets e 10 com registros; o operador agrupa os 10 e faz 1 passada, a fórmula conta os 20 |
| Sort-merge, Curso ⋈ Aluno pelo índice | 8.205 | 20.066 | o índice foi montado varrendo o heap, então as referências de cada curso estão em ordem física e leituras seguidas caem no mesmo bloco |
| Faixa de 50% pelo índice sobre a B+ por DRE | 12.896 | 30.660 | a fórmula desce os $h = 3$ níveis por aluno; a raiz e os 8 nós internos ficam na área de dados |
| Hash join, Aluno ⋈ Inscrição, gravações | 5.371 | 4.674 | cada partição é um arquivo com cabeçalho próprio, e o segundo nível de partições tem blocos parciais que a fórmula não conta |

<div class="legend">

As 84 medições são as junções e as faixas. Na igualdade, cada chave cai num ponto diferente do heap; a média das 10 chaves é 453, e a fórmula dá 454.

</div>

<Footnotes separator>
<Footnote :number="1">Fórmulas em bench/costs.py.</Footnote>
</Footnotes>

---

# Revisão do código da IA

<div class="lead">Cada correção é um commit ligado ao código bruto que ela corrige.</div>

<div class="scale">
<div><b>21</b><span>commits com o código bruto da IA, como veio</span></div>
<div><b>96</b><span>commits de correção, cada um ligado ao commit que corrige</span></div>
<div><b>SQLite</b><span>confere linhas e checksum de cada medição</span></div>
</div>

<div class="legend">

Cada correção registra o defeito, como ele foi encontrado e qual regra violava. Há testes de propriedade (Hypothesis) na B+, no buffer pool e na ordenação, e um teste de estresse roda cada caso na versão de antes e na de depois de uma correção.

</div>


---

# Um defeito corrigido

<div class="lead">O hash join gerado guardava as partições em listas fora do pool.</div>

<Barras nome="defeito" unidade="blocos, Turma ⋈ Inscrição" :series="{ b: 'antes', a: 'depois' }" />

<div class="legend">

A versão gerada gravava cada partição em rajadas que não coincidiam com os blocos, e a LRU expulsava o fim incompleto de outra partição, que era lido e gravado de novo. A correção grava bloco a bloco, com o último bloco pinado até encher.

</div>

<div class="takeaway small">O resultado era o mesmo nas duas versões; a lista violava a regra de não guardar dados fora da área de trabalho.</div>


---

# Recomendações

<style scoped>
td { padding-top: 0.3rem !important; padding-bottom: 0.3rem !important; font-size: 0.95rem; }
</style>

<div class="lead">Organização, índice e algoritmo por tipo de carga.</div>

| Carga | Organização e índice | Algoritmo | Slide |
|---|---|---|---|
| Junção de tabelas grandes pela chave | as duas organizadas pelo campo da junção (B+, ou hash com os mesmos buckets) | sort-merge sobre B+, hash join sobre hash | 11 |
| Junção de tabelas grandes em heap | — | hash join; não ler pelo índice secundário | 10, 12 |
| Junção com uma tabela que cabe na área de trabalho | qualquer | nested-loop ou hash join, com a menor como externa ou construção | 13 |
| Igualdade em chave | hash ou B+ pelo campo; em heap, índice hash | — | 14 |
| Faixa seletiva, cerca de 1% | B+ pelo campo; índice B+ secundário como segunda opção | — | 15 |
| Faixa larga, cerca de 50% | B+ pelo campo, ou scan; índice secundário não | — | 16 |
| Buffer pool | áreas fixas com LRU; MRU só para nested-loop com a interna maior que a área | — | 17 |

---
layout: end
---

# Perguntas

---

# Apêndice: Aluno ⋈ Inscrição

<style scoped>
table { font-size: 0.9em; }
</style>

<Tabela nome="juncoes-grande-grande" />

<div class="legend">

Blocos transferidos medidos e, entre parênteses, os da fórmula.

</div>

---

# Apêndice: Curso ⋈ Aluno

<style scoped>
table { font-size: 0.9em; }
</style>

<Tabela nome="juncoes-pequena-grande" />

<div class="legend">

Blocos transferidos medidos e, entre parênteses, os da fórmula.

</div>

---

# Apêndice: Curso ⋈ Disciplina

<style scoped>
table { font-size: 0.9em; }
</style>

<Tabela nome="juncoes-pequena-pequena" />

<div class="legend">

Blocos transferidos medidos e, entre parênteses, os da fórmula.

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

Leituras de blocos em cada versão. "Falhou": a versão de antes levantou erro; "incorreto": o resultado diferiu do SQLite.

</div>
