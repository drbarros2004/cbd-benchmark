# cbd-benchmark

Bancada de teste para avaliação de desempenho de junções e seleções. A métrica principal é o **número de blocos transferidos entre memória secundária e buffer pool** sob diferentes configurações do gerente de armazenamento: organização primária (heap, B+ tree, hash estático), índices secundários e gerência do buffer pool.

- [PROPOSTA.md](PROPOSTA.md): enunciado do trabalho, transcrito do PDF
- [ROADMAP.md](ROADMAP.md): entregáveis, escopo, matriz de experimentos, dúvidas para o professor e fases
- [CONTEXT.md](CONTEXT.md): vocabulário do projeto
- `docs/adr/`: decisões de projeto e suas justificativas
- [AGENTS.md](AGENTS.md): arquitetura, invariantes e convenções (lido pelos agentes de IA)

## Base de dados

A base de teste, uma universidade com 7 tabelas, está em [`base/`](base/), um CSV por tabela, gerada com a seed 1 e `scale` = 1. Listas aparecem em JSON e datas em ISO. O esquema e as escolhas por trás dele estão no [ADR 0008](docs/adr/0008-base-de-dados.md).

Para refazer a base, com o mesmo resultado em qualquer máquina:

```bash
uv run python -m bench.export
```

O comando regrava os CSVs e cria `base/base.sqlite`, a mesma base no SQLite, que não é versionada e abre num visualizador como o [DB Browser for SQLite](https://sqlitebrowser.org/). `--seed`, `--scale` e `--out` geram outras bases, por exemplo `--seed 2 --out /tmp/base2` para uma repetição.

**Quando a base muda:** o gerador é a fonte, e os CSVs são a base que os experimentos usam. Quem muda o gerador ou o esquema roda o comando e commita os CSVs junto, e o `pytest` falha se esquecer. Uma mudança em `base/` quer dizer que os resultados em `results/` medidos antes dela precisam ser refeitos, e o histórico mostra quando isso aconteceu:

```bash
git log --oneline -- base/
```

## Bancada de experimentos

O comando abaixo executa as matrizes de seleção e NATURAL JOIN com a configuração-base e grava uma linha por medição em `results/selection.csv` e `results/join.csv`:

```bash
uv run python -m bench.run
```

Por padrão, cada célula usa a seed 1, `scale = 1`, no mínimo três repetições e continua até a variação das transferências físicas ficar em até 5%, com limite de dez repetições. É possível executar só uma matriz e reduzir a escala para uma conferência rápida:

```bash
uv run python -m bench.run selection --scale 0.01 --min-repetitions 1 --max-repetitions 1
uv run python -m bench.run join --scale 0.001 --min-repetitions 1 --max-repetitions 1
```

Os discos simulados intermediários ficam em `data/bench/`, que não é versionado. `--out`, `--workspace`, `--seed`, `--tolerance`, `--min-repetitions` e `--max-repetitions` permitem reproduzir outra configuração sem alterar os resultados oficiais.

Depois das medições, o comando abaixo agrega as repetições de cada célula e prepara a comparação entre custo medido e estimado:

```bash
uv run python -m bench.analyze
```

Ele produz `results/summary.csv`, `results/summary.md` e um gráfico SVG por operação em `results/figures/`. As tabelas e os gráficos colocam as transferências físicas medidas e estimadas lado a lado, além de registrar o desvio percentual, o tempo médio e a taxa média de acerto do buffer pool.

## Setup

1. Clone o repositório.
2. Copie os livros para `livros/`, que está no `.gitignore` e não é versionado:
   - `livros/elmasri-navathe-fundamentals.pdf`
   - `livros/silberschatz-db-system-concepts-7ed.pdf`
3. Ambiente: Python 3.12+ e [uv](https://docs.astral.sh/uv/). Ferramentas: `ruff` (lint e formatação, obrigatório), `pytest`.
4. Comandos do dia a dia:

   ```bash
   uv sync                  # monta o ambiente a partir do uv.lock
   uv run pytest            # testes
   uv run ruff check        # lint
   uv run ruff format       # formata o código
   ```

5. Relatórios em LaTeX. Typst é a alternativa, caso o grupo queira testar uma ferramenta nova e o setup seja simples.

## Convenções

- Código em inglês; comentários, commits e documentação em português.
- Conventional Commits, com trailer `Origem: ai-raw` na saída bruta da IA, sem nenhuma edição, e `Origem: review` em cada correção, um commit por defeito.
- Prompts usados ficam em `ia-log/`.

## Skills de IA recomendadas

Apenas sugestões, disponíveis no Claude Code e no Codex: ninguém precisa usá-las, e a ordem da tabela não é um fluxo de trabalho.

| Skill | Quando usar |
|---|---|
| `ponytail` | sempre: força a menor solução que funciona e segura o volume de código |
| `mattpocock-skills:grilling` | antes de começar um componente: a IA entrevista você até cada decisão ficar fechada |
| `mattpocock-skills:domain-modeling` | registrar termos em `CONTEXT.md` e decisões em ADRs (alimentam as decisões de projeto do relatório técnico) |
| `mattpocock-skills:codebase-design` | desenhar a interface entre camadas |
| `mattpocock-skills:tdd` | testes contra o SQLite e contra as fórmulas de custo |
| `mattpocock-skills:diagnosing-bugs` | contagem divergente da fórmula, invariante quebrado |
| `mattpocock-skills:code-review` | revisar uma branch contra os padrões e a PROPOSTA antes do PR |

O code review que conta para a nota é o **do grupo**. A IA pode ajudar a encontrar defeitos, mas quem escreve o commit de review precisa saber explicar cada um.

## Referências

Além dos dois livros:

- **CMU 15-445/645 – Intro to Database Systems** (Fall 2025): [site do curso](https://15445.courses.cs.cmu.edu/fall2025/schedule.html) com slides e notas, e [aulas no YouTube](https://www.youtube.com/playlist?list=PLSE8ODhjZXjYMAgsGH-GtY5rJYZ6zjsd5). As aulas que cobrem este trabalho:

  | Aula | Tema | Camada |
  |---|---|---|
  | 03, 05 | Database Storage I e II (páginas, slotted page, layout de registros) | arquivos, armazenamento |
  | 04 | Memory Management (buffer pool, políticas de substituição) | buffer |
  | 07 | Hash Tables (hash estático) | armazenamento |
  | 08, 09 | Indexes & Filters (B+ tree) | armazenamento |
  | 11 | Sorting & Aggregations (ordenação externa, usada pelo sort-merge) | monitor |
  | 12 | Join Algorithms | monitor |
  | 13 | Query Execution I (modelo de iterador) | monitor |

- **BusTub** ([cmu-db/bustub](https://github.com/cmu-db/bustub)): o SGBD didático em C++ dos projetos do curso. O Project #1 (Buffer Pool Manager) é o mais próximo da camada 4 desta bancada.
