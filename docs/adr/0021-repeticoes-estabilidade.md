# Repetições e critério de estabilidade

Cada célula da bancada roda no mínimo três vezes. Depois da terceira execução, a bancada calcula a amplitude relativa das transferências de blocos, `(máximo - mínimo) / média`, e encerra quando o valor fica em até 5%. Se a variação permanecer acima do limite, novas repetições são executadas até o máximo configurado, que por padrão é dez.

O critério usa transferências físicas, soma de leituras e gravações, porque essa é a métrica principal definida na proposta. O tempo de relógio continua registrado em todas as linhas do CSV, mas não controla o término das repetições e, portanto, ruído do sistema operacional não torna a bancada instável. Em operações determinísticas com a mesma configuração física, as transferências normalmente estabilizam já nas três execuções obrigatórias.

A base gerada e a conexão SQLite são compartilhadas entre todas as repetições de uma execução do experimento. A configuração física também é montada uma única vez enquanto permanecer idêntica. As operações medidas são somente leitura e, antes de cada repetição, `measure()` força as gravações pendentes e esvazia as áreas `DATA`, `INDEX` e `WORK`. Assim cada repetição começa com o mesmo disco simulado e com buffer frio, sem pagar novamente pela carga que fica fora da medição.

Na seleção, predicados que usam a mesma organização e o mesmo índice compartilham a configuração física. Na junção, os três algoritmos compartilham a configuração do mesmo par de tabelas e cenário. Arquivos temporários de ordenação e particionamento são fechados ao fim do operador e recriados vazios quando o nome é reutilizado. A carga de manutenção de 5% roda somente depois das medições que usam aquela configuração e sua ocupação final é registrada em todas as linhas correspondentes.

Reconstruir a mesma configuração antes de cada repetição produziria o mesmo estado lógico, mas multiplicaria o custo de preparação sem alterar as transferências medidas. A primeira corrida oficial em `scale = 1` expôs esse custo ao iniciar uma nova construção B+ para a repetição seguinte da mesma célula, motivando o reuso descrito acima.
