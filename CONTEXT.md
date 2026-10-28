# Bancada CBD

Bancada que mede o número de blocos transferidos entre o disco simulado e o buffer pool para comparar configurações físicas de um SGBD sob cargas de trabalho relacionais.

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

**Slot**:
Posição de um registro dentro de uma página, registrada no diretório de slots do início da página.

**Ponteiro de registro**:
Par (número do bloco, número do slot) que localiza um registro no arquivo.
_Evitar_: RID, ctid, endereço

**Chave lógica**:
Valor da chave primária usado por um índice secundário no lugar do ponteiro de registro, quando a organização primária move registros entre blocos.

**Registro pequeno**:
Registro de Inscrição: poucos campos, todos de tamanho fixo.

**Registro médio**:
Registro de Aluno sem foto, com campos de tamanho variável e multivalorados.

**Registro grande**:
Registro de Aluno com a foto dentro do registro, maior que a maioria dos blocos.

### Notação de custo

Notação do Silberschatz, usada no código, no relatório e nas fórmulas convertidas do Elmasri.

**n_r**: número de registros da relação *r*.

**b_r**: número de blocos da relação *r*.

**f_r**: fator de blocagem da relação *r*, ou seja, quantos registros cabem em um bloco.
_Evitar_: bfr

**M**: número de frames da área de trabalho.

### Bancada

**Combinação**:
Organização primária com seus índices, como K1 a K15.

**Configuração**:
Combinação avaliada sob uma configuração de buffer pool e uma de blocagem: o conjunto completo sob o qual as operações são executadas.
_Evitar_: cenário, setup

**Experimento**:
Conjunto de medições que varia um único fator em torno de uma configuração-base.
_Evitar_: teste, rodada

**Medição**:
Execução de uma operação sobre uma configuração, que produz um conjunto de indicadores.
_Evitar_: teste, run

**Implementação de referência**:
SQLite carregado com os mesmos dados da bancada, usado para conferir se o resultado de cada primitiva está correto. Não participa das contagens.
_Evitar_: oráculo, gabarito

**Repetição**:
Nova execução de uma mesma medição sobre dados gerados com outra seed. Com a seed fixa, a contagem de blocos é determinística.
_Evitar_: rodada

**Área de trabalho**:
Parte do buffer pool reservada às operações de ordenação e junção.
_Evitar_: memória disponível, buffer de trabalho

**Tabela pequena**:
Tabela cujo número de blocos não passa do número de frames da área de trabalho: cabe inteira nela.

**Tabela média**:
Tabela maior que a área de trabalho, mas com até aproximadamente *M*² blocos: a ordenação externa termina com uma passada de intercalação, e o hash join não precisa de particionamento recursivo.

**Tabela grande**:
Tabela com mais de aproximadamente *M*² blocos.
