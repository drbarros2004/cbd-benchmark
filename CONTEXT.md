# Bancada CBD

Bancada que mede o número de blocos transferidos entre o disco simulado e o buffer pool para comparar configurações físicas de um SGBD em junções e seleções.

## Linguagem

### Armazenamento

**Bloco**:
Unidade de tamanho fixo transferida entre o disco simulado e a memória. Existe no disco.
_Evitar_: página (para o que está no disco), setor

**Página**:
Conteúdo de blocos consecutivos de um arquivo carregado na memória. O número de blocos por página é configurável, e o padrão é um.
_Evitar_: bloco (para o que está na memória), buffer

**Frame**:
Posição do buffer pool que guarda uma página.
_Evitar_: slot (reservado para a posição de um registro dentro da página), buffer

**Acesso sequencial**:
Acesso físico ao bloco imediatamente seguinte ao do acesso físico anterior, no mesmo arquivo. O anterior é o último acesso ao disco como um todo, não só àquele arquivo.

**Seek**:
Qualquer acesso físico que não é sequencial.
_Evitar_: acesso aleatório (como nome do contador)

**Gravação na expulsão**:
Gravação de uma página dirty no disco no momento em que ela é expulsa do buffer pool.

**Gravação forçada**:
Gravação de uma página no disco por pedido explícito, independente de expulsão.
_Evitar_: flush, forced output

**Requisição**:
Pedido de uma página ao buffer pool. Termina em acerto ou em falta.

**Acerto**:
Requisição de uma página que já está no buffer pool.
_Evitar_: hit (fora do código)

**Falta**:
Requisição de uma página que não está no buffer pool e por isso é lida do disco.
_Evitar_: miss (fora do código), page fault

**Área**:
Conjunto fixo de frames do buffer pool: dados, índice, catálogo ou trabalho. Uma página só expulsa outra da mesma área, e cada área tem a sua política de substituição. Cada arquivo tem uma área padrão, e o operador pode pedir outra para o que segura ou cria.
_Evitar_: partição (reservado ao hash join), região

**Slot**:
Posição de um registro dentro de uma página, registrada como um par (posição, tamanho) no array do cabeçalho da página, na estrutura de slotted page do Silberschatz (seção 13.2.2).

**Ponteiro de registro**:
Par (número do bloco, número do slot) que localiza um registro no arquivo.
_Evitar_: RID, ctid, endereço

**Índice lógico**:
Índice secundário que guarda, no lugar do ponteiro de registro, o valor do campo de organização, usado quando a organização primária move registros entre blocos (divisão de folha na B+ tree). O nome é o do Elmasri (seção 17.6.1, p. 638–639).
_Evitar_: chave lógica

**Bucket**:
Bloco endereçado pela função de hash, com sua cadeia de blocos de overflow.

### Organizações e acesso

**Organização primária**:
Estrutura do arquivo de dados que decide em que bloco cada registro fica: heap, B+ tree ou hash estático, as duas últimas sobre um campo UNIQUE ou NOT UNIQUE. São cinco ao todo.
_Evitar_: índice primário (para a estrutura do arquivo)

**Campo de organização**:
Campo cujo valor decide a posição do registro na B+ tree ou no hash. O heap não tem.
_Evitar_: chave de busca, campo de indexação, chave de ordenação (o campo pode ser NOT UNIQUE)

**Índice secundário**:
Estrutura separada do arquivo de dados, sobre um campo que não é o de organização. Sobre campo UNIQUE de um heap, é um hash; sobre campo NOT UNIQUE, é uma B+ tree sem repetição de chave nas folhas: cada valor aparece uma vez, com a lista de ponteiros de registro.

**Acesso direto**:
Acesso sem índice secundário: varredura do heap, ou busca pela própria organização primária na B+ tree e no hash.

**Cenário de acesso**:
O que cada campo do predicado tem: nada, a organização primária ou um índice secundário. A junção tem os cenários a–e e a seleção, a–c, com as letras do enunciado. O enunciado os chama de configurações; o nome cenário é do grupo, porque aqui configuração é o conjunto completo.
_Evitar_: configuração (reservado ao conjunto completo)

### Operações

**Tabela mestre** / **Tabela detalhe**:
Na junção mestre-detalhe, a mestre tem a PK e a detalhe tem a FK que a referencia (Curso e Aluno, Aluno e Inscrição).

**Relação externa** / **Relação interna**:
No nested-loop, a externa é lida uma vez e a interna uma vez por grupo de blocos da externa. No hash join, a interna é a de construção (*build*) e a externa a de sondagem (*probe*).
_Evitar_: tabela da esquerda/direita

**Seletividade**:
Fração dos registros que satisfazem o predicado. Baixa é 1% e alta é 50%, como no enunciado: seletividade alta devolve muitos registros.
_Evitar_: "consulta seletiva" (sugere o sentido inverso)

### Notação de custo

Notação do Silberschatz, usada no código, no relatório e nas fórmulas convertidas do Elmasri.

**n_r**: número de registros da relação *r*.

**b_r**: número de blocos da relação *r*.

**f_r**: fator de blocagem da relação *r*, ou seja, quantos registros cabem em um bloco.
_Evitar_: bfr

**M**: número de frames da área de trabalho.

### Bancada

**Configuração**:
Organização primária e índices de cada tabela, sob uma configuração de buffer pool e um tamanho de bloco: o conjunto completo sob o qual as operações são executadas.
_Evitar_: cenário, setup

**Experimento**:
Conjunto de medições que varia um único fator em torno de uma configuração-base.
_Evitar_: teste, rodada

**Medição**:
Execução de uma operação sobre uma configuração, que produz um conjunto de indicadores. Começa com as áreas de dados, índice e trabalho vazias, e a de catálogo mantida.
_Evitar_: teste, run, pool frio, cache limpo

**Implementação de referência**:
SQLite carregado com os mesmos dados da bancada, usado para conferir se o resultado de cada primitiva está correto. Não participa das contagens.
_Evitar_: oráculo, gabarito

**Repetição**:
Nova execução de uma mesma medição. Com a seed fixa, a contagem de blocos é determinística, e cada medição roda uma vez só, como registra a [errata da proposta](PROPOSTA_ERRATAS.md).
_Evitar_: rodada

**Área de trabalho**:
Parte do buffer pool reservada às operações de ordenação e junção.
_Evitar_: memória disponível, buffer de trabalho

**Tabela pequena**:
Tabela cujo número de blocos não passa do número de frames da área de trabalho: cabe inteira nela. É a "menor" das combinações de tamanho da junção.

**Tabela média**:
Tabela maior que a área de trabalho, mas com até aproximadamente *M*² blocos: a ordenação externa termina com uma passada de intercalação, e o hash join não precisa de particionamento recursivo.

**Tabela grande**:
Tabela com mais de aproximadamente *M*² blocos.
