# Seleções do Mini Monitor e reuso da organização primária

Ferramenta: Antigravity

## Prompt

> Conclua a issue #30 implementando as seleções do Mini Monitor (`EqualitySelection` e `RangeSelection`) com `open/next/close` e o reuso da organização primária nas junções (`SortMergeJoin` e `PartitionHashJoin`).
>
> Nas seleções, cubra igualdade em campo UNIQUE e faixa em campos UNIQUE e NOT UNIQUE. Exercite os cenários sem índice (scan), com organização primária apropriada e com índice secundário (resolvendo postings físicos `RecordId` e lógicos). Hash acelera igualdade e cai para scan em faixa; B+ fornece faixa ordenada via `iter_range`.
>
> No `SortMergeJoin`, permita marcar explicitamente uma entrada B+ já organizada pelo campo da junção (`left_ordered`, `right_ordered`) e pule a ordenação desse lado. No `PartitionHashJoin`, permita reaproveitar dois hashes primários compatíveis (`reuse_primary_hash=True`), juntando buckets correspondentes sem a partição inicial e reparticionando em `WORK` apenas se um bucket de build exceder `M - 1` blocos.
>
> Compare os caminhos de acesso com SQLite como multiconjunto e registre as decisões em ADR.
