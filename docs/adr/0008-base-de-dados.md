# Base de dados

Decisões do esquema físico e do gerador da base de teste (`bench/schema.py`, `bench/generate.py`), e da mesma base carregada no SQLite como implementação de referência (`bench/reference.py`). O enunciado sugere o esquema de uma universidade, deixa os volumes e os campos a critério do grupo e cobra três coisas da base: tabelas pequenas, médias e grandes, faixas de seleção que devolvam cerca de 1% e 50% dos registros, e campos de alta e de baixa cardinalidade.

## 1. Tabelas e volumes

A base é um recorte de uma universidade: 10 cursos e os alunos que ingressaram de 2025.1 a 2026.2. A tabela abaixo dá os volumes em `scale` = 1 e o número de blocos estimado com blocos de 4 KB e a área de trabalho de *M* = 16 frames. O tamanho médio do registro foi medido sobre a base gerada, supondo o layout da slotted page com 2 + 2 bytes por campo variável, 2 bytes de contagem por lista e 2 bytes de tamanho por item de texto da lista. A codificação exata é do formato de registro, então o número real de blocos é conferido quando o heap existir.

| Tabela | *n_r* | Bytes por registro | *f_r* | *b_r* | Categoria |
|---|---|---|---|---|---|
| Curso | 10 | 209 | 19 | 1 | pequena |
| Professor | 500 | 120 | 33 | 16 | (fora da matriz) |
| Disciplina | 250 | 126 | 31 | 9 | pequena |
| Turma | 5.000 | 47 | 78 | 65 | média |
| Aluno | 20.000 | 177 | 22 | 910 | grande |
| Detalhes_do_Aluno | 20.000 | 131 | 30 | 667 | grande |
| Inscrição | cerca de 200.000 | 25 | 141 | 1.415 | grande |

O enunciado chama de menor a tabela "que cabe inteiramente na área de buffer reservada". No nested-loop em blocos, a relação externa usa *M* − 2 = 14 frames, porque um vai para a interna e outro para a saída. A definição de tabela pequena continua sendo a do vocabulário do projeto, até *M* = 16 blocos; Disciplina mira cerca de 10 blocos para caber também nos 14 frames da relação externa, com folga. Curso ⋈ Disciplina fica sendo pequena ⋈ pequena, como na consulta de exemplo 5 do enunciado. Turma é a tabela média, e Aluno e Inscrição passam de *M*² = 256 blocos.

Disciplina pequena custa realismo: um curso real tem cerca de 46 disciplinas obrigatórias, e aqui cada curso tem 25, com ementa de até 80 bytes. As engenharias compartilham um ciclo básico de 15 disciplinas, e os cursos de ciências exatas, um de 10; o resto é próprio de cada curso, em ordem de currículo. Por isso a base tem 10 cursos e não 40: com 40, cada curso teria 6 disciplinas.

As 10 inscrições por aluno equivalem a cerca de 2 semestres de 4 ou 5 disciplinas. É por isso que os ingressos vão de 2025.1 a 2026.2: com ingressos desde 2019, um aluno de 2019 com 10 inscrições não faria sentido. Ter veteranos exigiria cerca de 4 vezes mais inscrições, e o nested-loop em blocos de Aluno ⋈ Inscrição compara todo aluno com toda inscrição: são 4·10⁹ comparações, uns 2 minutos em Python, e com 4 vezes mais inscrições seriam uns 9 minutos por medição.

O fator `scale` multiplica Turma, Aluno, Detalhes_do_Aluno e Inscrição. Curso, Professor e Disciplina ficam fixos, para que as tabelas pequenas continuem pequenas. As categorias, as proporções entre turmas e alunos e as seletividades valem em `scale` = 1. Com `scale` pequeno nem toda disciplina tem turma em todo semestre, e os alunos têm menos inscrições; essa escala serve só ao teste de que a mesma seed gera os mesmos dados.

Com o heap implementado e a carga pelo `insert`, a base da seed 1 em `scale` = 1 ocupa 1 bloco em Curso, 9 em Disciplina, 64 em Turma, 896 em Aluno e 1.415 em Inscrição. Assim as categorias previstas acima se confirmam na organização física real: pequena, pequena, média, grande e grande. A bancada carrega os heaps em sequência pelo `appender`, que não volta a um bloco anterior para encaixar um registro pequeno, e Aluno passa a ocupar 907 blocos (`results/ocupacao.csv`); as categorias não mudam.

**Opções consideradas**

- **1.000 disciplinas, com ementa longa**: Disciplina teria cerca de 100 blocos, uma tabela média, e a combinação pequena ⋈ pequena ficaria sem par no esquema.
- **40 cursos com 300 disciplinas**: cada curso teria 7 ou 8 disciplinas, e o aluno não poderia se inscrever só nas do próprio curso.
- **Ingressos desde 2019, com as mesmas 200 mil inscrições**: os alunos antigos teriam poucas inscrições para o tempo de curso.
- **`scale` sobre todas as tabelas**: com `scale` = 2, Curso e Disciplina deixariam de ser pequenas.

## 2. Campos e tipos

Os tipos e seus tamanhos no registro estão em `minidb/storage/schema.py`, porque o catálogo guarda o esquema. O esquema da universidade está em `bench/schema.py`.

| Tipo | Bytes | Uso |
|---|---|---|
| `INT` | 4 | DRE, SIAPE, número da turma, cargas horárias, ano e período |
| `REAL` | 8 | CR, créditos, frequência e média final |
| `DATE` | 4, dias desde 1970 | data de nascimento |
| `CHAR(n)` | *n* | CPF (11), código de curso (10), código de disciplina (6), CEP (8), UF (2), sexo (1) |
| `VARCHAR(n)` | até *n*, em UTF-8 | nomes, endereço, ementa, horário |

Um identificador é texto quando pode ter zero à esquerda, letras ou máscara: CPF e CEP podem começar com zero, e o código de disciplina tem letras (`COS480`). O código de curso tem 10 dígitos, como no SIGA da UFRJ, e não cabe num inteiro de 32 bits. O DRE é `INT`: tem 9 dígitos e sempre começa com 1. Como inteiro, ocupa 4 bytes em vez de 9, o que aumenta o *fan-out* da B+ tree e o fator de blocagem, e a função de hash fica `chave mod N`. Para 9 dígitos sem zero à esquerda, a ordem numérica é a mesma da textual, então a faixa no DRE funciona igual.

Os campos estruturados são achatados em componentes, como no mapeamento do modelo ER para o relacional: o endereço vira logradouro, número, bairro, cidade, UF e CEP (Elmasri, seção 9.1, p. 291; Silberschatz, seção 6.7.2, p. 266). O semestre da turma vira ano e período, como na tabela `section` do esquema universitário do Silberschatz.

Os campos derivados não são armazenados, porque o valor pode ser calculado e uma cópia pode discordar da origem (Silberschatz, seção 6.3, p. 251): a carga horária total da disciplina é a soma das cargas teórica, prática e de extensão. A exceção é o CR, a média das médias finais ponderada pelos créditos. Ele é campo de seleção e de índice, e calculá-lo exigiria uma agregação, que não está entre as operações da bancada. O Elmasri mostra o mesmo caso, um total armazenado e mantido coerente com a origem (seção 26.1, p. 964). Aqui o gerador calcula o CR a partir das médias, e um teste confere que eles batem.

Os campos multivalorados (e-mails, telefones, requisitos) ficam dentro do registro, como lista, e não numa tabela à parte como no mapeamento relacional (Silberschatz, seção 6.7.2, p. 266): o enunciado pede o tratamento de campos multivalorados no formato do registro. Uma lista nunca é nula e pode ser vazia: "sem e-mail" e "e-mail desconhecido" são coisas diferentes, e o null bitmap fica só para os campos escalares opcionais (orientador, nome do pai, nome social, e o CR de um aluno sem nenhuma nota). Cada lista tem um número máximo de itens, para que o tamanho do registro tenha limite conhecido.

O horário da turma é texto (`SEG QUA 08-10`). O Silberschatz o modela como multivalorado composto, cada encontro com dia, início e fim (seção 6.2, p. 262), mas nenhuma operação da bancada lê o horário, e uma lista de compostos exigiria um tipo a mais no formato de registro.

Os nomes de coluna são únicos por conceito (`cod_curso`, `nome_curso`, `nome_disciplina`…). Assim um `NATURAL JOIN` entre duas tabelas da matriz junta só pela PK e pela FK, e a consulta de referência é literalmente a do enunciado.

A tabela Professor não está no esquema do enunciado, que deixa o grupo criar outras. Ela torna coordenador, professor e orientador chaves estrangeiras de verdade. Não entra em nenhuma junção da matriz.

**Opções consideradas**

- **DRE como `CHAR(9)`**: identificador sem conta, como o CPF, mas 5 bytes maior em cada registro e em cada entrada de índice, sem zero à esquerda que o justifique.
- **Endereço como um tipo estruturado no registro**: o formato de registro precisaria de campos aninhados, sem operação que os use.
- **CR calculado na consulta**: exigiria agregação, fora das operações da bancada, e a seleção por faixa no CR não teria índice.
- **CR gerado independente das médias**: atinge as seletividades, mas a base teria alunos com CR 9 e todas as notas baixas.
- **Horário numa tabela própria**: o modelo do livro, com uma tabela que nenhuma operação lê.
- **Sem tabela Professor, com um conjunto de matrículas**: funciona igual nas medições, mas as três referências a professor não seriam chaves estrangeiras.

## 3. Distribuições e coerência

Os valores usados nos predicados têm distribuição escolhida para as seletividades do enunciado:

- **CR**: cada aluno tem uma aptidão sorteada de uma normal com média 5 e desvio 1,7. Cada média final é a aptidão mais um ruído normal de desvio 1, limitada a [0, 10], e o CR é a média ponderada, com duas casas. `CR < 5` devolve cerca de 50% dos alunos, por simetria, e `CR > 9` cerca de 1%, porque 9 fica 2,35 desvios acima da média. O CR tem cerca de 950 valores distintos em 20 mil alunos: é um campo NOT UNIQUE. A aptidão garante o 1%: se cada média fosse sorteada de forma independente, o CR de 10 médias teria desvio 1,7 / √10 ≈ 0,54, e quase nenhum aluno passaria de 9. Duas casas, e não uma, evitam que cerca de 2% dos alunos tenham CR exatamente 5,0 e fiquem fora de `CR < 5`.
- **DRE**: `1`, o ano de ingresso com 2 dígitos e 6 dígitos sorteados sem repetição no ano. Com ingressos uniformes nos quatro semestres, `DRE < 126000000`, ou seja, ingresso em 2025, devolve cerca de 50%. Como os 6 dígitos finais são uniformes, `DRE < 125020000` pega 2% dos ingressantes de 2025, que são metade dos alunos, e devolve cerca de 1%. Os dois limiares são fixos, como os do CR, e valem para qualquer seed.

Com a seed 1, as frações são 0,96% e 50,3% no CR, e 1,0% e 49,9% no DRE. Nas seeds de 2 a 6, `CR > 9` fica entre 0,8% e 1,1%, um pouco abaixo de 1% na média: o limite de 10 nas médias puxa para baixo o CR dos alunos de aptidão mais alta.

Os campos de baixa cardinalidade (sexo, com 2 valores, e curso, com 10) e de alta cardinalidade (CPF, DRE, nome) estão em Aluno, como o enunciado sugere.

O gerador mantém a base coerente onde isso é barato. O aluno só se inscreve em turmas de disciplinas do próprio curso, a partir do semestre de ingresso, em até 4 disciplinas diferentes por semestre. O orientador e o professor da turma são da unidade do curso. Os requisitos de uma disciplina são disciplinas do mesmo curso com período recomendado menor. O aluno não repete disciplina. Cada disciplina tem turmas em cada semestre na proporção dos alunos que já ingressaram, e as turmas ficam entre 19 e 62 alunos. O gerador não garante que o aluno cursou os requisitos nem que a turma respeita um limite de vagas: isso pediria simular o histórico de cada aluno semestre a semestre, e nenhuma medição depende disso.

A ordem das linhas de cada tabela é embaralhada. O heap é carregado na ordem do gerador, e um heap ordenado por DRE sem querer não seria o heap das fórmulas de custo.

Faker pt_BR e `random.Random`, ambos com a seed da geração, produzem os nomes, os endereços e os sorteios. A mesma seed gera os mesmos dados, desde que a versão do Faker seja a travada no `uv.lock`.

## 4. Campo de cada papel

As organizações primárias e os índices de cada medição são montados pela bancada. A base oferece um campo para cada papel:

| Papel | Campo |
|---|---|
| PK da tabela mestre (UNIQUE) | `Curso.cod_curso`, `Aluno.dre` |
| FK da tabela detalhe (NOT UNIQUE) | `Disciplina.cod_curso`, `Aluno.cod_curso`, `Inscricao.dre` |
| Seleção por igualdade e por faixa em campo UNIQUE | `Aluno.dre` |
| Seleção por faixa em campo NOT UNIQUE | `Aluno.cr` |
| Equijoin em campo UNIQUE | `Aluno.cpf` e `Detalhes_do_Aluno.cpf` |
| Equijoin em campo NOT UNIQUE (opcional) | `Turma.siape_professor` e `Aluno.siape_orientador` |

`Aluno.cod_curso` tem só 10 valores. Num hash estático NOT UNIQUE sobre ele, cada valor ocupa um bucket com cerca de 910 / 10 ≈ 91 blocos de cadeia de overflow, enquanto a B+ tree sobre o mesmo campo não tem esse problema. É o desbalanceamento (*skew*) que o enunciado pede para tratar no hash, e o resultado entra na comparação entre as duas realizações do cenário.

## 5. Implementação de referência

A mesma base é carregada no SQLite, que confere o resultado de cada primitiva. O `CREATE TABLE` é gerado do esquema em Python, que é a única fonte, com chaves primárias, UNIQUE e estrangeiras declaradas. As listas viram texto JSON, e as datas, texto ISO. Assim uma tupla devolvida pela bancada, convertida pela mesma função usada na carga, se compara direto com a tupla do SQLite.

Para ler a base sem rodar código, `python -m bench.export` grava um CSV por tabela, com os valores como o SQLite os guarda, e o arquivo SQLite, que abre num visualizador como o DB Browser for SQLite. A fonte continua sendo o gerador, mas os CSVs da seed 1 ficam versionados em `base/`: uma mudança neles marca no histórico que os experimentos medidos antes precisam ser refeitos, e um teste falha se o gerador mudar sem que a base seja exportada de novo. O arquivo SQLite não é versionado, porque é binário e sai dos mesmos dados.

**Opções consideradas**

- **Esquema num arquivo `.sql`**: a bancada não tem processador de SQL, então o esquema em Python teria de existir de qualquer forma, e as duas cópias poderiam divergir.
- **Listas numa tabela à parte no SQLite**: é o mapeamento relacional clássico, mas cada conferência precisaria de uma junção a mais para remontar a lista.
- **Comparar só as chaves do resultado**: dispensa as listas no SQLite, mas não pega um campo trocado pela primitiva, por exemplo uma junção que copia o e-mail do aluno errado.
