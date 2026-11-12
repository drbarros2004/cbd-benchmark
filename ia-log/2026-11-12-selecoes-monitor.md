# Seleções do Mini Monitor

Ferramenta: Codex

## Prompt

> Continue a issue #30 implementando as seleções do Mini Monitor com open/next/close.
>
> Cubra igualdade em campo UNIQUE e faixa em campos UNIQUE e NOT UNIQUE. Exercite os cenários sem índice, com organização primária apropriada e com índice secundário. Hash pode acelerar igualdade e deve cair para scan em faixa; B+ deve fornecer faixa ordenada.
>
> Resolva postings físicos e lógicos dos índices secundários e mantenha o resultado em streaming. Para faixas B+, acrescente uma travessia iterável sem remover a API find_range existente.
>
> Compare cada caminho de acesso com SQLite como multiconjunto e registre os contadores da fase select.
