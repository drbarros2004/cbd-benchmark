# Montagem da configuração física

Ferramenta: Codex

## Prompt

> Continue a issue #31 com a montagem das configurações físicas descritas pelo catálogo.
>
> Use CatalogEntry como fonte única. Crie heap, B+ ou hash primário, crie HashIndex ou BPlusIndex secundários, carregue os registros e seus postings fora da medição e grave a entrada no catálogo.
>
> Hash deve exigir bucket_count nos parâmetros. B+ e hash inferem UNIQUE a partir do esquema. Índice B+ sobre primária B+ deve usar ponteiro lógico pelo campo de organização.
>
> Exponha a ocupação em blocos das organizações e índices sem acessar arquivos fora do BufferPool. Teste catálogo, índice hash físico, B+ secundária lógica e configuração hash inválida.
