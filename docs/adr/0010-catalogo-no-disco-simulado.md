# Catálogo no disco simulado

O mini catálogo é um arquivo próprio da área `CATALOG` do buffer pool. A configuração física de cada tabela é um registro de slotted page com o esquema, a organização primária, seus campos e parâmetros, além dos índices secundários. A serialização usa JSON UTF-8 para manter o formato fácil de inspecionar e explicar. Cada campo do esquema é uma lista na ordem de `Field` (nome, tipo, tamanho, nullable, máximo de itens), sem repetir os nomes das chaves: assim as sete tabelas da base ocupam 2,8 KB em vez de 6,6 KB e cabem em um bloco de 4 KB.

As alterações do catálogo acontecem na montagem da configuração, fora das medições. Uma atualização remove a entrada anterior da tabela e insere a nova, então o catálogo tem uma entrada por tabela e o tamanho da configuração, por mais vezes que a bancada a altere.

Todas as páginas do catálogo são pedidas ao `BufferPool`, com a área `CATALOG` definida como padrão do arquivo. A área tem 2 frames e é mantida entre as medições. O cabeçalho do arquivo fica com o arquivo aberto, fora dos frames: o catálogo ocupa um bloco, e o segundo frame é folga para ele crescer até dois sem faltas no meio de uma medição. Com o catálogo inteiro em um bloco, a primeira leitura conta como falta física e as consultas seguintes, mesmo no meio de uma medição, são acertos, sem leituras que as fórmulas de custo não preveem.

## Opções consideradas

- **Arquivo JSON comum**: seria menor e mais simples, mas escaparia do buffer pool e deixaria o custo do catálogo fora dos mesmos contadores usados pelas demais estruturas.
- **Esquema relacional interno para os metadados**: evitaria JSON, mas criaria várias tabelas de sistema e relacionamentos que a bancada não precisa.
- **Versões anexadas**: cada atualização acrescentaria uma nova entrada no fim do arquivo, e a leitura usaria a última. O arquivo cresceria a cada mudança, inclusive a cada atualização do número de registros, e cada consulta leria o arquivo inteiro. Com as sete tabelas, uma atualização do número de registros de cada uma e os nomes das chaves em cada campo, eram 4 blocos, e com 2 frames na área cada consulta custava 4 faltas.
- **Campos do esquema como objetos JSON com nome em cada valor**: um pouco mais legíveis a olho, mas com o dobro do tamanho; as sete tabelas ocupariam 2 blocos e gastariam a folga da área.
