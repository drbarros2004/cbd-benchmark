# Índice secundário B+ NOT UNIQUE

Ferramenta: Codex

## Prompt

> Complete a parte de índice secundário da issue #29. Implemente B+ tree NOT UNIQUE sem repetir a chave nas folhas: cada chave deve apontar para uma lista de postings que pode ocupar mais de um bloco.
>
> A árvore e os postings devem usar Area.INDEX e passar exclusivamente pelo BufferPool. Para heap e hash primário, postings são RecordId. Para organização primária B+, ofereça modo de ponteiro lógico que armazena o valor do campo de organização primária, porque divisões e fusões movem registros entre folhas.
>
> Implemente create/open/close, insert, find/find_all, range, delete e verificação de invariantes. Teste lista maior que um bloco, faixa com chaves repetidas, remoção do último posting, modo lógico e reopen.
