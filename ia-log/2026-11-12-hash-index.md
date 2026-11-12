# Remoção por chave e índice hash

Ferramenta: Codex

## Prompt

> Continue a issue #29 depois do primeiro corte do hash estático. Complete o critério de que remoções percorrem a cadeia de overflow e implemente o índice secundário hash usado por heap em campo UNIQUE.
>
> A organização primária deve oferecer remoção de todas as ocorrências de uma chave sem parar no primeiro bloco. O índice secundário usa Area.INDEX e persiste chave mais RecordId, com a mesma função de hash determinística e a mesma cadeia de overflow. Busca e remoção do índice devem continuar até encontrar o ponteiro ou chegar ao fim da cadeia.
>
> Reuse o formato de bucket já implementado e adicione testes que forcem overflow tanto na organização quanto no índice.
