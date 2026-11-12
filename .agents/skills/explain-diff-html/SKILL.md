---
name: explain-diff-html
description: Use when the user asks for a rich explanation of a code change, diff, branch, or PR. Produces HTML output.
---

# Explain Diff

## Neste projeto

- Escreva toda a página em **português**, com os termos do `CONTEXT.md` e as decisões de
  `docs/adr/`. Identificadores de código continuam como estão no código.
- Rode o renderizador a partir da raiz do repositório:
  `uv run python .agents/skills/explain-diff-html/render.py <spec.json>`.
  Ele imprime o caminho do HTML gerado (na pasta temporária do sistema); abra no navegador.
- Na primeira vez, se o renderizador avisar que falta highlight.js ou KaTeX, rode
  `npm install` dentro de `.agents/skills/explain-diff-html/` (precisa de Node).
- Não versione o spec nem o HTML gerado.

Please make me a rich, interactive explanation of the specified code change.

It should have these sections:

- Background: Explain the existing system relevant to this change. (You should broadly explore surrounding code for this.) We don't know how much the reader already knows, so include a deep background for beginners (note that it can be skipped if the reader is already familiar), and then a more narrow background directly relevant to the change.
- Intuition: Explain the core intuition for the code change. The focus here is to explain the essence, not the full details. Use concrete examples with toy data. Use figures and diagrams liberally.
- Code: Do a high-level walkthrough of the changes to the code. Group/order the changes in an understandable way.
- Quiz: Come up with five questions that test the reader's knowledge of this PR. This should be medium difficulty, difficult enough that you actually need to understand the substance of the PR to answer them, but not gotchas. The goal is to help the reader make sure that they've actually understood. These should be presented as interactive multiple-choice questions, and when the user clicks, it tells them whether they were correct and gives feedback.

Format:

- **Use `render.py` (in this skill's own directory, alongside this SKILL.md) instead of hand-writing HTML.**
  Repeated invocations of this skill tend to regenerate near-identical CSS/JS boilerplate
  every time, which wastes tokens and drifts in quality — factor that out once. Write a small
  JSON content spec (title, subtitle, slug, sections with raw HTML bodies, quiz questions with
  correct/incorrect options) and run:
  ```
  uv run python .agents/skills/explain-diff-html/render.py <spec.json>
  ```
  This handles all CSS, JavaScript, page scaffolding, table of contents, quiz-option
  randomization, and the date-prefixed global filename automatically — only write the
  content spec, not the full HTML page. Run `uv run python .agents/skills/explain-diff-html/render.py --help` for the exact JSON
  schema if you haven't used it recently.
- For math, set `"math": true` in the spec; then write `$$...$$` for display and
  `\(...\)` for inline LaTeX. KaTeX renders it at **build time** and its fonts are
  inlined, so the page needs no network and no client-side JS — it renders the same in
  a browser or an IDE preview pane. Needs a one-off `npm install katex` in the skill
  directory; without it the renderer warns and math stays as source. Reserve LaTeX for
  actual notation: plain arithmetic in prose (`50 &times; 60 = 3000`) reads better as
  ordinary text and never shifts font mid-sentence.
- For images, just use `<img src="path/to/local.png">` — the renderer base64-inlines
  local files so the page stays self-contained.
- Because LaTeX and JSON escaping fight each other, generate the spec from a small
  Python script using raw triple-quoted strings rather than hand-writing the JSON.
- Set the spec's top-level `"language"` to the language of the code being explained
  (e.g. `"julia"`). The renderer syntax-highlights every `<pre>` block at **build time**
  with highlight.js (one-off `npm install highlight.js` in the skill directory), so the
  page stays self-contained. Override per block with `<pre class="language-python">`, use
  `<pre class="language-text">` for logs or plain output, and `<pre class="diff">` for
  before/after snippets whose lines start with `+`/`-`. Write the code as plain escaped
  text: a `<pre>` with markup inside is left exactly as written. Long lines scroll
  sideways instead of wrapping.
- The page has a light and a dark theme (it follows the OS, with a switch in the corner).
  In hand-written SVG and diagrams, take colors from the CSS tokens (`var(--fg)`,
  `var(--muted)`, `var(--accent)`, `var(--border)`, `var(--surface)`) instead of literal
  hex values, so they read in both themes.
- Section `html` fields in the spec are raw HTML you write directly — use `<pre>` for
  code blocks, `.diagram`/
  `.flow`/`.box`/`.box.fail` divs for flow diagrams, `.callout` for key definitions/
  edge cases, and plain `<table>` for comparison tables. See the renderer's docstring
  for the exact class names available.
- Please write in Portuguese with the clarity and flow of Martin Kleppmann, making it
  engaging and written in classic style. Transitions between sections should be smooth.
- Some tips on diagrams. Ideally, pick a small number of diagram families that can be
  reused throughout the explanation to explain various cases. Some useful kinds:
  - A very simplified version of the UI the user sees in the app, to explain UI changes.
  - A system diagram showing data flow or communication between components, with
    example data included.
- Don't use ASCII diagrams — use the renderer's HTML diagram classes instead.
