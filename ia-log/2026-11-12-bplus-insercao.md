# B+ tree, inserção e busca

Ferramenta: Codex

## Prompt

> Continue a issue #29 implementando o primeiro corte da B+ tree como organização primária.
>
> Use blocos acessados somente pelo BufferPool. Persista a raiz, use slotted pages para nós, folhas encadeadas e nós internos com chave separadora e ponteiro para filho. Calcule uma capacidade segura a partir do tamanho do bloco e do pior caso do esquema.
>
> Implemente create/open/close, inserção registro a registro, busca por igualdade, busca por faixa e scan ordenado. Divisões de folha e de nó interno devem propagar até a raiz. Chaves NOT UNIQUE podem ocupar mais de uma folha, e a busca deve devolver todas as ocorrências.
>
> Adicione testes com Hypothesis para ordem e busca, um caso de duplicatas atravessando folhas e um caso que force altura maior que dois e sobreviva a reopen. Registre as decisões em ADR.
