# Slides

Apresentação em [Slidev](https://sli.dev) com o tema `academic`, no visual dos slides do CBD-T4.

## Rodar

Precisa de Node.js 20.12 ou superior. Dentro desta pasta, uma vez:

```bash
npm ci
```

Depois:

```bash
npm run dev       # http://localhost:3030, atualiza a cada edição do slides.md
npm run export    # gera ../entrega/apresentacao.pdf
```

Não remova as flags `--per-slide --wait --wait-until` do script de export: sem elas, o PDF sai com o conteúdo deslocado uma página.

## Gráficos e tabelas

Os números dos gráficos e das tabelas do apêndice não são digitados no `slides.md`. Eles saem dos CSVs de `results/`:

```bash
uv run --group plots python -m bench.plots
```

O comando grava `data/graficos.json` e `data/tabelas.json`, lidos pelos componentes `Barras` e `Tabela` (`components/`). Um gráfico novo é um recorte novo em `slide_data()`, em `bench/plots.py`.

## Convenções

- Título curto e genérico; a frase com o resultado vai no subtítulo, `<div class="lead">`.
- Toda variável de uma fórmula é explicada no próprio slide.
- Nota de rodapé só quando cita página de livro ou o arquivo de código que calcula um número.
- Texto com fórmula dentro de um bloco HTML precisa de linhas em branco em volta, para o KaTeX processar: `<div class="legend">`, linha vazia, texto, linha vazia, `</div>`.
- `<br />`, nunca `<br>`: o Slidev compila o Markdown como template Vue.
