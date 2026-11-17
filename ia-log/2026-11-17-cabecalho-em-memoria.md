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

Hash join do PR #59 com *M* = 16, mestre de 123 blocos e detalhe de 411, contra a fórmula de `bench/costs.py` (1068 leituras e 534 gravações):

| | Leituras | Gravações |
|---|---|---|
| Cabeçalho como página do pool | 1618 | 1114 |
| Cabeçalho do arquivo aberto em memória | a medir | a medir |
