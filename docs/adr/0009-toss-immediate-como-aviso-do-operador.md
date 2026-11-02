# Toss-immediate como aviso do operador, com chave na configuração

O operador que sabe que não vai reler uma página pede `page(bloco, toss=True)`. Ao sair do `with`, se a configuração tiver o toss-immediate ligado, o pool libera o frame na hora; uma página dirty é gravada antes e conta como gravação na expulsão. Com a chave desligada, o aviso é ignorado e a página fica até a política expulsá-la. O caso típico é o bloco da relação externa no nested-loop, que não volta depois que seu último registro foi processado (Silberschatz, seção 13.5.2, p. 608).

A chave existe porque o efeito depende da política. Exemplo com 3 frames na área de dados, uma relação externa R de 100 blocos e uma interna S de 2, lendo R_i, S1 e S2 para cada bloco da externa:

| Política | Sem toss | Com toss |
|---|---|---|
| LRU | 102 faltas | 102 faltas |
| MRU | 299 faltas | 102 faltas |

A LRU já expulsa o bloco terminado, que é o usado há mais tempo. A MRU nunca o escolhe, porque ele não é o usado por último: R1 e R2 ocupam dois frames para sempre, e todo o resto disputa o terceiro. Medir com e sem toss mostra essa interação.

## Opções consideradas

- **Sem toss-immediate**: a configuração com MRU na área de dados sairia pior do que é, por guardar blocos que o operador sabe que não voltam.
- **Toss sempre ligado**: o mesmo código, sem como medir o efeito.
