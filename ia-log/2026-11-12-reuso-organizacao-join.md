# Reuso da organização primária nas junções

Ferramenta: Codex

## Prompt

> Complete a issue #30 para que os cenários de acesso da matriz afetem os algoritmos de junção.
>
> No sort-merge, permita que a bancada marque explicitamente uma entrada B+ já organizada pelo campo da junção e pule a ordenação desse lado, mantendo os contadores de sort e join separados.
>
> No partition-hash, permita reaproveitar dois hashes primários compatíveis, sobre os campos da junção e com o mesmo número de buckets. Junte buckets correspondentes sem a partição inicial. Se um bucket de build exceder M-1 blocos, materialize apenas esse par em WORK e use o reparticionamento recursivo já existente.
>
> Todo acesso continua pelo BufferPool, o resultado continua em streaming e os novos caminhos devem ser comparados ao SQLite.
