# Catálogo no disco simulado

O mini catálogo é um arquivo próprio da área `CATALOG` do buffer pool. Cada versão da configuração física de uma tabela é um registro de slotted page com o esquema, a organização primária, seus campos e parâmetros, além dos índices secundários. A serialização usa JSON UTF-8 para manter o formato fácil de inspecionar e explicar.

As alterações do catálogo acontecem na montagem da configuração, fora das medições. Uma atualização acrescenta uma nova versão da entrada, e a leitura usa a última versão encontrada. Como a bancada cria poucos metadados por configuração, isso evita uma rotina especial de atualização de tamanho variável sem afetar as operações medidas.

Todas as páginas do catálogo são pedidas ao `BufferPool`, com a área `CATALOG` definida como padrão do arquivo. Assim a leitura inicial conta como falta física e as leituras seguintes podem aproveitar a retenção da área de catálogo entre medições.

## Opções consideradas

- Um arquivo JSON comum seria menor e mais simples, mas escaparia do buffer pool e deixaria o custo do catálogo fora dos mesmos contadores usados pelas demais estruturas.
- Um esquema relacional interno para os metadados evitaria JSON, mas criaria várias tabelas de sistema e relacionamentos que a bancada não precisa.
- Atualizar a entrada no mesmo slot exigiria tratar crescimento do registro e realocação entre páginas. Como as mudanças ocorrem apenas na montagem, versões anexadas mantêm a implementação menor.
