#!/usr/bin/env python3
r"""
render.py - render a structured explain-diff spec into the self-contained HTML
page format used by the `explain-diff-html` skill (see the skill's SKILL.md
in this same directory; recipe originally from
https://gist.github.com/geoffreylitt/a29df1b5f9865506e8952488eac3d524).

Why this exists: the CSS, quiz JavaScript, and page scaffolding are identical
across every invocation of the explain-diff skill - only the content (prose,
diagrams, quiz questions) actually changes per diff. Regenerating the full
~250 lines of boilerplate CSS/JS by hand every time wastes tokens. This script
takes a small JSON spec with just the content and renders the final page.

Usage:
    python render.py spec.json [-o output.html]

If -o is omitted, writes to <system temp dir>/YYYY-MM-DD-explanation-<slug>.html (matching the
skill's filename convention), where <slug> comes from the spec's "slug" field.

Spec format (JSON):
{
  "title": "Rewriting the retry logic: exponential backoff with jitter",
  "subtitle": "Prepared 2026-07-15 - PR #482",
  "slug": "retry-backoff-refactor",
  "sections": [
    {"id": "background", "heading": "Background", "html": "<p>...</p>"},
    {"id": "intuition", "heading": "Intuition", "html": "<p>...</p><div class=\"diagram\">...</div>"},
    {"id": "code", "heading": "Code walkthrough", "html": "<pre><code>...</code></pre>"}
  ],
  "quiz": [
    {
      "question": "Why did the first retry attempt fire immediately instead of waiting?",
      "options": [
        {"text": "The jitter calculation returned a negative delay.", "correct": false},
        {"text": "The base delay was multiplied after the first attempt, not before it.", "correct": true}
      ]
    }
  ]
}

Optional top-level keys:
  "math": true     - render LaTeX with KaTeX at BUILD time. Delimiters are
                     $$...$$ / \[...\] for display and \(...\) for inline.
                     A single "$" is NOT a delimiter, so prose like "50 $/MWh"
                     is safe to write literally. Math inside <pre>/<code> is
                     left alone. Requires a one-off `npm install katex` in this
                     directory; the stylesheet and its fonts are then inlined, so
                     the page needs no CDN and no client-side JS for math and
                     renders identically in a browser or an IDE preview pane.

  "language": "julia" - default language for syntax highlighting of <pre> blocks,
                     done at BUILD time with highlight.js (`npm install highlight.js`
                     in this directory). Override per block with
                     <pre class="language-python">; use <pre class="language-text">
                     for logs or plain output. <pre class="diff"> marks lines that
                     start with + or - as added/removed while still highlighting the
                     code. A <pre> with markup inside is left exactly as written.

Theme: the page follows the OS light/dark setting, with a switch in the top-right
corner that overrides it and is remembered per browser. Color hand-written SVG or
diagrams with the CSS tokens (var(--fg), var(--muted), var(--accent), var(--border),
var(--surface)) so they read in both themes.

Images: any <img src="..."> pointing at a local file (absolute, or relative to
the spec file) is base64-inlined at render time, so the output stays a single
self-contained .html. http/https/data: srcs are left untouched.

Option order within each quiz question is randomized by the renderer at render time -
list them in whatever order reads naturally when writing the spec; don't try to
manually vary position to "seem random", the script already guarantees it.

The "html" fields are raw HTML - write real markup (headings, <pre> blocks,
tables, ".diagram"/".callout" divs per the skill's CSS classes below), not
markdown. This keeps the script a pure template renderer; all the writing
judgment (what to explain, which diagrams to draw) still belongs to the LLM
following the explain-diff-html recipe, same as before - this just removes
the repetitive part.
"""
import argparse
import base64
import datetime
import html
import json
import random
import re
import subprocess
import sys
import tempfile
from pathlib import Path

# Light and dark palettes. Every color in CSS reads one of these tokens, so a theme is one block
# of values. Dark is "warm ink": near-black, with the light theme's terracotta brightened to
# orange. Code blocks follow the page: One Light colors on light, One Dark on dark.
LIGHT = """
    --bg: #fafaf8; --fg: #1a1a1a; --accent: #b5541f; --muted: #6b6b6b; --border: #e0ddd6;
    --surface: #fff; --hover: #f5f2ec; --th-bg: #f0ede6; --callout-bg: #fff4e8; --box-bg: #fdf6ee;
    --inline-code-bg: #eee; --fail-border: #b91c1c; --fail-bg: #fef2f2;
    --ok-bg: #ecfdf3; --ok-fg: #166534; --ok-border: #16a34a;
    --bad-bg: #fef2f2; --bad-fg: #991b1b; --bad-border: #dc2626;
    --code-bg: #f3f1ec; --code-fg: #383a42;
    --syn-keyword: #a626a4; --syn-function: #4078f2; --syn-type: #b07a00; --syn-number: #986801;
    --syn-string: #50a14f; --syn-interp: #e45649; --syn-comment: #8a8b91; --syn-macro: #0184bc;
    --diff-add-bg: rgba(80, 161, 79, .14); --diff-del-bg: rgba(228, 86, 73, .13);
"""
DARK = """
    --bg: #16181d; --fg: #e4e4e7; --accent: #e0864f; --muted: #9a9aa3; --border: #33363e;
    --surface: #1f2229; --hover: #2a2d34; --th-bg: #262a31; --callout-bg: #2a2119; --box-bg: #2a2119;
    --inline-code-bg: #2a2d34; --fail-border: #f87171; --fail-bg: #3a1515;
    --ok-bg: #12301f; --ok-fg: #86efac; --ok-border: #22c55e;
    --bad-bg: #3a1515; --bad-fg: #fca5a5; --bad-border: #ef4444;
    --code-bg: #0f1115; --code-fg: #e6e6e6;
    --syn-keyword: #c678dd; --syn-function: #61afef; --syn-type: #e5c07b; --syn-number: #d19a66;
    --syn-string: #98c379; --syn-interp: #e06c75; --syn-comment: #7f848e; --syn-macro: #56b6c2;
    --diff-add-bg: rgba(152, 195, 121, .13); --diff-del-bg: rgba(224, 108, 117, .15);
    color-scheme: dark;
"""
# The OS setting picks the theme unless the switch (or a host such as claude.ai) sets data-theme
# on <html>. Dark applies on screen only, so printing always uses the light palette.
THEME_CSS = (
    ":root {" + LIGHT + "}\n"
    '@media screen and (prefers-color-scheme: dark) { :root:not([data-theme="light"]) {' + DARK + "} }\n"
    '@media screen { :root[data-theme="dark"] {' + DARK + "} }\n"
)

CSS = THEME_CSS + """
  body { font-family: Georgia, 'Times New Roman', serif; background: var(--bg); color: var(--fg);
    max-width: 820px; margin: 0 auto; padding: 2rem 1.5rem 6rem; line-height: 1.65; }
  h1 { font-size: 1.9rem; border-bottom: 3px solid var(--accent); padding-bottom: .5rem; }
  h2 { font-size: 1.4rem; margin-top: 3rem; color: var(--accent); }
  h3 { font-size: 1.1rem; margin-top: 1.8rem; }
  code { font-family: 'SF Mono', Consolas, monospace; background: var(--inline-code-bg); padding: .1rem .3rem; border-radius: 3px; font-size: .92em; }
  /* Long lines scroll sideways instead of wrapping, so code keeps its shape. */
  pre { background: var(--code-bg); color: var(--code-fg); border: 1px solid var(--border); padding: 1rem 1.2rem; border-radius: 8px;
    overflow-x: auto; white-space: pre; font-family: 'SF Mono', Consolas, monospace; font-size: .88rem; line-height: 1.5; }
  pre code { background: none; padding: 0; color: inherit; }
  /* Syntax colors for the highlight.js classes (highlight_render.js); .fn and .ty are its calls and types. */
  pre .hljs-keyword, pre .hljs-selector-tag { color: var(--syn-keyword); }
  pre .hljs-title, pre .hljs-section, pre .fn { color: var(--syn-function); }
  pre .hljs-built_in, pre .hljs-type, pre .ty { color: var(--syn-type); }
  pre .hljs-number, pre .hljs-literal { color: var(--syn-number); }
  pre .hljs-string, pre .hljs-regexp { color: var(--syn-string); }
  pre .hljs-subst, pre .hljs-variable, pre .hljs-template-variable { color: var(--syn-interp); }
  pre .hljs-comment, pre .hljs-quote { color: var(--syn-comment); font-style: italic; }
  pre .hljs-meta, pre .hljs-symbol, pre .hljs-attr, pre .hljs-attribute { color: var(--syn-macro); }
  /* Diff blocks: the code grows to its longest line so the line backgrounds follow a horizontal scroll. */
  pre.diff code { display: block; width: max-content; min-width: 100%; }
  pre.diff .ln { display: block; margin: 0 -1.2rem; padding: 0 1.2rem 0 .4rem; }
  pre.diff .ln::before { content: " "; display: inline-block; width: .8rem; color: var(--syn-comment); }
  pre.diff .ln.add { background: var(--diff-add-bg); }
  pre.diff .ln.add::before { content: "+"; color: var(--syn-string); }
  pre.diff .ln.del { background: var(--diff-del-bg); }
  pre.diff .ln.del::before { content: "-"; color: var(--syn-interp); }
  .theme-toggle { position: fixed; top: calc(env(safe-area-inset-top, 0px) + .8rem); right: calc(env(safe-area-inset-right, 0px) + .8rem);
    font: .8rem sans-serif; padding: .35rem .7rem; border: 1px solid var(--border); border-radius: 6px;
    background: var(--surface); color: var(--fg); cursor: pointer; }
  .theme-toggle:hover { background: var(--hover); }
  .theme-toggle:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
  .callout { background: var(--callout-bg); border-left: 4px solid var(--accent); padding: .9rem 1.2rem;
    border-radius: 0 6px 6px 0; margin: 1.2rem 0; }
  .toc { background: var(--surface); border: 1px solid var(--border); border-radius: 8px; padding: 1rem 1.5rem; margin: 1.5rem 0; }
  .toc a { color: var(--accent); text-decoration: none; }
  .toc ul { margin: .3rem 0; }
  .diagram { background: var(--surface); border: 1px solid var(--border); border-radius: 10px; padding: 1.2rem;
    margin: 1.2rem 0; font-family: 'SF Mono', Consolas, monospace; font-size: .85rem; }
  .flow { display: flex; align-items: center; gap: .6rem; flex-wrap: wrap; justify-content: center; padding: .5rem 0; }
  .box { border: 2px solid var(--accent); border-radius: 8px; padding: .6rem 1rem; background: var(--box-bg); text-align: center; min-width: 120px; }
  .box.fail { border-color: var(--fail-border); background: var(--fail-bg); }
  .arrow { font-size: 1.4rem; color: var(--muted); }
  table { border-collapse: collapse; width: 100%; margin: 1rem 0; font-size: .92rem; }
  th, td { border: 1px solid var(--border); padding: .5rem .7rem; text-align: left; }
  th { background: var(--th-bg); }
  .quiz-q { background: var(--surface); border: 1px solid var(--border); border-radius: 10px; padding: 1.2rem 1.5rem; margin: 1.2rem 0; }
  .quiz-opt { display: block; width: 100%; text-align: left; padding: .6rem 1rem; margin: .4rem 0; color: var(--fg);
    border: 1px solid var(--border); border-radius: 6px; background: var(--surface); cursor: pointer; font-family: inherit; font-size: .95rem; }
  .quiz-opt:hover { background: var(--hover); }
  .feedback { display: none; margin-top: .6rem; padding: .6rem 1rem; border-radius: 6px; font-size: .9rem; }
  .feedback.correct { background: var(--ok-bg); color: var(--ok-fg); border-left: 3px solid var(--ok-border); }
  .feedback.incorrect { background: var(--bad-bg); color: var(--bad-fg); border-left: 3px solid var(--bad-border); }
  .badge { display: inline-block; font-size: .75rem; padding: .15rem .5rem; border-radius: 10px; font-family: sans-serif; }
  .badge.new { background: var(--ok-bg); color: var(--ok-fg); }
  img { max-width: 100%; display: block; margin: 1.2rem auto; border: 1px solid var(--border);
    border-radius: 8px; background: var(--surface); padding: .4rem; }
  figure { margin: 1.4rem 0; }
  figcaption { text-align: center; font-size: .85rem; color: var(--muted); font-style: italic; margin-top: .4rem; }
  .katex-display { overflow-x: auto; overflow-y: hidden; padding: .4rem 0; margin: 1.1rem 0; }
  .katex { font-size: 1.05em; }
  @media (max-width: 600px) { body { padding: 1rem; } .flow { flex-direction: column; } }

  @page { margin: 16mm 13mm; }
  @media print {
    /* Without this the callouts, diagrams and code blocks print as bare white boxes. */
    * { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
    body { max-width: none; padding: 0; font-size: 10.5pt; line-height: 1.5; }
    h1 { font-size: 18pt; }
    h2 { font-size: 14pt; margin-top: 1.6rem; break-after: avoid; }
    h3 { break-after: avoid; }
    p, li { orphans: 3; widows: 3; }
    .callout, .diagram, figure, .quiz-q, .quiz-opt, .katex-display, pre { break-inside: avoid; }
    /* Paper cannot scroll sideways, so long code lines wrap there, and the switch has nothing to do. */
    pre { white-space: pre-wrap; }
    .theme-toggle { display: none; }
    /* Long tables may split across pages, but never mid-row, and headers repeat. */
    thead { display: table-header-group; }
    tr, th, td { break-inside: avoid; }
    a { color: inherit; text-decoration: none; }
    /* The quiz cannot be clicked on paper, so it becomes an answer key instead. */
    .quiz-opt[data-correct="true"] { border-color: #16a34a; background: #f2fdf5; font-weight: 600; }
    .quiz-opt[data-correct="true"]::after { content: " \\2713"; color: #16a34a; font-weight: 700; }
  }
"""

QUIZ_JS = """
document.querySelectorAll('.quiz-q').forEach(q => {
  q.querySelectorAll('.quiz-opt').forEach(opt => {
    opt.addEventListener('click', () => {
      const correct = opt.dataset.correct === 'true';
      let fb = opt.nextElementSibling;
      if (!fb || !fb.classList.contains('feedback')) {
        fb = document.createElement('div');
        fb.className = 'feedback';
        opt.insertAdjacentElement('afterend', fb);
      }
      fb.textContent = (correct ? '\\u2705 ' : '\\u274c ') +
        (opt.dataset.feedback || (correct ? 'Correto.' : 'Ainda não \\u2014 releia a seção acima.'));
      fb.className = 'feedback ' + (correct ? 'correct' : 'incorrect');
      fb.style.display = 'block';
    });
  });
});
"""

# Runs in <head>, before the page paints, so a remembered theme never flashes the other one.
THEME_JS_HEAD = """
try { var t = localStorage.getItem('explain-diff-theme'); if (t) document.documentElement.dataset.theme = t; } catch (e) {}
"""

THEME_JS = """
(function () {
  var root = document.documentElement, btn = document.querySelector('.theme-toggle');
  var osDark = window.matchMedia('(prefers-color-scheme: dark)');
  function isDark() { return root.dataset.theme ? root.dataset.theme === 'dark' : osDark.matches; }
  function label() {
    btn.textContent = isDark() ? '\\u2600 Claro' : '\\u263e Escuro';
    btn.setAttribute('aria-label', isDark() ? 'Switch to light theme' : 'Switch to dark theme');
  }
  btn.addEventListener('click', function () {
    root.dataset.theme = isDark() ? 'light' : 'dark';
    try { localStorage.setItem('explain-diff-theme', root.dataset.theme); } catch (e) {}
    label();
  });
  osDark.addEventListener('change', label);
  label();
})();
"""

SKILL_DIR = Path(__file__).resolve().parent
HLJS_DIR = SKILL_DIR / "node_modules" / "highlight.js"

# A <pre> block holding plain text, optionally wrapped in one <code>. Code is highlighted at
# BUILD time by highlight_render.js, for the same reason as math: no CDN, no client-side JS.
PRE_BLOCK = re.compile(r"<pre\b([^>]*)>(?:<code\b[^>]*>)?(.*?)(?:</code>)?</pre>", re.S | re.I)
CODE_SLOT = "CODE{}"
CODE_SLOT_RE = re.compile("CODE(\\d+)")
KATEX_DIST = SKILL_DIR / "node_modules" / "katex" / "dist"

# Math is rendered by KaTeX at BUILD time (katex_render.js) and its stylesheet is inlined
# with the fonts as data URIs. The page therefore makes no network request and runs no
# client-side JS for math, so it renders identically in a browser, an IDE preview pane, or
# anything else that can display HTML. An earlier version loaded KaTeX from a CDN and
# rendered in the browser; that silently degraded to raw LaTeX source wherever the CDN was
# unreachable or blocked, which is exactly the failure a study document cannot afford.
MATH_PATTERNS = [
    (re.compile(r"\$\$(.+?)\$\$", re.S), True),
    (re.compile(r"\\\[(.+?)\\\]", re.S), True),
    (re.compile(r"\\\((.+?)\\\)", re.S), False),
]
# <pre> and <code> hold code samples: never treat their contents as math.
SPLIT_VERBATIM = re.compile(r"(<pre\b.*?</pre>|<code\b.*?</code>)", re.S | re.I)
# Private-use codepoints, so a placeholder can never collide with real page text.
MATH_SLOT = "MATH{}"
MATH_SLOT_RE = re.compile(r"MATH(\d+)")

MIME = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
        ".gif": "image/gif", ".svg": "image/svg+xml", ".webp": "image/webp"}


def katex_css() -> str:
    """KaTeX's stylesheet with every woff2 face inlined as a data URI."""
    css_file = KATEX_DIST / "katex.min.css"
    if not css_file.is_file():
        print(f"warning: KaTeX not installed - run `npm install katex` in {SKILL_DIR}", file=sys.stderr)
        return ""
    css = css_file.read_text(encoding="utf-8")

    def embed(m):
        f = KATEX_DIST / "fonts" / f"{m.group(1)}.woff2"
        if not f.is_file():
            return m.group(0)
        b64 = base64.b64encode(f.read_bytes()).decode("ascii")
        return f'src:url(data:font/woff2;base64,{b64}) format("woff2")'

    return re.sub(r"src:url\(fonts/([\w\-]+)\.woff2\)[^;}]*", embed, css)


def render_math(markup: str) -> str:
    r"""Replace $$..$$, \[..\] and \(..\) with KaTeX-rendered HTML."""
    chunks = SPLIT_VERBATIM.split(markup)
    jobs = []

    for ci in range(0, len(chunks), 2):  # odd indices are the captured <pre>/<code>
        chunk = chunks[ci]
        for pattern, display in MATH_PATTERNS:
            def collect(m, display=display):
                jobs.append({"tex": html.unescape(m.group(1)).strip(), "display": display})
                return MATH_SLOT.format(len(jobs) - 1)
            chunk = pattern.sub(collect, chunk)
        chunks[ci] = chunk

    if not jobs:
        return markup

    proc = subprocess.run(
        ["node", str(SKILL_DIR / "katex_render.js")], input=json.dumps(jobs),
        capture_output=True, text=True, encoding="utf-8",
    )
    if proc.returncode != 0:
        print(f"warning: KaTeX rendering failed, math left as source:\n{proc.stderr}", file=sys.stderr)
        return markup

    rendered = json.loads(proc.stdout)
    for i, r in enumerate(rendered):
        if isinstance(r, dict):
            print(f"warning: KaTeX: {r.get('error')} in {jobs[i]['tex'][:60]!r}", file=sys.stderr)
            rendered[i] = html.escape(jobs[i]["tex"])

    return MATH_SLOT_RE.sub(lambda m: rendered[int(m.group(1))], "".join(chunks))


def highlight_code(markup: str, default_lang) -> str:
    """Syntax-highlight every plain-text <pre> block. The language comes from a
    `language-xxx` class on the <pre>, else the spec's "language", else highlight.js guesses.
    A <pre class="diff"> marks its +/- lines. A block with markup inside is left as written."""
    jobs = []

    def collect(m):
        attrs, inner = m.group(1), m.group(2)
        if re.search(r"<[A-Za-z/!]", inner):
            return m.group(0)
        cls = re.search(r'class="([^"]*)"', attrs)
        classes = cls.group(1).split() if cls else []
        lang = next((c.split("-", 1)[1] for c in classes if c.startswith("language-")), default_lang)
        jobs.append({"code": html.unescape(inner), "lang": lang, "diff": "diff" in classes})
        return f"<pre{attrs}><code>{CODE_SLOT.format(len(jobs) - 1)}</code></pre>"

    slotted = PRE_BLOCK.sub(collect, markup)
    if not jobs:
        return markup
    if not HLJS_DIR.is_dir():
        print(f"warning: highlight.js not installed - run `npm install highlight.js` in {SKILL_DIR}", file=sys.stderr)
        return markup

    proc = subprocess.run(
        ["node", str(SKILL_DIR / "highlight_render.js")], input=json.dumps(jobs),
        capture_output=True, text=True, encoding="utf-8",
    )
    if proc.returncode != 0:
        print(f"warning: code highlighting failed, code left plain:\n{proc.stderr}", file=sys.stderr)
        return markup

    rendered = json.loads(proc.stdout)
    return CODE_SLOT_RE.sub(lambda m: rendered[int(m.group(1))], slotted)


def inline_images(markup: str, base: Path) -> str:
    """Replace <img src="local/path.png"> with a base64 data URI, so each page is one
    self-contained file. Non-local srcs (http, data:) are left alone."""
    def repl(m):
        src = m.group(1)
        if src.startswith(("http://", "https://", "data:")):
            return m.group(0)
        for cand in (Path(src), base / src):
            if cand.is_file():
                mime = MIME.get(cand.suffix.lower())
                if mime:
                    b64 = base64.b64encode(cand.read_bytes()).decode("ascii")
                    return f'src="data:{mime};base64,{b64}"'
        print(f"warning: image not found, left as-is: {src}", file=sys.stderr)
        return m.group(0)
    return re.sub(r'src="([^"]+)"', repl, markup)


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def render(spec: dict) -> str:
    title = spec["title"]
    subtitle = spec.get("subtitle", "")
    sections = spec.get("sections", [])
    quiz = spec.get("quiz", [])
    base = Path(spec.get("_base", "."))

    toc_items = "\n".join(
        f'  <li><a href="#{s["id"]}">{html.escape(s["heading"])}</a></li>' for s in sections
    )
    if quiz:
        toc_items += '\n  <li><a href="#quiz">Quiz</a></li>'

    body_sections = "\n\n".join(
        f'<h2 id="{s["id"]}">{html.escape(s["heading"])}</h2>\n{inline_images(s["html"], base)}'
        for s in sections
    )
    body_sections = highlight_code(body_sections, spec.get("language"))

    quiz_html = ""
    if quiz:
        blocks = []
        for q in quiz:
            options = list(q["options"])
            random.shuffle(options)
            opts = "\n".join(
                f'<button class="quiz-opt" data-correct="{"true" if o["correct"] else "false"}"'
                + (f' data-feedback="{html.escape(o["feedback"])}"' if o.get("feedback") else "")
                + f'>{o["text"]}</button>'
                for o in options
            )
            blocks.append(f'<div class="quiz-q">\n<p><strong>{html.escape(q["question"])}</strong></p>\n{opts}\n</div>')
        quiz_html = '<h2 id="quiz">Quiz</h2>\n\n' + "\n\n".join(blocks)

    math_style = ""
    if spec.get("math"):
        body_sections = render_math(body_sections)
        quiz_html = render_math(quiz_html)
        math_style = f"<style>{katex_css()}</style>"

    return f"""<!DOCTYPE html>
<html lang="pt-BR">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{html.escape(title)}</title>
<style>{CSS}</style>
{math_style}
<script>{THEME_JS_HEAD}</script>
</head>
<body>
<button class="theme-toggle" type="button"></button>

<h1>{html.escape(title)}</h1>
{f'<p style="color:var(--muted); margin-top:-.5rem;">{html.escape(subtitle)}</p>' if subtitle else ''}

<div class="toc">
<strong>Sumário</strong>
<ul>
{toc_items}
</ul>
</div>

{body_sections}

{quiz_html}

<script>{QUIZ_JS}</script>
<script>{THEME_JS}</script>

</body>
</html>
"""


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("spec", type=Path, help="path to the JSON content spec")
    ap.add_argument("-o", "--output", type=Path, default=None, help="output HTML path")
    args = ap.parse_args()

    spec = json.loads(args.spec.read_text(encoding="utf-8"))
    spec.setdefault("_base", str(args.spec.parent))
    out_html = render(spec)

    if args.output:
        out_path = args.output
    else:
        date_prefix = datetime.date.today().strftime("%Y-%m-%d")
        slug = spec.get("slug") or slugify(spec["title"])
        out_path = Path(tempfile.gettempdir()) / f"{date_prefix}-explanation-{slug}.html"

    out_path.write_text(out_html, encoding="utf-8")
    print(str(out_path))


if __name__ == "__main__":
    main()
