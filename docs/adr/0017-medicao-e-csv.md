# Medição e CSV da bancada

Cada medição começa depois de uma gravação forçada da configuração montada. As áreas de dados, índice e trabalho são esvaziadas, enquanto a área de catálogo permanece no pool. O snapshot inicial é tirado só depois dessa preparação, de modo que carga, abertura de estruturas e limpeza não contaminem a operação medida.

O orquestrador consome a primitiva por `open/next/close` e conta somente o número de linhas devolvidas. O resultado relacional não é materializado. Depois do `close`, uma gravação forçada encerra qualquer escrita pertencente à operação e o snapshot final produz a diferença de leituras, gravações, seeks, requisições, acertos, faltas e gravações do buffer.

Uma linha de CSV guarda a identificação da medição, seed, repetição, tempo de relógio, número de linhas, indicadores medidos, custo estimado e os contadores das fases que o operador expõe. As colunas de fase são a união das fases presentes no experimento, permitindo que sort-merge use `sort/join`, partition-hash use `partition/join` e seleção use `select` no mesmo mecanismo de escrita.
