# Pool frio no começo de cada medição, com o catálogo mantido

Depois da gravação forçada do fim de cada medição, a bancada esvazia as áreas de dados, índice e trabalho; a área de catálogo continua com suas páginas. O pool só esvazia uma área sem pins pendentes, e um pin esquecido levanta erro nesse ponto.

As fórmulas de custo supõem que os dados são lidos do disco no início e ignoram as páginas que já estejam no buffer (Silberschatz, seção 15.2, p. 694). Exemplo: uma seleção por igualdade numa B+ tree de altura 3 custa h + 1 = 4 leituras (seção 15.3.1, p. 696). Com o pool frio e o catálogo mantido, a medição dá 4 leituras; com o catálogo também frio, daria 5, com uma leitura de catálogo que a fórmula não conta; com o pool quente depois de outra busca no mesmo índice, daria de 0 a 3 conforme a chave buscada antes, em geral 2 ou 3, porque a raiz acerta mas a folha e o bloco de dados costumam faltar. A mesma página do livro observa que muitos SGBDs supõem os nós internos da B+ tree já no buffer; a fórmula sem buffer é uma escolha nossa, que deixa a medida comparável com a conta. Manter o catálogo também é o que um SGBD em uso faz, já que toda consulta lê o dicionário de dados (seção 13.5.2, p. 609).

Um experimento com pool quente continua possível: basta a bancada não esvaziar as áreas entre as medições.

## Opções consideradas

- **Pool quente**: a contagem de uma medição dependeria das medições anteriores, e trocar a ordem dos experimentos mudaria os resultados.
- **Pool frio em todas as áreas**: toda medição pagaria a leitura do catálogo, um custo fixo fora das fórmulas que teria de ser descontado.
