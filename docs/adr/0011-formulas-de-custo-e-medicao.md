# Fórmulas de custo analítico e protocolo de medição da bancada

## Configuração-base e políticas de substituição

A configuração-base da bancada usa blocos de 4.096 bytes, um bloco por página e áreas fixas de 16 frames em `DATA`, 8 em `INDEX`, 2 em `CATALOG` e 16 em `WORK`, resultando em *M* = 16 e *M*² = 256 blocos. Todas as medições usam `LRU` em todas as áreas, como pede a errata da proposta ([PROPOSTA_ERRATAS.md](../../PROPOSTA_ERRATAS.md)); a `MRU` na área de dados é medida à parte, no *block nested-loop join* de `Aluno` ⋈ `Inscrição` e na faixa de 50% em CR pelo índice secundário sobre a B+ tree primária.

## Fórmulas de custo dos livros-texto

As estimativas comparadas às medições seguem a notação do Silberschatz (*Database System Concepts*, 7ª ed.), separando leituras, gravações e total de blocos transferidos:

- **Seleções (Silberschatz, seção 14.5, p. 658–660; seção 15.3.1, p. 695–698):** a faixa por índice secundário sobre a B+ tree primária guarda a chave primária como referência, e cada referência desce a árvore primária, *h* leituras em vez de 1 (seção 14.4.2, p. 652–653); scan de heap custa *b_r* leituras; busca linear em campo `UNIQUE` custa ⌈*b_r* / 2⌉ na média; busca pontual em B+ tree primária custa o total *h* de níveis da árvore (*h_i* + 1 no livro); faixa em B+ tree primária custa *h* − 1 + *b*; índice secundário em B+ tree custa *h* + 1 para campo `UNIQUE` e *h* − 1 + *b* + *n* para faixa; hash primário e secundário `UNIQUE` somam os blocos do bucket e da cadeia de overflow, acrescidos de um acesso de dados no caso secundário.
- **Ordenação externa multi-passadas (Silberschatz, seção 15.4.2, p. 702–703):** gera ⌈*b_r* / *M*⌉ *runs* iniciais e executa passadas de intercalação de ordem *M* − 1 até restar uma única *run*. A fórmula principal do livro na página 703 omite a gravação da *run* final, dando *b_r* · (2 · passadas + 1) transferências (*b_r* · (1 + passadas) leituras e *b_r* · passadas gravações), e observa em seguida que gravar a saída ordenada em disco soma *b_r* gravações, chegando a 2 · *b_r* · (1 + passadas) transferências, variante usada quando o *sort-merge join* materializa as entradas ordenadas. Para `Aluno` (*b_r* = 896 com *M* = 16), são 56 *runs* e 2 passadas de intercalação.
- **Block nested-loop join (Silberschatz, seção 15.5.2, p. 707):** custa *b_r* + ⌈*b_r* / (*M* − 2)⌉ · *b_s* leituras.
- **Sort-merge join (Silberschatz, seção 15.5.4.2, p. 710):** soma a ordenação externa de cada entrada ainda não ordenada à leitura final *b_r* + *b_s* da intercalação.
- **Partition-hash join recursivo (Silberschatz, seções 15.5.5.2 e 15.5.5.4, p. 714 e 716):** exige *M* explicitamente. O fator de particionamento é *M* − 1 porque, na fase de junção, um frame lê a partição de *probe* bloco a bloco enquanto os demais *M* − 1 frames mantêm a partição de *build* em memória. Quando a relação de construção cabe em uma passada (*M* − 1 partições de até *M* − 1 blocos cada), o custo é o clássico 3 · (*b_r* + *b_s*), desprezando o termo residual 4 · *n_h* de blocos parcialmente cheios das partições quando *b_r* ≫ *n_h*. Quando a relação de construção ultrapassa (*M* − 1)² blocos (como `Aluno` ⋈ `Inscrição` com *M* = 16), aplica particionamento recursivo com *p* passadas, resultando em (*p* + 1) · (*b_r* + *b_s*) leituras e *p* · (*b_r* + *b_s*) gravações; caso ambos os lados já reutilizem hash primário compatível, o custo reduz-se a *b_r* + *b_s* leituras.

## Protocolo de medição e registro em CSV

Antes de medir uma primitiva, o orquestrador executa `force_write()` e esvazia as áreas `DATA`, `INDEX` e `WORK`, mantendo `CATALOG` carregado para não contaminar a operação com páginas residuais nem cobrar leituras de catálogo fora das fórmulas. Em seguida, captura o retrato inicial dos contadores, mede `open()` (fase bloqueante de ordenação ou particionamento), consome todo o iterador via `next()` sem materializar o resultado em memória, fecha com `close()` e força a gravação final antes do retrato de encerramento.

Com a *seed* fixa, as contagens de blocos são determinísticas entre execuções, e por isso cada medição é executada uma vez, como registra a errata da proposta. O tempo de relógio dessa execução fica no CSV só como ilustração. A cada medição, a bancada confere o número de linhas e a soma dos CRC32 das linhas com a mesma consulta no SQLite. Os resultados são gravados em CSV com uma linha por medição contendo identificação, configuração do pool, tempo de relógio, número de linhas, métricas globais e por área, custo estimado e colunas das fases `open` e `next`. A ocupação física em blocos de cada estrutura é registrada separadamente após a carga inicial e após cargas de manutenção.

## Opções consideradas

- **Fórmulas sem multi-passadas ou sem particionamento recursivo:** subestimariam o custo das tabelas grandes (`Aluno` e `Inscrição`) com *M* = 16 e divergiriam dos operadores do Monitor.
- **Materializar o resultado do operador durante a medição:** alocaria listas proporcionais à saída fora do buffer pool, contra a regra de não manter estruturas maiores que a área de trabalho.
- **Esvaziar também a área `CATALOG` antes de cada medição:** adicionaria faltas de metadados não previstas nas fórmulas dos livros-texto.
