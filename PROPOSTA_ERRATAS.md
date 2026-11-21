# Erratas da proposta

Orientações que o professor deu em sala depois de publicada a proposta e que não estão no PDF do enunciado. O texto é do grupo; a [PROPOSTA.md](PROPOSTA.md) transcreve o enunciado e só teve o prazo atualizado.

## Prazo

A entrega foi adiada para **29 de novembro de 2026**.

## Repetições

A proposta pede repetir cada medição até a variação ficar abaixo de 5%, com no mínimo três repetições. Com a seed fixa, a contagem de blocos da bancada é determinística: repetir a mesma medição dá exatamente os mesmos números. Por isso basta **uma execução por medição**. O tempo de relógio de cada execução é gravado, mas não substitui a contagem.

## Política de substituição

A proposta lista LRU, MRU, FIFO e Clock e pede a política mais apropriada a cada teste. A orientação é **implementar duas políticas, usar uma nas medições e justificar a escolha no relatório**. A bancada implementa LRU e MRU, mede a matriz inteira com LRU e mede a MRU à parte, em uma operação em que ela ganha e em outra em que ela perde.
