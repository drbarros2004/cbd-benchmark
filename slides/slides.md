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

Comparamos configurações do gerente de armazenamento: organização primária, índices e gerência do buffer pool.

<div class="scale">
<div><b>Blocos</b><span>transferidos entre o disco simulado e o buffer pool: a medida de custo</span></div>
<div><b>5</b><span>organizações primárias: heap, B+ e hash, estas duas por campo UNIQUE ou NOT UNIQUE</span></div>
<div><b>2</b><span>operações: junção natural mestre-detalhe e seleção</span></div>
</div>


---

# A bancada

<div class="lead">Toda leitura de bloco passa pelo buffer pool.</div>

<div class="layers">
<div class="layer"><b>Bancada</b> <span>monta cada configuração, roda as operações e grava os CSVs</span></div>
<div class="layer"><b>Mini Monitor</b> <span>nested-loop, sort-merge, hash join e seleções</span></div>
<div class="layer"><b>Armazenamento</b> <span>heap, B+, hash estático, índices secundários e catálogo</span></div>
<div class="layer pool"><b>Buffer pool</b> <span>requisições, acertos e faltas</span></div>
<div class="layer pool"><b>Gerente de arquivos</b> <span>leituras e gravações de blocos de 4 KB</span></div>
<div class="layer disk"><b>Disco simulado</b> <span>um arquivo por tabela, índice, run ou partição</span></div>
<div class="side above">pedem páginas ao buffer pool</div>
<div class="side counted">contam cada acesso</div>
</div>


---

# Esquema da base

<div class="lead">Uma universidade com sete tabelas; as junções medidas seguem chaves estrangeiras.</div>

<div class="two-cols schema">
<div>

<Esquema />

</div>
<div>

- Em laranja, as chaves estrangeiras das três junções medidas. Professor é referenciado por Curso, Aluno e Turma.
- Seleções em Aluno: igualdade em DRE, a chave, e faixa em CR, um campo NOT UNIQUE que pode ser nulo.
- O CR é a média das notas finais ponderada pelos créditos: CR > 9 devolve cerca de 1% dos alunos, e CR < 5, cerca de 50%.
- E-mails, telefones e requisitos são listas dentro do registro; o endereço é dividido em campos.
- As linhas ficam em ordem aleatória, e a mesma seed gera sempre a mesma base.

</div>
</div>

---

# Tamanho das tabelas

<div class="lead">Tabelas pequenas e grandes, medidas em blocos.</div>

| Tabela | Registros | Blocos | Categoria |
|---|---|---|---|
| Curso | 10 | 1 | pequena |
| Disciplina | 250 | 9 | pequena |
| Aluno | 20.000 | 907 | grande |
| Inscrição | 199.440 | 1.415 | grande |

<div class="legend">

Pequena: cabe na área de trabalho, de 16 blocos. Grande: passa de 256 blocos, 16 vezes a área de trabalho.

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
- A área de trabalho guarda o que o operador cria ou segura: runs, partições e os blocos da relação externa do nested-loop.
- LRU em todas as áreas.
- Antes de cada medição, o pool é esvaziado, menos o catálogo.

</div>
</div>


---

# Matriz de experimentos

<div class="lead">8 configurações × 3 algoritmos × 3 tamanhos de junção, mais as seleções em Aluno.</div>

| Configuração | Mestre (chave primária) | Detalhe (chave estrangeira) |
|---|---|---|
| Sem índice | heap | heap |
| Organização primária na mestre | B+ ou hash pela chave | heap |
| Organização primária nas duas | B+ ou hash pela chave | B+ ou hash pela chave estrangeira |
| Organização primária e índice secundário | B+ ou hash pela chave | heap com índice secundário B+ |
| Índice secundário nas duas | heap com índice secundário hash | heap com índice secundário B+ |

<div class="legend">

Junções: Curso ⋈ Disciplina, Curso ⋈ Aluno e Aluno ⋈ Inscrição. O resultado de cada medição é conferido com a mesma consulta no SQLite.

</div>


---

# Notação

<div class="lead">Os símbolos das fórmulas e o valor de cada um nesta base.</div>

| Símbolo | Significado | Nesta base |
|---|---|---|
| $b_r$, $b_s$ | blocos das relações $r$ e $s$ | Aluno 907, Inscrição 1.415 |
| $M$ | páginas da área de trabalho | 16 |
| $h$ | níveis da B+, da raiz até a folha | 3 na B+ de Aluno por DRE |
| $n$ | linhas do resultado | 192 na faixa de 1% |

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

<Barras nome="hash-overflow" unidade="blocos de overflow" />

<div class="legend">

$n_r = 20.000$ alunos e $f_r \approx 22$ alunos por bloco: buckets 83% cheios em média. Uma função de hash uniforme deixaria cerca de 181 blocos de overflow, e o CRC32 deixou 188. Por CR, alunos com o mesmo CR caem no mesmo bucket.

</div>

<Footnotes separator>
<Footnote :number="1">Silberschatz, 7ª ed., seção 14.5, p. 660. Previsão para a função uniforme calculada em bench/plots.py.</Footnote>
</Footnotes>

---

# Visão geral das junções

<div class="lead">Blocos transferidos nas 72 medições; quanto mais escura a célula, mais blocos.</div>

<Mapa nome="mapa-juncoes" />

<div class="legend">

A cor segue uma escala logarítmica. Cada coluna de três é um tamanho de junção, e cada linha, uma configuração.

</div>

---

# Junção de tabelas grandes

<div class="lead">Aluno ⋈ Inscrição em heaps: o hash join transfere 7 vezes menos que o nested-loop.</div>

<Numeros nome="grande-heaps" unidade="blocos transferidos" />

<div class="formula-box">

$$\text{nested-loop} = b_r + \left\lceil \frac{b_r}{M-2} \right\rceil b_s = 907 + 65 \cdot 1.415 = 92.882$$

<div class="legend">

$b_r = 907$: Aluno, a externa · $b_s = 1.415$: Inscrição · $M - 2 = 14$ blocos da externa por passada

</div>
</div>

<div class="legend">

O hash join particiona as duas tabelas antes de juntar; o sort-merge ordena as duas.

</div>

<Footnotes separator>
<Footnote :number="1">Silberschatz, 7ª ed., seção 15.5.2, p. 707.</Footnote>
</Footnotes>

---

# Tabelas organizadas pelo campo da junção

<div class="lead">Com Aluno e Inscrição organizadas por DRE, a junção cai para cerca de 3.300 blocos transferidos.</div>

<Barras nome="grande-organizadas" unidade="blocos transferidos" />

<div class="legend">

Nos dois casos o custo é $b_r + b_s$. O sort-merge lê as folhas das duas B+, já em ordem: 1.311 + 2.059. Os dois hashes têm o mesmo número de buckets, e o hash join usa cada bucket como uma partição: 1.277 + 1.991.

</div>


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

<Numeros nome="faixa-50" unidade="leituras de blocos" />

<div class="legend">

Índice secundário: um bloco de dados por aluno, $n = 10.059$, mais as folhas e as listas do índice. B+ por CR: $2 + 662$ folhas. Scan: $b_r = 907$, qualquer que seja a seletividade.

</div>

<div class="takeaway small">Com o heap em ordem aleatória, o índice secundário deixa de compensar quando o resultado passa de cerca de 907 linhas, o número de blocos do heap: 4,5% de Aluno.</div>


---

# Política de substituição

<div class="lead">A matriz usa LRU. A MRU poupa 1% no nested-loop e lê 2,3 vezes mais na faixa pelo índice.</div>

<Pares nome="pares-politica" unidade="leituras de blocos" />

<div class="two-cols legend">
<div>

**Nested-loop.** Inscrição é relida inteira em cada uma das 65 passadas. A MRU mantém 15 blocos dela entre as passadas: $15 \cdot 65 = 975$ leituras a menos.

</div>
<div>

**Faixa pelo índice em CR, com Aluno organizado por DRE.** Cada aluno é lido descendo a B+ desde a raiz. A LRU mantém a raiz e os nós internos no pool; a MRU os expulsa logo depois do uso.

</div>
</div>

<Footnotes separator>
<Footnote :number="1">Silberschatz, 7ª ed., seção 13.5.2, p. 608–609.</Footnote>
</Footnotes>

---

# Ocupação após a manutenção

<div class="lead">Remoção e inserção de 20% dos alunos: o heap não cresce; a B+ cresce 10%.</div>

<Pares nome="pares-ocupacao" unidade="blocos usados" />

<div class="legend">

O heap reaproveita o espaço deixado pelas remoções. A B+ divide folhas nas inserções e só funde folhas que ficam abaixo da metade. O hash por DRE ganha blocos de overflow: de 188 para 238.

</div>


---

# Medido × estimado

<div class="lead">58 de 84 medições de junção e faixa ficam a até 5% do custo estimado.</div>

| Caso | Medido | Estimado | Causa |
|---|---|---|---|
| Nested-loop, Curso em hash ⋈ Aluno | 927 | 1.834 | o hash de Curso tem 20 buckets e 10 com registros; o operador agrupa os 10 e faz 1 passada; o estimado conta os 20 |
| Faixa de 50% pelo índice em CR, Aluno organizado por DRE | 12.896 | 30.660 | o estimado conta os $h = 3$ níveis por aluno; a raiz e os 8 nós internos ficam no pool |

<div class="legend">

As 84 medições são as junções e as faixas. Na igualdade, a média das 10 chaves é 453, e o estimado, 454. As outras diferenças estão no apêndice.

</div>

<Footnotes separator>
<Footnote :number="1">Custos estimados calculados em bench/costs.py, com as fórmulas do Silberschatz.</Footnote>
</Footnotes>

---

# Revisão do código da IA

<div class="lead">Cada correção é um commit ligado ao código bruto que ela corrige.</div>

<div class="scale">
<div><b>21</b><span>commits com o código bruto da IA, como veio</span></div>
<div><b>96</b><span>commits de correção, cada um ligado ao commit que corrige</span></div>
<div><b>SQLite</b><span>confere o resultado de cada medição</span></div>
</div>

<div class="legend">

Cada correção registra o defeito, como ele foi encontrado e qual regra violava. Há testes de propriedade (Hypothesis) na B+, no buffer pool e na ordenação, e um teste de estresse roda cada caso na versão de antes e na de depois de uma correção.

</div>


---

# Um defeito corrigido

<div class="lead">O hash join gerado guardava as partições em listas fora do pool.</div>

<Pares nome="pares-defeito" unidade="blocos, Turma ⋈ Inscrição" />

<div class="legend">

A versão gerada juntava registros de cada partição numa lista e os gravava de uma vez, sem respeitar o fim dos blocos. A LRU expulsava o último bloco, ainda incompleto, de outra partição, que era lido e gravado de novo. A correção grava bloco a bloco, com o último bloco pinado até encher. O resultado da junção era o mesmo nas duas versões.

</div>


---

# Recomendações para junções

<div class="lead">Organização física e algoritmo conforme o tamanho das tabelas.</div>

| Carga | Recomendação | Blocos transferidos |
|---|---|---|
| Junção frequente de duas tabelas grandes pela chave | organizar as duas pelo campo da junção: sort-merge sobre B+, ou hash join sobre hashes com o mesmo número de buckets | 3.374 e 3.268, contra 12.584 em heaps |
| Duas tabelas grandes em heap | hash join | 12.584, contra 16.456 no sort-merge e 92.882 no nested-loop |
| Uma das tabelas cabe na área de trabalho | nested-loop ou hash join, com a menor como externa ou construção | 908, contra 6.461 no sort-merge |
| Detalhe com índice secundário na chave estrangeira | ordenar a detalhe em vez de lê-la pelo índice | cerca de 220 mil pelo índice, contra 16.456 ordenando |

---

# Recomendações para seleções e buffer pool

<div class="lead">Caminho de acesso conforme a seletividade, e a política de substituição.</div>

| Carga | Recomendação | Leituras de blocos |
|---|---|---|
| Igualdade na chave | hash ou B+ pela chave; em heap, índice secundário hash | 1,3, 3 e 2, contra 453 no scan |
| Faixa seletiva, cerca de 1% | B+ pelo campo; índice secundário B+ como alternativa | 15 e 272, contra 907 no scan |
| Faixa larga, cerca de 50% | B+ pelo campo, ou scan; índice secundário não | 664 e 907, contra 10.348 pelo índice |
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

Leituras de blocos em cada versão. "Falhou": a versão de antes levantou erro; "incorreto": o resultado diferiu do SQLite.

</div>
