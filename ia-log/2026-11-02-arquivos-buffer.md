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
3. Buffer pool (`minidb/buffer/`), com o prompt da seção seguinte.

## Etapa 3: buffer pool

Antes desta etapa, o integrante dono da parte 1 tomou as decisões das seções 2.1 e 2.2 do enunciado numa conversa com o Claude Code, que foram revistas duas vezes por uma sessão independente e registradas em `docs/adr/0006-gerente-de-arquivos.md` e `docs/adr/0007-gerente-de-buffer-pool.md`. A interface (`minidb/buffer/pool.py`) foi alinhada a essas decisões antes do prompt abaixo.

- **Ferramenta:** Claude Code (app desktop)
- **Modelo:** Claude Opus 5.5 (`claude-opus-5-5`)

### Prompt literal

> Implemente o buffer pool da bancada (`minidb/buffer/`) e o formato do cabeçalho e da lista de blocos livres (`minidb/files/`). Antes de escrever código, leia `AGENTS.md`, `CONTEXT.md`, `docs/adr/0006-gerente-de-arquivos.md`, `docs/adr/0007-gerente-de-buffer-pool.md`, `docs/adr/0003-operacoes-de-arquivo-do-enunciado.md`, `docs/adr/0005-primitivas-do-monitor-como-iteradores.md`, `minidb/files/file_manager.py` e `minidb/buffer/pool.py`. As decisões estão nos dois primeiros ADRs; o código segue o que eles dizem, inclusive os exemplos numéricos, que devem sair iguais da implementação.
>
> O que implementar:
>
> 1. Em `minidb/files/`, as funções que leem e escrevem os quatro campos do cabeçalho e o ponteiro para o próximo bloco livre dentro de um bloco. Todo deslocamento é checado contra o tamanho do bloco.
> 2. Em `minidb/buffer/`, as políticas LRU e MRU, implementando o `ReplacementPolicy` de `pool.py`.
> 3. O `BufferPool`, com a interface de `pool.py` exatamente como está: mesmos nomes, parâmetros e docstrings. Se algo na interface parecer errado ou faltar, não mude: aponte no fim da resposta.
>
> Regras:
>
> - Todo acesso a bloco passa pelo `FileManager`, e só o `BufferPool` o chama. Toda leitura física vem de uma falta.
> - Código enxuto, como pede o `AGENTS.md`: biblioteca padrão, sem camadas nem opções além das que os ADRs pedem, docstrings de uma linha, identificadores em inglês e comentários em português. Cite livro, seção e página quando o código seguir uma regra dos livros.
> - `ruff check` e `ruff format --check` limpos.
> - Se os ADRs deixarem alguma escolha em aberto, não decida: escolha o mais simples, marque com um comentário `# DECISÃO:` e liste no fim da resposta. Uma delas, com certeza, é em que área fica a página de cabeçalho de cada arquivo.
>
> Testes em `tests/buffer/` e `tests/files/`, poucos e certeiros, cada um protegendo um comportamento que poderia quebrar:
>
> - um scan de N blocos de dados com o pool frio dá N leituras físicas e N faltas com 1 bloco por página, e ⌈N/2⌉ faltas com 2;
> - as leituras físicas do `FileManager` são iguais aos blocos carregados nas faltas e, com 1 bloco por página, as gravações físicas são iguais às gravações na expulsão mais as forçadas;
> - uma página dirty é gravada na expulsão;
> - nenhum pin fica pendente, usar o `memoryview` depois do `with` levanta erro, e uma área com todos os frames pinados levanta erro numa falta;
> - pedir um bloco fora dos blocos alocados levanta erro;
> - uma propriedade com Hypothesis compara o pool, com cada política, com um modelo de LRU e MRU escrito no próprio teste (uma lista em ordem de uso), sobre sequências de acessos às páginas de uma área, com o uso marcado no unpin;
> - os exemplos do ADR 0007 saem iguais: a tabela da política por área (13, 11 e 10 faltas) e o nested-loop em blocos com R de 10 blocos na área de trabalho, S de 5 blocos, M = 4 e 3 frames na área de dados (35 leituras com LRU e 25 com MRU).
>
> Pronto quando: os testes passam, o `ruff` está limpo e a resposta termina com a lista dos `# DECISÃO:` e do que parecer errado na interface.
