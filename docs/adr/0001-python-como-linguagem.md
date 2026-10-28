# Python como linguagem da bancada

A métrica principal da bancada é o número de blocos transferidos, que não depende da velocidade da linguagem; por isso o desempenho de CPU não pesou na escolha. Escolhemos Python porque é a linguagem que o grupo inteiro domina, e o código precisa ser lido, revisado e explicado por todos os integrantes: o gargalo do trabalho é o entendimento do código, não a sua velocidade.

## Opções consideradas

- **C++**: execução muito mais rápida e controle explícito de memória, o que tornaria natural limitar estruturas ao tamanho da área de trabalho do buffer. Descartado pela menor fluência do grupo, que deixaria o code review mais lento e mais superficial.

## Consequências

- Python facilita usar `list` e `dict` sem limite. A revisão precisa conferir que toda estrutura em memória de um operador respeita a área de trabalho reservada no buffer pool.
