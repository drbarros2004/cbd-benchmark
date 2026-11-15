# Ordenação externa

Ferramenta: Antigravity

## Prompt

> Inicie a issue #30 pela ordenação externa usada pelo sort-merge. Implemente uma primitiva open/next/close que receba uma fonte do armazenamento e campos de ordenação.
>
> Cada run inicial pode manter em memória no máximo os registros de M blocos da entrada, onde M é o número de frames da área WORK. Grave runs como arquivos do disco simulado usando HeapFile configurado para Area.WORK. Intercale no máximo M-1 runs por vez, materializando passadas adicionais quando necessário.
>
> Force a gravação e esvazie a área WORK entre fases para que a passada seguinte leia as runs do disco. Registre snapshots separados dos contadores para geração de runs e intercalação. O next deve devolver uma linha por vez da run final e o resultado não deve ser materializado em uma lista pelo operador.
>
> Adicione testes de multiconjunto, ordem, limite de fan-in, uso da área WORK e caso de uma única run. Registre a decisão em ADR.
