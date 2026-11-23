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
.slidev-layout.cover h1 { font-size: 2.65rem; line-height: 1.12; margin-top: 1rem; }
.slidev-layout.cover h1 + p { margin-top: 0.5rem !important; color: var(--c-navy); opacity: 1; font-size: 1.25rem; }
</style>

# Indexação e processamento de consultas

Uma bancada que conta os blocos transferidos em cada configuração de armazenamento

<table class="autores">
<caption>Aluno</caption>
<thead><tr><th>nome</th><th>dre</th></tr></thead>
<tbody>
<tr><td>Daniel Rebouças de Sousa Barros</td><td>123273542</td></tr>
<tr><td>Hugo Leandro Antunes</td><td>123143543</td></tr>
<tr><td>Jeson Wen Chen</td><td>123051893</td></tr>
<tr><td>João Batista Brasil Junior</td><td>121091172</td></tr>
<tr><td>Pedro Cintra Silveira</td><td>123419342</td></tr>
</tbody>
</table>

<div class="instituicao">
Universidade Federal do Rio de Janeiro<br />
Construção de Bancos de Dados, prof. Milton Ramirez<br />
Novembro de 2026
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

<div class="lead">Toda transferência de bloco passa pelo buffer pool.</div>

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
class: top
---

# Esquema da base

<div class="lead">Uma universidade com seis tabelas<sup>*</sup>; as junções medidas seguem chaves estrangeiras.</div>

<div class="two-cols schema">
<div>

<Esquema />

</div>
<div>

- Em laranja, as três junções medidas.
- Seleções em Aluno: igualdade em DRE e faixa em CR.
- Campos de alta cardinalidade, como DRE e CPF.

</div>
</div>

<Footnotes separator>
<Footnote><sup>*</sup> Há também a tabela Professor, que existe só para que orientador e professor da turma sejam chaves estrangeiras; ela não entra nas medições.</Footnote>
</Footnotes>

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

- O CR segue uma distribuição normal com média 5.
- As linhas de cada tabela são embaralhadas, e o heap não fica em ordem de nenhum campo.

</div>
</div>

---

# Configuração-base

<div class="lead">42 páginas em áreas fixas; 16 delas são a área de trabalho dos algoritmos.</div>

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
- Uma página só expulsa outra da mesma área, e nunca uma pinada, que está em uso.
- A área de trabalho guarda os blocos de cada algoritmo: a tabela externa do nested-loop, as partições do hash join e as ordenações.
- LRU em todas as áreas.
- Antes de cada medição, o pool é esvaziado, menos o catálogo.

</div>
</div>

---

# Áreas fixas

<div class="lead">Com áreas fixas, M é o mesmo em toda medição, e o medido se compara com a fórmula.</div>

| Opção | O que acontece |
|---|---|
| **Áreas fixas**, a escolhida | o algoritmo tem sempre 16 páginas de trabalho; um scan de tabela grande não expulsa a raiz dos índices nem o catálogo |
| Um pool único, compartilhado | o $M$ de cada operação dependeria do que foi lido antes, e a mesma junção daria contagens diferentes |
| Áreas que se ajustam | páginas emprestadas entre áreas, inclusive as pinadas, e $M$ mudando no meio da operação |

<Footnotes separator>
<Footnote :number="1">Silberschatz, 7ª ed., seções 15.2 e 15.4.1, p. 694 e 701.</Footnote>
</Footnotes>

---

# Tamanho das tabelas

<div class="lead">Pequena cabe nas M = 16 páginas de trabalho; grande passa de M² = 256 blocos.</div>

<Tabela nome="tamanhos" />

<div class="legend">

Acima de $M^2$ blocos, ordenar ou particionar uma tabela exige mais de uma passada sobre ela. $M = 16$ deixa as contas na escala dos exemplos do livro, conferíveis à mão.

</div>

---

# Carga da árvore B+

<div class="lead">Registro a registro, em ordem aleatória: folhas 69% cheias.</div>

<Barras nome="bplus-folhas" unidade="blocos" />

<div class="legend">

- Cada aluno entra pela inserção comum, que divide a folha cheia em duas.
- Com inserções em ordem aleatória, o livro prevê nós cerca de dois terços cheios.
- A carga em massa montaria folhas cheias.

</div>

<div class="takeaway small">Mantivemos a inserção comum, que é a árvore que inserções e remoções produzem. Em troca, um scan da árvore B+ lê 45% mais blocos que o do heap.</div>

<Footnotes separator>
<Footnote :number="1">Silberschatz, 7ª ed., seção 14.3.4, p. 649, e seção 14.4.4, p. 653–655.</Footnote>
</Footnotes>

---
class: top
---

# Tamanho e função do hash

<style scoped>
.formula-box { margin-top: 0 !important; margin-bottom: 1.4rem; }
.barras { row-gap: 0.8rem; }
.barras + .legend { margin-top: 0.6rem; }
</style>

<div class="lead">Buckets com 20% de folga; o CRC32 dispersa como uma função uniforme.</div>

<div class="formula-box">

$$\text{buckets} = \left\lceil \frac{n_r}{f_r} \cdot 1{,}2 \right\rceil = \lceil 907 \cdot 1{,}2 \rceil = 1.089$$

<div class="legend">

$n_r = 20.000$ alunos e $f_r \approx 22$ alunos por bloco: buckets 83% cheios em média.

</div>
</div>

<Barras nome="hash-overflow" unidade="blocos de overflow" :series="{ a: 'CRC32', b: 'função uniforme' }" />

<div class="legend">

No hash por CR, alunos com o mesmo CR caem no mesmo bucket, e aumentar o número de buckets não reduz o overflow.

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

- Cada valor de CR aparece uma vez na folha e aponta para a lista dos alunos com ele, num bloco próprio.
- Com o heap embaralhado, cada referência cai num bloco diferente.
- Sobre a árvore B+ por DRE, a referência é o DRE, porque o registro muda de folha nas divisões; cada leitura desce a árvore.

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

# Visão geral das junções

<div class="lead">Blocos transferidos nas 72 medições; quanto mais escura a célula, mais blocos.</div>

<Mapa nome="mapa-juncoes" />

---

# Junção de tabelas grandes

<div class="lead">Aluno ⋈ Inscrição sem índice: o hash join transfere 7 vezes menos que o nested-loop.</div>

<Barras nome="grande-heaps" unidade="blocos transferidos" />

<div class="formula-box">

$$\text{nested-loop} = b_r + \left\lceil \frac{b_r}{M-2} \right\rceil b_s = 907 + 65 \cdot 1.415 = 92.882$$

<div class="legend">

Aluno, a externa, tem $b_r = 907$ blocos, e Inscrição, $b_s = 1.415$. Cada passada guarda $M - 2 = 14$ blocos de Aluno, e são $\lceil 907 / 14 \rceil = 65$ passadas.

</div>
<div class="paginas">
<span><b class="frames"><i v-for="i in 14" :key="i" /></b>Aluno</span>
<span><b class="frames inscricao"><i /></b>Inscrição</span>
<span><b class="frames saida"><i /></b>saída</span>
<span class="total">as 16 páginas de trabalho</span>

</div>
</div>

<Footnotes separator>
<Footnote :number="1">Silberschatz, 7ª ed., seção 15.5.2, p. 707.</Footnote>
</Footnotes>

---

# Junção com tabela pequena

<div class="lead">Curso cabe na área de trabalho: nested-loop e hash join leem cada bloco uma vez.</div>

<Barras nome="pequena-grande" unidade="blocos transferidos" />

<div class="formula-box">

$$b_r + b_s = 1 + 907 = 908$$

<div class="legend">

Curso tem $b_r = 1$ bloco, e Aluno, $b_s = 907$. Curso é a externa do nested-loop, que lê Aluno uma vez só, e a tabela de construção do hash join, montada em memória sem particionar. O sort-merge ainda ordena Aluno.

</div>
</div>

<Footnotes separator>
<Footnote :number="1">Silberschatz, 7ª ed., p. 707 e 717.</Footnote>
</Footnotes>

---

# O que cada algoritmo aproveita

<style scoped>
th { white-space: nowrap; }
</style>

<div class="lead">Nested-loop e hash join ignoram o índice secundário; o sort-merge lê a detalhe por ele.</div>

| Configuração | Nested-loop | Sort-merge | Hash join |
|---|---|---|---|
| sem índice, hash na mestre | lê as duas | ordena as duas | particiona as duas |
| B+ na mestre | lê as duas | ordena só a detalhe | particiona as duas |
| B+ nas duas | lê as duas | não ordena | particiona as duas |
| hash nas duas | lê as duas | ordena as duas | usa os buckets como partições |
| B+ na mestre + índice secundário | lê as duas | lê a detalhe pelo índice | particiona as duas |
| hash na mestre + índice secundário, índice secundário nas duas | lê as duas | ordena a mestre e lê a detalhe pelo índice | particiona as duas |

<div class="legend">

Por isso, no nested-loop e no hash join, as linhas do mapa com índice secundário repetem os números das linhas sem ele.

</div>

---

# Tabelas organizadas pelo campo da junção

<div class="lead">Com Aluno e Inscrição organizadas por DRE, a junção cai para cerca de 3.300 blocos.</div>

<Pares nome="pares-organizadas" unidade="blocos transferidos, Aluno ⋈ Inscrição" />

<div class="legend">

Nas árvores B+ por DRE, as duas tabelas já estão em ordem; nos hashes por DRE, os mesmos buckets já são as partições. A junção lê cada estrutura uma vez.

</div>

---

# O preço da árvore B+ e do índice

<div class="lead">O nested-loop dobra com árvores B+; o sort-merge pelo índice custa 14 vezes mais.</div>

<div class="two-cols side-chart">
<div>

<Pares nome="pares-piora" unidade="blocos transferidos, Aluno ⋈ Inscrição" estreito />

</div>
<div class="legend">

- Com B+ nas duas, o nested-loop não usa a ordem da árvore e lê as folhas, cerca de 45% maiores que os heaps.
- Inscrição é relida a cada passada sobre Aluno, e os dois aumentos se multiplicam: o custo dobra.
- Com índice secundário nas duas, o sort-merge não ordena Inscrição, mas lê um bloco de dados por inscrição.

</div>
</div>

<Footnotes separator>
<Footnote :number="1">Silberschatz, 7ª ed., seção 15.5.4.3, p. 712.</Footnote>
</Footnotes>

---

# Seleção por igualdade

<div class="lead">Em DRE: de 453 leituras no heap a 1,3 no hash.</div>

<Numeros nome="igualdade" unidade="leituras de blocos, média de 10 chaves" />

<div class="legend">

O scan para no aluno encontrado e lê, em média, metade do heap.

</div>

<Footnotes separator>
<Footnote :number="1">Silberschatz, 7ª ed., seção 15.3.1, p. 695–698.</Footnote>
</Footnotes>

---

# Faixa seletiva

<div class="lead">CR > 9, 1% dos alunos: a árvore B+ por CR lê 15 blocos; o scan, 907.</div>

<Barras nome="faixa-1" unidade="leituras de blocos" />

<div class="legend">

- A árvore B+ por CR desce até a primeira folha e lê as 13 folhas da faixa.
- O índice secundário lê um bloco de dados por aluno, 192, mais as folhas e as listas.
- O hash por CR não guarda ordem e lê o arquivo inteiro, maior que o heap por causa do overflow.

</div>

<Footnotes separator>
<Footnote :number="1">Silberschatz, 7ª ed., seção 15.3.2, p. 698.</Footnote>
</Footnotes>

---

# Faixa larga

<div class="lead">CR < 5, 50% dos alunos: o índice secundário lê 11 vezes o scan.</div>

<Barras nome="faixa-50" unidade="leituras de blocos" />

<div class="legend">

O índice secundário lê um bloco de dados por aluno, cerca de 10 mil.

</div>

<div class="takeaway small">Com o heap embaralhado, o índice secundário só compensa enquanto a faixa devolve menos linhas que os 907 blocos do heap, cerca de 4,5% de Aluno.</div>


---

# Medido × estimado

<div class="lead">58 de 84 medições ficam a até 5% do estimado; as maiores diferenças ficam abaixo dele.</div>

<div class="legend">

As outras 26, agrupadas pela causa da diferença:

</div>

| Medições | Exemplo: medido e estimado | Causa |
|---|---|---|
| 6, sort-merge pelo índice | Curso ⋈ Aluno: 8.205 e 20.066 | o índice secundário foi montado varrendo o heap, então leituras seguidas pelo índice caem no mesmo bloco |
| 9, com tabela em hash | nested-loop, hash na mestre, Curso ⋈ Aluno: 927 e 1.834 | o estimado conta todos os blocos do hash, com buckets vazios e folga; a ordenação grava só blocos cheios, e o nested-loop e o hash join pulam os buckets vazios |
| 2, faixa pelo índice com Aluno em B+ por DRE | faixa larga: 12.896 e 30.660 | a raiz e os nós internos da árvore B+ ficam no pool entre as descidas |

<div class="legend">

As 9 restantes ficam entre 5% e 19% do estimado; nas tabelas pequenas, a diferença é de 1 ou 2 blocos.

</div>


---

# Medido × estimado

<div class="lead">58 de 84 medições ficam a até 5% do estimado; as maiores diferenças ficam abaixo dele.</div>

<Dispersao />

---
class: top
---

# Política de substituição

<div class="lead">A MRU poupa 1% no nested-loop e lê 2,3 vezes mais na faixa pelo índice.</div>

<div class="two-cols side-chart">
<div>

<Pares nome="pares-politica" unidade="leituras de blocos" estreito />

</div>
<div class="legend">

- No nested-loop, Inscrição é relida inteira a cada passada, e a MRU guarda 15 blocos dela de uma passada para a seguinte.
- Na faixa larga pelo índice em CR, com Aluno em árvore B+ por DRE, cada aluno é lido descendo a árvore desde a raiz.
- A LRU mantém a raiz e os nós internos no pool; a MRU os expulsa logo depois do uso.
- Nessa faixa, 58% das requisições acertam no pool com LRU, e 1% com MRU.

</div>
</div>

<Footnotes separator>
<Footnote :number="1">Silberschatz, 7ª ed., seção 13.5.2, p. 608–609.</Footnote>
</Footnotes>

---

# Ocupação após a manutenção

<div class="lead">Após trocar 20% dos alunos, a árvore B+ cresce 10%, o hash, 4%, e o heap não cresce.</div>

<div class="two-cols side-chart">
<div>

<Pares nome="pares-ocupacao" unidade="blocos usados" estreito />

</div>
<div class="legend">

- O heap reaproveita o espaço deixado pelas remoções.
- A árvore B+ divide folhas nas inserções e só funde folhas que ficam abaixo da metade.
- O hash por DRE ganha blocos de overflow.

</div>
</div>

---

# Revisão do código da IA

<div class="lead">Cada correção é um commit ligado ao código bruto que ela corrige.</div>

<div class="scale">
<div><b>21</b><span>commits com o código bruto da IA, como veio</span></div>
<div><b>96</b><span>commits de correção, cada um ligado ao commit que corrige</span></div>
<div><b>16</b><span>casos de estresse, rodados na versão de antes e na de depois</span></div>
</div>

<div class="legend">

Cada correção registra o defeito, como foi encontrado e qual regra violava. Testes de propriedade (Hypothesis) cobrem a árvore B+, o buffer pool e a ordenação.

</div>



---

# Revisão do código da IA

<div class="lead">Cada correção é um commit ligado ao código bruto que ela corrige.</div>

<div class="commits">
<div class="commit ai">
<b>549affe</b> feat(monitor): seleções por igualdade e faixa

<span class="trailer">Origem: ai-raw</span>

```python
while item := self.source.scan():
    row = item[1]
    if self._row_key(row) == self._target:
        yield row
```

</div>
<i>→</i>
<div class="commit review">
<b>0873e6e</b> fix(monitor): encerra scan após igualdade UNIQUE

<span class="trailer">Origem: review<br>Corrige: 549affe</span>

```python
    if self._row_key(row) == self._target:
        yield row
        return
```

</div>
</div>

<div class="legend">

São 21 commits com o código bruto da IA e 96 correções. Aqui, a igualdade em DRE continuava o scan depois de achar o único aluno; no caso de estresse com o DRE no meio do heap, a correção leva de 450 a 226 leituras de blocos.

</div>

---

# Testes de estresse

<div class="lead">A versão corrigida lê menos ou deixa de errar na maioria dos casos-limite.</div>

<div class="two-cols side-chart">
<div>

<Pares nome="pares-estresse" unidade="leituras de blocos nos casos em que a leitura caiu mais vezes" estreito />

</div>
<div class="legend">

- A igualdade na árvore B+ caía num scan e passou a descer a árvore.
- O hash join gravava nas partições as linhas com chave nula, que não casam com nenhuma; agora as descarta antes.
- A busca no hash com overflow longo caía num scan e passou a percorrer só a cadeia do bucket.
- Outros cinco casos falhavam ou davam resultado diferente do da mesma consulta no SQLite.

</div>
</div>

---

# Um defeito corrigido

<div class="lead">O hash join gerado guardava as partições em listas fora do pool.</div>

<div class="two-cols side-chart">
<div>

<Particoes />

</div>
<div>

<Pares nome="pares-defeito" unidade="blocos, Turma ⋈ Inscrição" estreito />

</div>
</div>

<div class="legend">

As duas versões devolviam o mesmo resultado; o defeito apareceu ao comparar a contagem com o custo estimado.

</div>

---

# Recomendações para junções

<div class="lead">Organização primária, índices e algoritmo conforme o tamanho das tabelas.</div>

| Carga | Recomendação | Blocos transferidos |
|---|---|---|
| Junção frequente de duas tabelas grandes pela chave | organizar as duas pelo campo da junção: sort-merge sobre árvores B+, ou hash join sobre hashes com o mesmo número de buckets | 3.374 e 3.268, contra 12.584 sem índice |
| Duas tabelas grandes sem índice | hash join | 12.584, contra 16.456 no sort-merge e 92.882 no nested-loop |
| Uma das tabelas cabe na área de trabalho | nested-loop com a menor como externa, ou hash join com ela como construção, se ela não estiver em hash | 908, contra 6.461 no sort-merge e 2.791 no hash join com Curso em hash |
| Detalhe com índice secundário na chave estrangeira | ordenar a detalhe em vez de lê-la pelo índice | cerca de 220 mil pelo índice, contra 11 mil a 17 mil ordenando |

---

# Recomendações para seleções e manutenção

<style scoped>
table { font-size: 0.92em; }
</style>

<div class="lead">Caminho de acesso, organização e política de substituição conforme a carga.</div>

| Carga | Recomendação | Leituras de blocos |
|---|---|---|
| Igualdade na chave | hash ou árvore B+ pela chave; em heap, índice secundário hash | 1,3, 3 e 2, contra 453 no scan |
| Faixa seletiva, cerca de 1% | árvore B+ pelo campo; índice secundário B+ como alternativa | 15 e 272, contra 907 no scan |
| Faixa larga, cerca de 50% | árvore B+ pelo campo, ou scan; índice secundário não | 664 e 907, contra 10.348 pelo índice |
| Muitas inserções e remoções | heap; a árvore B+ é a que mais cresce | blocos após trocar 20% dos alunos: heap igual, hash +4%, árvore B+ +10% |
| Buffer pool | LRU, com áreas fixas por tipo de página | com MRU, 91.907 em vez de 92.882 no nested-loop, mas 30.283 em vez de 12.896 na faixa larga pelo índice |

---
layout: end
---

# Perguntas

---

# Apêndice: Aluno ⋈ Inscrição

<style scoped>
table { font-size: 0.9em; }
</style>

<div class="lead">Blocos transferidos medidos e, entre parênteses, o custo estimado.</div>

<Tabela nome="juncoes-grande-grande" />


---

# Apêndice: Curso ⋈ Aluno

<style scoped>
table { font-size: 0.9em; }
</style>

<div class="lead">Blocos transferidos medidos e, entre parênteses, o custo estimado.</div>

<Tabela nome="juncoes-pequena-grande" />


---

# Apêndice: Curso ⋈ Disciplina

<style scoped>
table { font-size: 0.9em; }
</style>

<div class="lead">Blocos transferidos medidos e, entre parênteses, o custo estimado.</div>

<Tabela nome="juncoes-pequena-pequena" />


---

# Apêndice: seleções

<style scoped>
table { font-size: 0.8em; }
</style>

<div class="lead">Leituras de blocos medidas e, entre parênteses, estimadas.</div>

<Tabela nome="selecoes" />

---

# Apêndice: ocupação

<style scoped>
table { font-size: 0.85em; }
</style>

<div class="lead">Blocos usados pelas estruturas de Aluno.</div>

<Tabela nome="ocupacao" />

---

# Apêndice: estresse (1 de 2)

<style scoped>
table { font-size: 0.85em; }
</style>

<div class="lead">Leituras de blocos em cada versão.</div>

<Tabela nome="estresse" :de="0" :ate="8" />

---

# Apêndice: estresse (2 de 2)

<style scoped>
table { font-size: 0.85em; }
</style>

<div class="lead">Leituras de blocos em cada versão.</div>

<Tabela nome="estresse" :de="8" />

<div class="legend">

"Falhou": a versão de antes levantou erro; "incorreto": o resultado diferiu do da mesma consulta no SQLite.

</div>
