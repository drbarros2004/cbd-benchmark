# Partition-hash join

Ferramenta: Antigravity

## Prompt

> Continue a issue #30 com o partition-hash join. Use M-1 partições por nível, materializadas como HeapFile em Area.WORK e acessadas apenas pelo BufferPool.
>
> A bancada deve escolher explicitamente qual lado é a relação de construção. Quando uma partição da construção tiver no máximo M-1 blocos, carregue somente essa partição em uma tabela hash em memória e sonde a partição correspondente do outro lado. Quando não couber, reparticione recursivamente com outro nível de hash.
>
> Detecte skew quando o reparticionamento não reduz a maior partição e use nested-loop em blocos naquele par para garantir término sem exceder M frames. Separe contadores de partition e join, e não materialize o resultado.
>
> Compare o resultado como multiconjunto com SQLite, force um caso de reparticionamento e um caso de skew.
