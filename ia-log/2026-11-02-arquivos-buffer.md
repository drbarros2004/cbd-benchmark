# Gerente de arquivos e buffer pool (parte 1)

- **Ferramenta:** Claude Code (app desktop), sessão iniciada por outra sessão do Claude Code
- **Modelo:** Claude Opus 5.5 (`claude-opus-5-5`)
- **Data:** 2026-11-02
- **Commits `ai-raw`:** ver `git log --grep '^Prompt: ia-log/2026-11-02-arquivos-buffer.md'`

## Prompt literal

O prompt abaixo foi escrito pela sessão do Claude Code que coordena o trabalho, a pedido do integrante dono da parte 1. A sessão que gerou o código leu antes `AGENTS.md`, `CONTEXT.md`, `ROADMAP.md`, o ADR 0002 e as notas de padrões em `docs/notas/`.

> Implementar a parte 1 da bancada: gerente de arquivos (`minidb/files/`) e buffer pool (`minidb/buffer/`), junto com o usuário e com tom didático: ele quer aprender a matéria enquanto faz. Antes de tudo, leia `AGENTS.md`, `CONTEXT.md`, `ROADMAP.md`, `docs/adr/0002-um-arquivo-do-so-por-estrutura.md` e `docs/notas/pesquisa-padroes-python.md`.
>
> Ordem sugerida:
>
> 1. **Esqueleto do projeto** (ainda não existe código): `pyproject.toml` para Python 3.12+ com uv, ruff e pytest (Hypothesis como dependência de teste), e um workflow do GitHub Actions com `ruff check`, `ruff format --check` e `pytest`. São commits do grupo, sem trailer `Origem:`.
> 2. **Interface primeiro, num PR pequeno**, para o resto do grupo já programar em cima dela: `BlockId(file_id, block_no)`, criar e abrir arquivo, alocar e liberar bloco, e `pool.page(block_id, write=False)` como context manager que entrega um `bytearray` do tamanho do bloco. O tamanho do bloco é parâmetro, nunca uma constante espalhada pelo código: o grupo ainda vai escolher entre 2, 4 e 8 KB.
> 3. **Gerente de arquivos**, conforme o ADR 0002: um arquivo do SO por estrutura, bloco *n* na posição `n × tamanho_do_bloco`, bloco 0 como cabeçalho, blocos livres em lista encadeada a partir dele. Contadores de leituras e gravações físicas, por arquivo e globais, separando acesso sequencial de seek (as definições estão em `CONTEXT.md`: o acesso anterior é o último do disco inteiro).
> 4. **Buffer pool**: número de páginas, blocos por página e áreas (dados, índices, catálogo, trabalho), pin/unpin pelo `with`, dirty ligado por `write=True`, write-back na expulsão e gravação forçada. Duas políticas de substituição atrás de um `Protocol` (o ROADMAP sugere LRU × MRU, pelo Silberschatz, seção 13.5.2, p. 608–609). Métricas: requisições, acertos, faltas, taxa de acerto, gravações na expulsão e gravações forçadas.
>
> Decisões do enunciado (seções 2.1 e 2.2 de `PROPOSTA.md`) que ficam com o usuário: tamanho padrão do bloco, quais duas políticas comparar, se as áreas são fixas, autoajustáveis ou compartilhadas, toss-immediate, retenção preferencial de índice e catálogo, e prefetching. Para cada uma, explique o conceito e a consequência prática de cada opção antes de pedir a escolha, e registre a decisão na issue ou num ADR novo.
>
> Fluxo de IA, obrigatório pelo `AGENTS.md`:
> - O prompt literal vai para `ia-log/AAAA-MM-DD-<componente>.md`.
> - O código gerado é commitado exatamente como veio, com `Origem: ai-raw` e `Prompt:`.
> - Cada defeito encontrado depois vira um commit `Origem: review` com `Corrige: <hash>`, dizendo qual era o defeito, como foi achado e qual invariante ele violava.
> - Trabalhe numa branch e abra PR (merge commit ou rebase, nunca squash). Não faça push nem abra PR sem o usuário pedir.
>
> Testes poucos e certeiros: o invariante `file_manager.reads == pool.misses` sem prefetch; nenhum pin pendente ao final; dirty gravado na expulsão; acesso fora da faixa do bloco levanta erro; e uma propriedade com Hypothesis comparando a política com um modelo simples.
>
> Pronto quando: o PR da interface está aberto, e a parte 1 tem testes passando, `ruff` limpo, e um scan simples de N blocos mostra N leituras físicas e N faltas no pool. Esse é o primeiro passo do critério da semana 1 do ROADMAP, que o heap completa depois.

## Etapas geradas a partir deste prompt

1. Interface (`BlockId`, `FileManager`, `BufferPool.page` e companhia), com corpos `NotImplementedError`.
2. Gerente de arquivos (`minidb/files/file_manager.py`).
