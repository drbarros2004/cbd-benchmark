# Montagem da configuração física

A bancada usa `CatalogEntry` como descrição única de uma tabela física. A montagem cria a organização primária, cria os índices secundários, carrega cada registro e seus postings e só depois grava a entrada no catálogo. Toda essa preparação acontece fora da medição.

Heap não recebe campo de organização. B+ e hash recebem os campos declarados no catálogo e inferem se são UNIQUE a partir da chave primária ou da lista de campos UNIQUE do esquema. Hash primário e índice hash exigem `bucket_count` nos parâmetros do catálogo. Um índice B+ sobre uma organização primária B+ usa ponteiro lógico pelo campo da organização, porque divisões e fusões podem mover os registros; nos demais casos usa `RecordId` físico.

Cada estrutura expõe sua ocupação em blocos alocados. Para a organização primária a contagem inclui o cabeçalho e estruturas internas ou overflow. Para índice B+ soma a árvore e o arquivo de postings; para hash inclui cabeçalho, buckets-base e overflow. A bancada registra essas contagens depois da carga e novamente depois da carga de manutenção.

A carga de manutenção remove os primeiros 5% da carga embaralhada e reinsere exatamente essas linhas. Índices secundários são atualizados antes da remoção do registro e reconstruídos junto com a reinserção. Em B+ primária, o `RecordId` é localizado novamente antes de cada remoção porque rebalanceamentos podem mover registros. A manutenção acontece depois da operação medida, de modo que os contadores da consulta permanecem referentes à base original, e a ocupação final entra nas colunas `*_after_maintenance` do mesmo resultado.
