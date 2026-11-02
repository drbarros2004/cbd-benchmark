# Sem leitura antecipada

O pool não faz leitura antecipada (*prefetching*): cada falta lê só a página pedida. Numa bancada que conta blocos, o ganho principal da leitura antecipada, que é sobrepor a leitura do disco ao processamento, não aparece. O efeito que aparece nas contagens é a queda de seeks quando a leitura alterna entre arquivos, e esse efeito já é medido pelo experimento que varia o número de blocos por página.

Exemplo: a intercalação de duas runs A e B de 4 blocos cada lê a1 b1 a2 b2 e assim por diante.

| | Leituras físicas | Seeks | Faltas | Acertos |
|---|---|---|---|---|
| Sem leitura antecipada | 8 | 8 | 8 | 0 |
| Leitura antecipada de 1 bloco | 8 | 4 | 4 | 4 |
| Página com 2 blocos | 8 | 4 | 4 | 4 |

O número de blocos lidos não muda; os seeks caem pela metade nos dois últimos casos, e a taxa de acerto sobe igualmente, a mesma ideia de ler vários blocos de cada run por vez que o Silberschatz usa na intercalação (seção 15.4.2, p. 702). As duas linhas de baixo dão os mesmos números, e só a página de vários blocos não precisa de mecanismo novo. Sem leitura antecipada, toda leitura física vem de uma falta do pool, o que confere que nenhuma leitura escapa do pool.

## Opções consideradas

- **Leitura antecipada sequencial, com chave na configuração**: exigiria um aviso de scan na interface, um contador de blocos antecipados não usados e a regra mais fraca leituras = faltas + antecipados, para medir quase o mesmo que o experimento de blocos por página.
- **Leitura antecipada sempre ligada**: o mesmo custo, sem como medir o efeito.
