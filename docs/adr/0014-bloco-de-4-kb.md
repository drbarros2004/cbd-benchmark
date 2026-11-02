# Bloco de 4 KB

O tamanho padrão do bloco é 4 KB, entre os três que o enunciado oferece (2, 4 e 8 KB). O tamanho não está entre os fatores que o enunciado manda variar, e o código o recebe como parâmetro, então outro tamanho entra numa configuração sem mudar código.

As categorias de tamanho das tabelas (pequena, média e grande) são medidas em blocos em relação à área de trabalho, e por isso se atingem com qualquer tamanho de bloco ajustando o número de registros. O que o tamanho muda é a forma das estruturas. Exemplo com 200 mil registros de cerca de 30 bytes e entradas de índice de 16 bytes: com 2 KB, cerca de 2940 blocos e uma B+ tree de 3 níveis; com 4 KB, cerca de 1470 blocos e 3 níveis; com 8 KB, cerca de 730 blocos e 2 níveis. Com 4 KB, os registros maiores do esquema, como o de aluno com listas de e-mails, cabem cerca de 20 por bloco, e as árvores ainda têm níveis para mostrar.

## Opções consideradas

- **2 KB**: árvores mais altas, mas os registros com listas ficam mais perto de não caber em um bloco.
- **8 KB**: menos blocos e árvores mais baixas, o que achata as diferenças entre as organizações.
