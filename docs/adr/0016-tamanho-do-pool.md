# Tamanho do pool na configuração-base

A configuração-base tem 42 frames de 1 bloco: 16 na área de dados, 8 na de índice, 2 na de catálogo e 16 na de trabalho, então *M* = 16 e *M*² = 256 blocos. As categorias de tamanho das tabelas se medem por *M*: a pequena cabe em 16 blocos, a média tem até cerca de 256 e a grande passa disso. Com blocos de 4 KB, uma tabela grande de registros de 30 bytes tem a partir de cerca de 30 mil registros, o que mantém a geração da base e as medições curtas em Python.

O que importa para as fórmulas e para as categorias é a razão entre o tamanho da tabela e *M*, não o tamanho absoluto, e com *M* pequeno as contagens ficam na escala dos exemplos dos livros, conferíveis à mão. A área de dados menor que uma tabela média faz a relação interna do nested-loop não caber nela, e é nesse caso que LRU e MRU dão contagens diferentes. A área de índice guarda a raiz e os nós internos, que com 4 KB são poucos; a de catálogo, o cabeçalho e um bloco.

O experimento de blocos por página usa *k* = 1, 2 e 4 com a memória constante em blocos: com *k* = 2, a área de trabalho tem 8 frames de 2 blocos. É o modelo do Silberschatz para a intercalação, que lê *b_b* blocos de cada run por vez com *M* fixo e por isso intercala ⌊*M* / *b_b*⌋ − 1 runs por passada (seção 15.4.2, p. 702). Assim só o agrupamento varia, como o enunciado sugere ao pedir que cada experimento varie um fator por vez em torno da configuração-base.

## Opções consideradas

- ***M* = 64, com as áreas proporcionais**: as tabelas grandes passariam de 4096 blocos, cerca de 500 mil registros, sem mudar nenhuma conclusão.
- **Pool do tamanho dos SGBDs reais, com milhares de frames**: exigiria bases de gigabytes, inviáveis em Python no prazo.
- **Memória constante em frames ao variar *k***: com *k* = 2 a memória dobraria, e o efeito do agrupamento se misturaria com o de ter mais memória.
