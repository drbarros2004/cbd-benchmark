# Fórmulas de custo da bancada

Ferramenta: Codex

## Prompt

> Inicie a issue #31 pelas fórmulas de custo usadas para comparar medido e estimado.
>
> Implemente uma representação simples com leituras, gravações e total de transferências. Cubra scan, igualdade UNIQUE por busca linear, faixa por scan, nested-loop em blocos, ordenação externa, sort-merge e partition-hash.
>
> Use os parâmetros físicos reais b_r, b_s e M. No sort-merge, considere que a implementação materializa as runs e pode pular a ordenação de uma entrada B+ já ordenada. No partition-hash, represente o custo de reparticionamentos adicionais e o caso em que hashes primários compatíveis são reutilizados.
>
> Proteja as fórmulas com os exemplos numéricos documentados no repositório e registre as referências dos livros no código e em ADR.
