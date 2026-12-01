# cbd-benchmark

Bancada de teste para avaliação de desempenho de junções e seleções. A métrica principal é o **número de blocos transferidos entre memória secundária e buffer pool** sob diferentes configurações do gerente de armazenamento: organização primária (heap, B+ tree, hash estático), índices secundários e gerência do buffer pool.

- [PROPOSTA.md](PROPOSTA.md): enunciado do trabalho, transcrito do PDF
- [ROADMAP.md](ROADMAP.md): entregáveis, escopo, matriz de experimentos, dúvidas para o professor e fases
- [CONTEXT.md](CONTEXT.md): vocabulário do projeto
- `docs/adr/`: decisões de projeto e suas justificativas
- [AGENTS.md](AGENTS.md): arquitetura, invariantes e convenções (lido pelos agentes de IA)

## Entrega

Os PDFs entregues ficam em [`entrega/`](entrega/): relatório técnico, relatório de IA, apresentação e folha de rosto. Cada um é gerado direto lá a partir das fontes em `docs/` e `slides/`; a folha de rosto é a primeira página do relatório técnico, então vem depois dele:

```bash
(cd docs/relatorio && latexmk -pdf relatorio-tecnico.tex)
(cd docs/relatorio-ia && latexmk -pdf relatorio-ia.tex)
(cd docs && latexmk -pdf folha-de-rosto.tex)
(cd slides && npm run export)
```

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

## Rodar a bancada

Os resultados ficam em [`results/`](results/), versionados, e se refazem com três comandos, nesta ordem:

```bash
uv run python -m bench.experiments
```

```bash
uv run python -m bench.stress
```

```bash
uv run python -m bench.plots
```

- `bench.experiments` gera a base da seed 1, monta as configurações em `data/experimentos/` (fora do git), mede junções e seleções, confere cada resultado com o SQLite e grava `juncoes.csv`, `selecoes.csv`, `politica.csv` e `ocupacao.csv`. O nested-loop das tabelas grandes leva alguns minutos por medição.
- `bench.stress` roda cada caso de estresse no código de antes e no de depois de uma correção, extraído do histórico do git, e grava `estresse.csv`.
- `bench.plots` desenha as figuras de `results/figuras/` a partir dos CSVs que existirem.

Com a seed fixa, as contagens de blocos são as mesmas a cada execução; só o tempo de relógio muda.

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
