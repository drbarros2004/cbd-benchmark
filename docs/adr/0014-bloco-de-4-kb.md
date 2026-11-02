# Bloco de 4 KB

O tamanho padrão do bloco é 4 KB, entre os três que o enunciado oferece (2, 4 e 8 KB); o Silberschatz observa que a maioria dos SGBDs usa por padrão blocos de 4 a 8 KB (seção 13.2, p. 588). O tamanho não está entre os fatores que o enunciado manda variar, e o código o recebe como parâmetro, então outro tamanho entra numa configuração sem mudar código.

As categorias de tamanho das tabelas (pequena, média e grande) são medidas em blocos em relação à área de trabalho, e por isso se atingem com qualquer tamanho de bloco ajustando o número de registros. O que o tamanho muda é quantos registros a base precisa para cada categoria. Exemplo com registros de cerca de 30 bytes mais o slot de 4 bytes da página com slots: cabem cerca de 60 por bloco com 2 KB, 120 com 4 KB e 240 com 8 KB, e 200 mil registros ocupam cerca de 3330, 1670 e 830 blocos. Com *M* = 16, uma tabela grande (mais de 256 blocos) precisa de cerca de 30 mil registros com 4 KB e do dobro com 8 KB. Uma B+ tree sobre esses 200 mil registros tem até 3 níveis com qualquer dos três tamanhos, conforme a ocupação dos nós. Com 4 KB, os registros maiores do esquema, como o de aluno com listas de e-mails, cabem cerca de 20 por bloco.

## Opções consideradas

- **2 KB**: árvores mais altas, mas os registros com listas ficam mais perto de não caber em um bloco.
- **8 KB**: também é um padrão comum, mas cada categoria de tamanho pediria o dobro de registros, o que alonga a geração da base e as medições em Python sem mudar as razões entre tabela e *M*.
