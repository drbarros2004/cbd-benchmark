# Ocupação após carga de manutenção

## Prompt literal

> Complete o indicador de ocupação da issue #31. Além dos blocos ocupados logo após a carga inicial, registre a ocupação depois de uma carga de manutenção determinística, sem contaminar a medição da operação.
>
> Use remoção e reinserção dos primeiros 5% da carga já embaralhada. Atualize índices secundários junto com a organização primária. Em B+ primária, não confie em RecordId antigo depois de rebalanceamentos. Preserve o mesmo conjunto de linhas ao final e grave no CSV a ocupação primária e secundária antes e depois da manutenção.
>
> A manutenção deve acontecer fora do snapshot medido e funcionar nas configurações físicas usadas pelas matrizes de seleção e NATURAL JOIN.
