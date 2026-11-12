# Fórmulas de custo da bancada

A bancada representa cada estimativa por leituras e gravações de blocos, além do total de transferências. Os parâmetros entram com os valores físicos da configuração medida, especialmente `b_r`, `b_s` e `M`.

O scan custa `b_r` leituras. O nested-loop em blocos custa `b_r + ceil(b_r/(M-2)) * b_s`, com a menor relação escolhida como externa quando isso reduz o custo. A ordenação externa materializada usa uma passada para gerar runs de até `M` blocos e tantas passadas de intercalação quanto forem necessárias com fan-in `M-1`; cada passada lê e grava todos os blocos. Essas fórmulas seguem Silberschatz, 7ª edição, seções 15.2, 15.4.2 e 15.5.2, páginas 694, 702-703 e 707.

O sort-merge soma as ordenações realmente necessárias e uma leitura final das duas entradas. Quando a entrada já é uma B+ primária no campo da junção, sua parcela de ordenação é zero. O partition-hash comum usa `3 * (b_r + b_s)` transferências quando uma rodada de partição basta: uma leitura e uma gravação para particionar e uma leitura para construir/sondar. Cada bloco que precisa passar por um reparticionamento adicional acrescenta uma leitura e uma gravação. Com dois hashes primários compatíveis reutilizados, a parcela básica cai para uma leitura das duas relações.

Na seleção UNIQUE sem método de acesso, a busca linear para assim que encontra o registro. Para uma posição desconhecida, a estimativa usa `ceil(b_r/2)`; quando a bancada conhece o bloco que contém o valor, registra também o custo exato daquela medição. Faixas sem acesso ordenado percorrem todos os blocos.
