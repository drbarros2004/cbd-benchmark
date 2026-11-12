# Repetições e critério de estabilidade

Cada célula da bancada roda no mínimo três vezes. Depois da terceira execução, a bancada calcula a amplitude relativa das transferências de blocos, `(máximo - mínimo) / média`, e encerra quando o valor fica em até 5%. Se a variação permanecer acima do limite, novas repetições são executadas até o máximo configurado, que por padrão é dez.

O critério usa transferências físicas, soma de leituras e gravações, porque essa é a métrica principal definida na proposta. O tempo de relógio continua registrado em todas as linhas do CSV, mas não controla o término das repetições e, portanto, ruído do sistema operacional não torna a bancada instável. Em operações determinísticas com a mesma configuração física, as transferências normalmente estabilizam já nas três execuções obrigatórias.

A base gerada e a conexão SQLite são compartilhadas entre todas as repetições de uma execução do experimento. Cada repetição recria e carrega sua configuração física antes do snapshot medido, mantendo a preparação fora da operação e evitando estado residual entre execuções.
