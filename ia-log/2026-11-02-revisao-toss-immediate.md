# Revisão da decisão sobre toss-immediate

- **Ferramenta:** Claude Code (app desktop), numa sessão nova, sem o contexto da conversa em que a decisão foi tomada
- **Modelo:** Claude Opus 5.5 (`claude-opus-5-5`)
- **Situação:** ainda não executado

## Prompt literal

> Revise, só lendo e sem alterar o repositório, a decisão de não ter toss-immediate no buffer pool (seção 5 de `docs/adr/0007-gerente-de-buffer-pool.md`). A justificativa diz que a separação por áreas já faz o papel do toss e que ele só faria sentido numa primitiva que lesse a relação externa de passagem, "que a bancada não tem". Mas as issues #17 (nested-loop e block nested-loop) e #18 (indexed nested-loop) preveem primitivas de junção além das listadas no `AGENTS.md`.
>
> Leia o enunciado (`PROPOSTA.md`, seção 2.2 item 5), o ADR 0007 inteiro, o ADR 0003, as issues #17 e #18 (`gh issue view`) e o Silberschatz, seção 13.5.2, p. 608–609 (`livros/`, página do PDF = página impressa + 29). Para cada primitiva prevista nas issues, diga se o toss-immediate muda a contagem de faltas com LRU e com MRU, com uma simulação pequena, respeitando as regras do ADR 0007: área escolhida pelo operador para o que ele segura ou cria, uso da página marcado no unpin, pool frio.
>
> Critério do grupo: cobrir o enunciado sem deixar o trabalho com cara de incompleto, preferindo a solução mais simples; nada de mecanismo sem efeito mensurável na bancada.
>
> Termine com uma recomendação (manter sem toss, ou ter toss e em que forma na interface de `page()`), com a simulação que a sustenta, em português e para alguém que está aprendendo a matéria.
