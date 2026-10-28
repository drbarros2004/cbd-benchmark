# Proposta do Trabalho — Bancada de Teste para Avaliação de Desempenho de Operações Relacionais

O trabalho consiste em construir, com auxílio de IA, uma bancada de teste para avaliação do desempenho do processamento de operações relacionais. A bancada deve fornecer os dados que permitam fazer uma análise comparativa entre as diversas possibilidades de configurações do Gerente de Armazenamento (blocagem, organização primária dos arquivos de dados, utilização de índices, ou métodos de acesso primários e secundários, e configuração da gerência do buffer pool), para o processamento de cargas de trabalho típicas de sistemas de banco de dados relacionais. As medidas a serem obtidas com a bancada de teste se referem, principalmente, ao número de blocos transferidos entre memória secundária e buffer pool.

Em resumo, a pergunta a ser respondida neste trabalho é:

> **Quais as configurações do SBD são as mais adequadas para realizar o processamento eficiente de uma dada carga de trabalho para uma determinada base de dados?**

---

## 1. Arquitetura sugerida

Sugerimos o desenvolvimento da bancada de teste em quatro camadas, cada uma servindo-se apenas da interface da camada imediatamente inferior, como descrito a seguir.

1. **Bancada de Teste (orquestrador):** carrega (ou gera) a base de dados de teste, instancia cada configuração a ser avaliada, aciona a execução da lista de operações a serem testadas, configura e coleta os indicadores, e registra os resultados em formato tabular (CSV, por exemplo).
2. **Mini Monitor de Execução:** biblioteca de primitivas de avaliação, uma por algoritmo de operação relacional, invocadas com o caminho de acesso escolhido explicitamente pelo experimento. Não há processador de SQL, otimizador nem geração de plano de execução (avaliação); os algoritmos são justamente o objeto da comparação para uma dada base de dados.
3. **Gerente de Armazenamento:** oferece as estruturas e controles para a configuração das organizações primárias dos arquivos de dados e métodos de acesso auxiliares. Mantém um mini catálogo (dicionário de dados) com o esquema de cada tabela, sua organização e seus índices e demais parâmetros necessários à execução das operações e sua avaliação de desempenho.
4. **Gerente de Arquivos e Gerente de Buffer Pool:** o primeiro realiza as transferências de blocos com o disco simulado; o segundo é o caminho pelo qual as camadas superiores obtêm páginas em memória.

Para que as contagens sejam comparáveis entre configurações, recomenda-se que **nenhuma camada acima do Gerente de Buffer Pool acesse blocos da memória secundária diretamente**.

---

## 2. Gerente de Arquivos e Gerente de Buffer Pool

### 2.1 Gerente de Arquivos

O disco pode ser simulado por arquivos do sistema operacional divididos em blocos de tamanho fixo. Para este módulo, deve-se decidir o que se vai permitir especificar quanto:

- ao tamanho do bloco e a técnica de sua alocação nos arquivos (contígua, encadeada, por extents ou indexada);
- à estrutura do cabeçalho do arquivo (descritor);
- à gerência de blocos livres;
- aos contadores de leituras e gravações físicas, por arquivo e globais, distinguindo, se conveniente, acessos sequenciais de acessos aleatórios (seeks).

### 2.2 Gerente de Buffer Pool

Ao menos, o tamanho e a organização do buffer pool devem ser parâmetros configuráveis no trabalho, ou seja, o número total de páginas (e quantos blocos por página) e sua repartição em áreas (área de dados, área de índices, área de metadados e catálogo, área de trabalho reservada às operações de ordenação e junção etc.), e se são fixas, autoajustáveis (dado limite) ou compartilhadas.

Recomenda-se testar as configurações da gerência do buffer pool mencionadas nos livros-texto e outras que o grupo julgar convenientes. Assim, para este módulo, deve-se decidir o que se vai permitir configurar quanto:

- às políticas de substituição de página: LRU, MRU, FIFO e Clock (segunda chance);
- ao emprego de *toss-immediate*;
- blocos fixados (*pinned blocks*) e gravação forçada (*forced output*);
- substituição com prioridade ou retenção preferencial de páginas de índice e de catálogo;
- repartição do pool por tipo de página ou por operação, e leitura antecipada (*prefetching*) de blocos.

**Métricas do buffer a registrar:** requisições, acertos, faltas, taxa de acerto, gravações de páginas atualizadas (*dirty pages*) na expulsão e gravações forçadas.

---

## 3. Organizações primárias dos arquivos de dados

Para este módulo, recomenda-se que cada organização ofereça as operações de arquivo:

- **registro a registro:** `Open`, `Reset`, `Find`, `FindNext`, `Read`, `Insert`, `Delete`, `Close` e `Scan`;
- **de conjunto a conjunto:** `FindAll`, `FindOrdered`, `Reorganize` (quando pertinente).

Sugerimos a seguir uma lista de decisões que o grupo deve tomar quanto a cada parâmetro de configuração que fará, ou não, parte do trabalho.

### 3.1 Quanto ao formato dos registros e layout dos blocos

- Tratamento dos registros de tamanho fixo e de tamanho variável: organização dos campos de tamanho fixo e de tamanho variável dentro do registro de dados, tratamento dos campos comuns, campos opcionais, campos multivalorados (*repeating field*), campos estruturados, campos derivados e uso de *null bitmap*.
- Alocação dos registros de dados de tamanho fixo e variável no bloco.
- Tratamento dos registros deletados no bloco e uso de página com slots (*slotted page*).
- Blocagem não estendida (*unspanned*) e estendida (*spanned*).
- Gerência de campos objetos grandes (BLOB, CLOB).
- Tamanho do bloco de registros e fator de blocagem: sugere-se testar pelo menos três tamanhos de bloco: pequenos (típicos de bases relacionais normalizadas), médios (típicos de bases relacionais não normalizadas) e grandes, que contenham, por exemplo, imagens e outros objetos grandes.

### 3.2 Quanto à organização do arquivo de dados em heap files (não ordenado)

- Como será a gerência da lista de registros deletados: uso de mapa de espaços livres (*free-space map*), uso de lista de registros livres (*free list*).
- Configuração do critério para realizar a compactação dos espaços livres.

### 3.3 Quanto à organização do arquivo de dados ordenado (sequencial)

- Ordenação por campo único ou grupo de campos.
- Deleção de registros: por marcação, ou por gerência de espaços livres nos blocos.
- Uso de arquivo de extensão para tratar novas inserções, resolvendo deleções de registros.
- Reorganização periódica: critérios e processamento.

### 3.4 Para organização do arquivo em B+ tree

- Chave de ordenação por campo único ou grupo de campos.
- Estrutura do nó interno e do nó folha, tamanho do bloco e *fan-out*.
- Taxa de ocupação mínima dos nós para divisão, redistribuição e fusão.
- Carga em massa (*bulk loading*) ou inserção registro a registro.

### 3.5 Para organização do arquivo por Hash Externo

- Hash externo estático e/ou dinâmico (extensível ou linear).
- Estrutura dos buckets.
- Configuração da função de hashing (distribuição uniforme e randômica) a ser usada (divisão, dobramento, seleção de dígitos, preservação de ordem etc.) e, para o caso de uso de sequência de funções de hashing, qual a política de geração da i-ésima função de hash.
- Política de tratamento de colisão (*bucket overflow*), e tratamento do desbalanceamento (*skew*) e do controle do fator de carga.

Outras organizações descritas nos livros-texto, como o arquivo de agrupamento multitabela e o particionamento de tabelas, podem ser incluídas.

> Os livros-texto apresentam fórmulas de custo para cada organização e operação. Elas podem ser usadas para validar as medidas obtidas e constituem um bom parâmetro de validação dos códigos desenvolvidos pela IA.

---

## 4. Índices (métodos de acesso)

### 4.1 Terminologia

Os dois livros-texto empregam termos distintos para conceitos coincidentes, e o mesmo termo para conceitos distintos. Adotam-se, neste trabalho, as definições a seguir, sendo *F* um arquivo de registros e *A* um campo de *F*.

- **Campo de ordenação** (*campo de indexação* em Elmasri & Navathe e *chave de busca* em Silberschatz, Korth & Sudarshan): campo único, ou conjunto de campos, cujos valores combinados determinam a ordenação dos registros em *F* (organização primária). Quando é também chave, denomina-se **chave de ordenação**. Em índices, designam o atributo, ou a lista de atributos, sobre o qual um índice é construído, não necessariamente uma chave da relação.
- **Índice primário** (Elmasri & Navathe): índice sobre a organização primária do arquivo de dados.
- **Índice de agrupamento** (Elmasri & Navathe): índice ordenado sobre um campo de ordenação não chave, com uma entrada por valor distinto, cujo ponteiro designa o primeiro bloco que contém o valor.
- **Índice de agrupamento (*clustering*) ou primário** (Silberschatz, Korth & Sudarshan): todo índice cuja chave de busca define a ordem sequencial do arquivo. Abrange, portanto, o índice primário e o índice de agrupamento de Elmasri & Navathe, seja a chave de busca chave da relação ou não.
- **Índice secundário ou de não agrupamento** (ambos os livros): índice cuja chave de busca não determina a ordem física de *F*. É denso; sobre campo não chave, exige entradas com múltiplos ponteiros ou um nível de indireção (blocos de ponteiros de registro).
- **Índice sobre a chave primária (PK):** índice, de qualquer tipo, cuja chave de busca é a chave primária da relação. Distingue-se do índice primário: só coincide com ele quando *F* está organizado pela PK; em heap ou hash por outro campo, é secundário. O uso de “índice primário” com esse sentido, comum em SGBDs comerciais, é aqui evitado.
- **Índice denso:** possui uma entrada para cada valor da chave de busca presente em *F* (e, para chave, para cada registro). **Índice esparso:** possui entradas apenas para alguns valores, tipicamente um por bloco.
- **Índice multinível:** índice cujo primeiro nível é ele próprio indexado por um índice esparso, recursivamente, até um nível de um único bloco; seu *fan-out* é o fator de blocagem das entradas.
- **Índice composto (multichave):** índice cuja chave de busca é uma lista de atributos, sob ordem lexicográfica ou outra estrutura multidimensional.
- **Índice de cobertura:** índice que armazena, além da chave de busca, atributos adicionais que permitem responder a uma consulta sem acesso ao arquivo de dados.

Um arquivo admite **no máximo um** índice primário ou de agrupamento e um número arbitrário de índices secundários.

### 4.2 Métodos de acesso que podem ser contemplados

| Método de acesso | Variantes | Papéis |
|---|---|---|
| Índice ordenado | nível único; multinível estático (ISAM) | primário, de agrupamento, secundário |
| Árvore balanceada | B+ tree | primário, de agrupamento, secundário |
| Hash | estático e dinâmico | secundário |
| Bitmap | em campo único e em vários campos; comprimido; bitmap de existência (NOT NULL); bitmaps nas folhas de B+ tree | secundário |
| Multichave | índice composto ordenado; hash particionado; grid file | secundário |

### 4.3 Configuração da Bancada de Testes

As combinações a serem testadas devem ser especificadas pelo grupo e podem variar segundo as seguintes dimensões:

1. **Configuração da gerência do buffer pool:** política, tamanho e composição das áreas.
2. **Blocagem:** tamanho do bloco (pequeno, médio, grande) × tamanho do registro (pequeno, médio, grande) × *spanned* ou *unspanned*.
3. **Organização primária:** heap, ordenado, B+ tree, hash estático, hash dinâmico.
4. **Índice primário ou de agrupamento:** presente ou ausente.
5. **Índice sobre a PK:** ausente, ordenado, B+ tree ou hash.
6. **Índices secundários em campo não chave:** ausente; em campo de alta cardinalidade; em campo de baixa cardinalidade.
7. **Método de acesso multichave:** índice composto, grid file, hash particionado ou combinação de bitmaps (AND, OR, NOT) sobre os campos envolvidos na operação.

Exemplo de combinações, cada uma avaliada sob as configurações de buffer pool e de blocagem escolhidas:

| Id | Combinação |
|---|---|
| K1 | heap, sem índices (linha de base) |
| K2 | heap com índice B+ tree sobre a PK |
| K3 | heap com índice hash sobre a PK |
| K4 | heap com índice sobre a PK e índice secundário B+ tree em campo de alta cardinalidade |
| K5 | heap com índice sobre a PK e bitmap em campo de baixa cardinalidade |
| K6 | heap com bitmaps em dois ou mais campos de baixa cardinalidade, para consultas multichave |
| K7 | ordenado pela PK, sem índice (busca binária) |
| K8 | ordenado pela PK com índice primário de nível único e multinível |
| K9 | ordenado pela PK com índice primário e secundários em campos de alta e de baixa cardinalidade |
| K10 | ordenado por campo não chave com índice de agrupamento e índice secundário sobre a PK |
| K11 | B+ tree pela PK, sem índices secundários |
| K12 | B+ tree pela PK com índices secundários apontando pela chave lógica |
| K13 | hash (estático ou dinâmico) pela PK, com e sem B+ tree secundária sobre a PK para buscas por faixa |
| K14 | hash pela PK com índices secundários e bitmaps |
| K15 | qualquer das anteriores com índice composto ou grid file sobre um campo de alta e outro de baixa cardinalidade |

---

## 5. Operações relacionais

A **junção** é a operação que melhor discrimina o desempenho de uma configuração, pois exercita simultaneamente a organização primária, os índices disponíveis e a gerência do buffer pool. Deve, por isso, ocupar o centro da avaliação; as demais operações entram em segundo plano.

Sugere-se que cada primitiva do Mini Monitor seja nomeada pela operação e pelo algoritmo (por exemplo, `join_block_nested_loop`, `semijoin_hash`) e que adote a interface de iterador `open` / `next` / `close`, contando à parte as gravações de resultados materializados.

### 5.1 Junção

**Algoritmos recomendados pelos livros-texto:**

- Nested-loop registro a registro e nested-loop em blocos.
- Indexed nested-loop, com índice ordenado, B+ tree ou hash sobre o atributo de junção da relação interna.
- Sort-merge join, com e sem ordenação prévia, e merge-join híbrido com índice secundário.
- Hash join particionado e hybrid hash join, incluindo o tratamento de transbordamento de partições.

**Tipos de junção a serem avaliados:**

- Equijoin e Natural Join.
- Theta Join (condições de desigualdade e conjuntivas).
- Outer join: LEFT, RIGHT e FULL OUTER JOIN.
- Junções múltiplas (três ou mais relações), comparando ordens de junção e *pipelining*.
- Semijunção e antijunção que ocorrem em avaliação de subconsultas aninhadas utilizando os operadores `EXISTS`, `ANY` (`SOME`), `ALL` e `IN`.

**Situações a explorar:**

- troca dos papéis de relação externa e interna;
- relação menor que cabe inteiramente na área de buffer reservada;
- ambas as relações maiores que essa área;
- variações da seletividade do predicado da junção;
- atributo de junção que coincide ou não com o campo de ordenação ou de hashing.

### 5.2 Demais operações

- **Manutenção:** inserção de um registro, inserção em massa e remoção por PK e por critério, com o custo de manter cada índice; `UPDATE` pode ser tratado como remoção seguida de inserção.
- **Seleção:** igualdade na PK, em lista de chaves (`IN`), em faixa de valores (`<`, `<=`, `>`, `>=`), igualdade/desigualdade em campo não chave, condições conjuntivas e disjuntivas; predicado `NOT NULL`.
- **Projeção e eliminação de duplicatas:** por ordenação e por hashing.
- **Ordenação externa:** sort-merge com número variável de quadros e leitura ordenada pelo caminho de acesso.
- **Operações de conjunto:** `UNION`, `INTERSECT` e `EXCEPT`, por ordenação e por hashing.
- **Agrupamento e agregação:** com e sem `GROUP BY`, por ordenação e por hashing, com agregação em tempo real e respostas apenas pelo índice.

Recomenda-se verificar o resultado de cada primitiva contra uma implementação de referência (por exemplo, a mesma consulta no SQLite ou no PostgreSQL sobre os mesmos dados).

---

## 6. Metodologia de avaliação

Sugere-se que cada experimento varie **um fator por vez** em torno de uma configuração-base declarada, e que cada medição seja repetida até que a variação entre repetições fique abaixo de 5%, com no mínimo três repetições.

### 6.1 Indicadores

1. **Ocupação de memória secundária:** total de blocos do arquivo de dados (incluindo extensão e overflow) e de cada estrutura auxiliar (níveis de índice, diretório, bitmaps, matriz do grid file), antes e depois das cargas de manutenção.
2. **Acessos a blocos por operação:** leituras físicas, gravações físicas, requisições ao buffer pool, acertos e taxa de acerto e, se o grupo modelar, número de seeks. O tempo de relógio pode ser registrado, mas não substitui a contagem.
3. **Custo estimado × medido:** para cada operação, o valor da fórmula correspondente dos livros-texto, calculado com os parâmetros reais, ao lado do valor medido, com explicação das diferenças.

### 6.2 Fatores a variar

| Fator | Níveis sugeridos |
|---|---|
| Configuração da gerência do buffer pool | políticas e composições da seção 2.2 |
| Tamanho do buffer pool | do mínimo aceito pelo algoritmo até um valor que comporte a menor relação inteira |
| Blocagem | três tamanhos de bloco × três tamanhos de registro, *spanned* e *unspanned* |
| Organização primária | heap fixo, heap variável, ordenado, B+ tree, hash estático, hash dinâmico |
| Índices | combinações da seção 4.3 |
| Tamanho das tabelas | pequenas (cabem na área de buffer reservada), médias e grandes (não cabem na área de buffer reservada) |
| Seletividade (tamanho da resposta) | cerca de 0,1%, 1%, 10% e 50% dos registros |
| Distribuição de valores | uniforme e assimétrica (por exemplo, Zipf) nos campos de baixa cardinalidade |
| Estado do arquivo | recém-carregado × após carga de inserções e remoções, antes da reorganização |

### 6.3 Matriz de experimentos

Sugere-se cobrir **todas as junções da seção 5.1 em todas as organizações primárias**, com e sem o índice pertinente, sob todas as configurações da gerência do buffer pool avaliadas, para as tabelas grandes. As demais operações e fatores podem ser estudados em um subconjunto representativo, escolhido e justificado pelo grupo.

### 6.4 Base de dados

Sugere-se o esquema de uma universidade, comentado no livro e em sala de aula, contendo entidades como:

- **Aluno** (CPF, nome, data de nascimento, sexo, endereço, lista de e-mails, curso, coeficiente de rendimento – CR etc.)
- **Curso** (código, nome, escola ou faculdade, carga horária total, professor coordenador, e-mail, endereço da secretaria, lista de telefones etc.)
- **Disciplina** (código, nome, ementa, carga horária, lista de pré-requisitos)
- **Turma** (número, semestre e ano, horário, sala, professor)
- **Inscrição_Aluno_Turma** (CPF do aluno, número da turma, frequência, média final)

As chaves estrangeiras, os atributos adicionais e os volumes de cada tabela ficam a critério do grupo. O esquema oferece naturalmente tabelas pequenas (Curso), médias (Disciplina, Turma) e grandes (Aluno, Inscrição_Aluno_Turma); campos de alta (CPF, nome) e de baixa cardinalidade (sexo, curso); atributos multivalorados e textos longos para registros variáveis; e, com a inclusão de atributos como a foto do aluno, registros grandes. Para as operações de conjunto, podem ser usados pares de tabelas compatíveis com interseção controlada (por exemplo, inscrições de dois semestres).

---

## 7. Uso de IA, entrega e avaliação

O código deve ser desenvolvido no ambiente do grupo com geração assistida por IA. A autoria do grupo é avaliada pela capacidade de **encontrar, explicar e corrigir os defeitos do código gerado**, e não pelo volume de código.

### 7.1 Pontos de atenção para o Code Review

Erros que costumam aparecer em código gerado para este tema e que o grupo deve procurar ativamente:

- leitura de blocos fora do Gerente de Buffer Pool (contagem subestimada);
- pin sem unpin correspondente, ou página alterada sem ligar o *dirty bit*;
- busca binária sobre registros em vez de sobre blocos;
- B+ tree que não mantém a ocupação mínima, não encadeia as folhas ou não propaga divisões até a raiz;
- hash que ignora a cadeia de overflow na busca ou na remoção;
- bitmap NOT sem interseção com o bitmap de existência;
- ordenação externa que carrega o arquivo inteiro na memória;
- junções e operações de conjunto que usam estruturas da linguagem (listas, dicionários) maiores que a área de buffer reservada;
- deslocamentos e tamanhos de campos variáveis acessados fora da faixa do bloco.

### 7.2 Produtos a entregar

1. **Repositório** (GitHub Classroom ou GitLab CI) com todo o código, scripts de geração da base e de execução da bancada de teste, e os arquivos de resultados.
2. **Relatório técnico** com:
   1. todas as opções adotadas no projeto: tamanhos de bloco, blocagem, descrição da base, dos campos e das chaves, estruturas dos arquivos e dos cabeçalhos, campos de ordenação, funções de hash, ordem das árvores, configurações da gerência do buffer pool e demais escolhas do grupo;
   2. tabelas e gráficos com os indicadores medidos ao lado dos custos estimados;
   3. **conclusão:** seção de análise dos resultados, comparando os resultados de todos os testes, e a lista de recomendações de configuração física do SBD conforme a carga de trabalho, contendo recomendação sobre qual organização primária, quais índices e qual configuração da gerência do buffer pool adotar em quais casos.
3. **Relatório de IA**, contendo:
   1. log dos prompts utilizados e o código bruto gerado pela IA;
   2. Code Review do código da IA, identificando onde foi gerado código ineficiente ou errado, falhas de eficiência, complexidade de algoritmo, vazamentos de memória, acessos fora da faixa etc.;
   3. bateria de testes efetuados em busca de problemas, incluindo testes de estresse;
   4. **Análise Crítica e Post-Mortem de IA** — principal critério de avaliação da autoria, contendo:
      1. arquivo `POST_MORTEM.md` na raiz do repositório;
      2. **Code Review crítico:** os prompts-chave e os fragmentos de código brutos devolvidos pela IA, antes de qualquer modificação manual;
      3. **Justificativa de refatoração:** as alterações feitas para atender aos requisitos de desempenho, correção e estresse;
      4. **Evidência de testes:** relatório dos testes de estresse mostrando que o código refatorado supera o código ingênuo gerado inicialmente.

### 7.3 Postagem dos resultados

- Os relatórios em PDF devem conter folha de rosto com os nomes completos e o DRE de todos os integrantes.
- Os produtos são postados no AVA@UFRJ por apenas um integrante do grupo; os demais postam apenas a folha de rosto em PDF. O aluno que não postar nada, mesmo estando no grupo, terá a nota reduzida, podendo ser zero.
- Cada grupo fará uma apresentação oral do trabalho em sala de aula, sendo necessária também a postagem dos slides como resultado no AVA@UFRJ.
- Em caso de indisponibilidade do AVA@UFRJ no dia do prazo, será considerado entregue o trabalho (PDF e slides) enviado dentro do prazo para milton@matematica.ufrj.br.
