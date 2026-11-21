# Refatoração da bancada depois da revisão do PR #69

- **Ferramenta:** Claude Code (app desktop)
- **Modelo:** Claude Opus 5.5 (`claude-opus-5-5`)
- **Data:** 2026-11-21
- **Commits `ai-raw`:** `git log --grep '^Prompt: ia-log/2026-11-21-refatoracao-bancada.md'`

## Contexto

Depois das correções da revisão do PR #69, a IA apontou três melhorias que não eram defeitos nas contagens: a troca de política da área de dados mexia direto no dicionário do pool, o tamanho dos buckets do índice hash montava de novo o esquema da entrada que o armazenamento já define, e o `experiments.py` montava os experimentos em tuplas grandes dentro do laço, sem teste para o `stress.py`. A IA propôs declarar as configurações e os algoritmos como tabelas e conferir a refatoração rodando a matriz numa base de 5% antes e depois, coluna por coluna.

## Mensagens literais do usuário

> Essas mudanças mudariam a matriz e as rodadas que duram bastante tempo? se não eu faria elas? pensaria se o código de definir cada experimento não pode ficar mais organizado, talvez.

> Fazer as três

> o teste de estresse vai pro CI? acho que nao pecisa. ele nao é longo?

## Resultado

- `BufferPool.set_policy` troca a política de uma área e a esvazia; a bancada usa só ele.
- `HashIndex.entry_schema` dá o esquema da entrada, e a bancada calcula os buckets do índice a partir dele.
- `experiments.py` declara os cenários de junção, os algoritmos e os cenários de seleção como tabelas; cada algoritmo é uma função que devolve o operador, o custo e os lados.
- Os quatro CSVs da matriz na base de 5% saíram idênticos antes e depois, menos o tempo de relógio.
- O teste do estresse roda dois casos do git; o CI clona sem o histórico e o pula.
