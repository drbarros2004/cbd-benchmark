# Cabeçalho do arquivo aberto em memória

- **Ferramenta:** Claude Code (app desktop)
- **Modelo:** Claude Opus 5.5 (`claude-opus-5-5`)
- **Data:** 2026-11-17
- **Issue:** #60
- **Commits `ai-raw`:** ver `git log --grep '^Prompt: ia-log/2026-11-17-cabecalho-em-memoria.md'`

## Prompt literal

A especificação foi a decisão registrada na issue #60 (comentário de 2026-11-17), discutida na mesma conversa. O pedido de implementação foi:

> Não podemos fazer a implementação agora? como aquele pR ja vai ter mudancas, sinto que nao tem problema ter conflito de merge. por mim, fariamos agora, a nao ser que estejamos dependendo deles.

## Medição

Hash join do PR #59 com *M* = 16, mestre de 123 blocos e detalhe de 411, contra a fórmula de `bench/costs.py` (1068 leituras e 534 gravações). Na revisão do #59, o pool com o cabeçalho como página mediu 1618 leituras e 1114 gravações. A tabela abaixo usa tabelas sintéticas com os mesmos números de blocos (`id` inteiro e texto de 20 caracteres, 3 detalhes por mestre), medidas no PR #59 com e sem esta mudança:

| | Leituras | Gravações | Blocos das partições (*P*) |
|---|---|---|---|
| Cabeçalho como página do pool | 1729 | 1225 | 549 |
| Cabeçalho do arquivo aberto em memória | 1192 | 688 | 549 |

Com a mudança, as gravações são *P* + 30 cabeçalhos + 109, e as leituras são 534 + *P* + 109. Os 109 blocos a mais vêm só da fase de particionamento e não são cabeçalhos: são blocos do fim de partição que saem da área de trabalho ainda incompletos e voltam a ser lidos e gravados. São 15 fins de partição para 16 frames com LRU. Sem as listas de buffer do particionamento, o excesso sobe para 187 blocos (1270 leituras e 766 gravações).
