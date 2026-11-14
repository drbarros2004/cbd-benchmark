# Catálogo no disco simulado

O mini catálogo é um arquivo próprio da área `CATALOG` do buffer pool. A configuração física de cada tabela é um registro de slotted page com o esquema, a organização primária, seus campos e parâmetros, além dos índices secundários. A serialização usa JSON UTF-8 para manter o formato fácil de inspecionar e explicar.

As alterações do catálogo acontecem na montagem da configuração, fora das medições. Uma atualização remove a entrada anterior da tabela e insere a nova, então o catálogo tem uma entrada por tabela e o tamanho da configuração, por mais vezes que a bancada a altere.

Todas as páginas do catálogo são pedidas ao `BufferPool`, com a área `CATALOG` definida como padrão do arquivo. Assim a leitura inicial conta como falta física e as leituras seguintes podem aproveitar a retenção da área de catálogo entre medições.

## Opções consideradas

- **Arquivo JSON comum**: seria menor e mais simples, mas escaparia do buffer pool e deixaria o custo do catálogo fora dos mesmos contadores usados pelas demais estruturas.
- **Esquema relacional interno para os metadados**: evitaria JSON, mas criaria várias tabelas de sistema e relacionamentos que a bancada não precisa.
- **Versões anexadas**: cada atualização acrescentaria uma nova entrada no fim do arquivo, e a leitura usaria a última. O arquivo cresceria a cada mudança, inclusive a cada atualização do número de registros, e cada consulta leria o arquivo inteiro. Com as sete tabelas, uma atualização do número de registros de cada uma e os nomes das chaves em cada campo, eram 4 blocos, e com 2 frames na área cada consulta custava 4 faltas.
