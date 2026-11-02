# Sem toss-immediate

O pool não tem toss-immediate. Essa estratégia libera o frame de uma página assim que o operador termina de usá-la, como o bloco da relação externa no nested-loop depois do seu último registro (Silberschatz, seção 13.5.2, p. 608), para que blocos que não voltam não ocupem o lugar de páginas que seriam reusadas. Na bancada, a separação por áreas já faz esse papel: o operador pede na área de trabalho o que segura, e só o que lê de passagem passa pela área padrão do arquivo.

Exemplo com um nested-loop em blocos, a relação externa R de 100 blocos, a interna S de 2 e 3 frames na área de dados. Os blocos de R ficam na área de trabalho e são substituídos grupo a grupo; a área de dados só vê S1 e S2, que cabem nela. São 102 faltas com LRU ou MRU, com ou sem toss. Se R passasse pela área de dados, os blocos terminados de R ficariam presos sob a MRU, que nunca os escolhe por não serem os usados por último, e a contagem subiria para 299; esse é o caso que o toss resolve, e ele não ocorre aqui.

Nas outras primitivas também não há página reusada a proteger: seleções e scans leem cada bloco uma vez, e a ordenação e o hash join leem as entradas uma vez para gerar runs e partições, que ficam na área de trabalho.

## Opções consideradas

- **Toss-immediate como aviso do operador, com chave na configuração**: um parâmetro a mais em `page()` e um experimento cujo resultado seria igual com e sem o aviso. Voltaria a fazer sentido numa primitiva que lesse a relação externa de passagem, como um nested-loop indexado, que a bancada não tem.
