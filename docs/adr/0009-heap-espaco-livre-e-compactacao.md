# Heap com mapa de espaço livre e compactação imediata

O heap mantém em memória um mapa `bloco -> bytes disponíveis para a próxima inserção`. O mapa é atualizado a cada inserção e remoção e reconstruído ao abrir o arquivo lendo as slotted pages pelo `BufferPool`. A montagem da configuração acontece fora das medições, então essa reconstrução não entra no custo das operações comparadas. Durante uma medição, a bancada esvazia a área de dados antes de executar a primitiva.

Uma remoção marca o slot como livre e compacta imediatamente os registros vivos para o fim do bloco. Os números dos slots não mudam, portanto os ponteiros de registro dos registros restantes continuam válidos. Uma inserção reaproveita primeiro um slot removido e procura no mapa o primeiro bloco com espaço suficiente. Só aloca um bloco novo quando nenhum bloco existente comporta o registro.

## Opções consideradas

- **Free list de registros removidos**: permitiria encontrar um slot livre diretamente, mas ainda seria preciso descobrir se o espaço total do bloco comporta um registro de outro tamanho. O mapa por bloco resolve as duas perguntas com uma estrutura só.
- **Compactação por limiar**: reduz o trabalho de manutenção quando há muitas remoções, mas deixa espaço fragmentado e exige distinguir espaço total de espaço contíguo no mapa. Como inserção e remoção entram apenas na carga de manutenção da bancada, compactar na remoção simplifica a estrutura e não contamina as operações medidas.
- **Mapa persistido em outro arquivo**: evitaria reconstruí-lo na abertura, ao custo de mais um formato em disco e atualizações extras. A montagem já pode ler as páginas antes da medição, então o mapa derivado em memória é suficiente para a bancada.
