# Orquestrador de medição e CSV

Ferramenta: Codex

## Prompt

> Continue a issue #31 ligando as fórmulas a um orquestrador mínimo de medição.
>
> Antes de cada operação, faça force_write da configuração e esvazie DATA, INDEX e WORK, preservando CATALOG. Tire o snapshot depois dessa preparação, execute a primitiva inteira por open/next/close sem materializar o resultado e force as escritas finais antes do snapshot de encerramento.
>
> Registre identificação do experimento, operação, algoritmo, cenário, seed, repetição, número de linhas, tempo, leituras, gravações, seeks, métricas do buffer, custo estimado e contadores por fase. Grave uma linha por medição em CSV e aceite operadores com conjuntos diferentes de fases.
>
> Adicione testes pequenos que comprovem pool frio, custo estimado e serialização das fases.
