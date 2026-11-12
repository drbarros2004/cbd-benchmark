# B+ tree, remoção e invariantes

Ferramenta: Codex

## Prompt

> Continue a issue #29 depois da inserção e busca da B+ tree. Implemente remoção mantendo a ocupação mínima dos nós, redistribuição entre irmãos, fusão quando não houver irmão com sobra e redução da raiz quando ela ficar com um único filho.
>
> A remoção deve continuar usando somente páginas do BufferPool. Adicione delete por RecordId atual e delete_key para remover todas as ocorrências de uma chave NOT UNIQUE.
>
> Inclua uma verificação estrutural que confira ocupação mínima e máxima, separadores, ordem das subárvores, todas as folhas no mesmo nível e a cadeia de folhas. Exercite inserções e remoções aleatórias com Hypothesis, conferindo os invariantes após cada remoção.
